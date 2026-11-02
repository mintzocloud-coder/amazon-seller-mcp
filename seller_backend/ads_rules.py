"""Standing, company-bound keyword bid policies. No model or provider transport.

Only trusted worker code may call update_report/plan with gateway-fetched data.
Tool callers supply the standing policy, never performance metrics or evidence.
"""
import hashlib
import json
import math
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import (Boolean, Column, Float, MetaData, String, Table, Text,
                        UniqueConstraint, insert, select, update)

from .ads_ops import plan_bid_change
from .errors import Blocked
from .store import companies, identities, jobs, runtime


ads_rule_meta = MetaData()
ads_rules = Table("ads_rules", ads_rule_meta,
    Column("id", String(64), primary_key=True), Column("company", String(100), nullable=False),
    Column("subject", String(255), nullable=False), Column("region", String(10), nullable=False),
    Column("profile_id", String(100), nullable=False), Column("currency", String(3), nullable=False),
    Column("body", Text, nullable=False), Column("version", String(64), nullable=False),
    Column("enabled", Boolean, nullable=False), Column("next_at", Float, nullable=False),
    Column("last_applied", Float), Column("last_attempt", Float), Column("pending_job", String(64)),
    Column("pending_lease", String(64)),
    Column("report_state", Text), Column("evidence", Text), Column("evidence_digest", String(64)),
    UniqueConstraint("company", "region", "profile_id"))

Identifier = Annotated[str, Field(pattern=r"^[0-9]{1,30}$")]


class AdsRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    region: Literal["NA", "EU", "FE"]
    profile_id: Identifier
    currency: Literal["USD", "GBP", "INR", "CAD", "MXN", "EUR"]
    keyword_ids: list[Identifier] = Field(min_length=1, max_length=25)
    target_acos: Decimal = Field(gt=0, le=1, allow_inf_nan=False)
    min_clicks: int = Field(strict=True, ge=20, le=1000000)
    min_spend: Decimal = Field(gt=0, le=1000000, allow_inf_nan=False)
    min_bid: Decimal = Field(ge=Decimal(".01"), le=10000, allow_inf_nan=False)
    max_bid: Decimal = Field(ge=Decimal(".01"), le=10000, allow_inf_nan=False)
    max_step: Decimal = Field(default=Decimal(".05"), gt=0, le=Decimal(".10"), allow_inf_nan=False)
    cooldown_seconds: int = Field(default=86400, strict=True, ge=86400, le=2592000)
    reporting_window_days: int = Field(default=14, strict=True, ge=14, le=31)
    reporting_lag_days: int = Field(default=15, strict=True, ge=15, le=60)
    max_daily_spend: Decimal = Field(gt=0, le=1000000, allow_inf_nan=False)
    interval_seconds: int = Field(default=3600, strict=True, ge=3600, le=86400)
    enabled: bool = True

    @model_validator(mode="after")
    def bounds(self):
        if self.min_bid > self.max_bid:
            raise ValueError("Invalid bid bounds")
        if len(set(self.keyword_ids)) != len(self.keyword_ids):
            raise ValueError("Keyword IDs must be unique")
        if self.reporting_window_days + self.reporting_lag_days > 95:
            raise ValueError("Reporting range exceeds retention")
        for bid in (self.min_bid, self.max_bid):
            if bid != bid.quantize(Decimal(".01")):
                raise ValueError("Bid bounds require currency cents")
        return self


def report_window(rule, today=None):
    today = today or datetime.now(timezone.utc).date()
    end = today - timedelta(days=rule.reporting_lag_days)
    start = end - timedelta(days=rule.reporting_window_days - 1)
    return start.isoformat(), end.isoformat()


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _now(value=None):
    value = time.time() if value is None else value
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise Blocked("invalid_ads_evidence_time")
    return float(value)


def _fresh_report(report, now):
    if (not isinstance(report, dict) or isinstance(report.get("requested_at"), bool)
            or not isinstance(report.get("requested_at"), (int, float))):
        raise Blocked("ads_rule_report_generation_time_missing")
    requested_at = _now(report["requested_at"])
    if not 0 <= now - requested_at <= 86400:
        raise Blocked("ads_rule_report_generation_stale_or_future")


def _decimal(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        raise Blocked("invalid_ads_numeric_evidence")
    try:
        parsed = Decimal(str(value))
    except InvalidOperation:
        raise Blocked("invalid_ads_numeric_evidence") from None
    if not parsed.is_finite() or parsed < 0:
        raise Blocked("invalid_ads_numeric_evidence")
    return parsed


def _spend(value, rule, today, now):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"cost", "currency", "day", "fetched_at"}:
        raise Blocked("invalid_ads_daily_spend_provenance")
    fetched = _now(value["fetched_at"])
    if value["currency"] != rule.currency or value["day"] != today.isoformat() or not 0 <= now - fetched <= 3600:
        raise Blocked("stale_or_mismatched_ads_daily_spend")
    return {"cost": str(_decimal(value["cost"])), "currency": rule.currency,
            "day": today.isoformat(), "fetched_at": fetched}


def _keywords(value, allowed):
    if not isinstance(value, list) or not 1 <= len(value) <= 25:
        raise Blocked("invalid_ads_keyword_snapshot")
    found = {}
    for row in value:
        if not isinstance(row, dict):
            raise Blocked("invalid_ads_keyword_snapshot")
        ident = str(row.get("keywordId", ""))
        if ident not in allowed or ident in found or row.get("state") != "ENABLED":
            raise Blocked("ads_keyword_not_active_or_scoped")
        if _decimal(row.get("bid")) <= 0:
            raise Blocked("invalid_ads_keyword_bid")
        found[ident] = row
    # Provider snapshots remain byte-equivalent to Gateway.ads_snapshot for the
    # existing external-edit fingerprint; normalize only ordering here.
    ordered = [found[key] for key in sorted(found)]
    if len(_json(ordered).encode()) > 100000:
        raise Blocked("ads_keyword_snapshot_too_large")
    return ordered


def _metrics(rows, rule, start, end):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 25:
        raise Blocked("invalid_ads_report_evidence")
    result = {}
    fields = {"keyword_id", "currency", "start_date", "end_date", "clicks", "cost", "sales14d"}
    for row in rows:
        if not isinstance(row, dict) or set(row) != fields:
            raise Blocked("invalid_ads_report_evidence")
        key = row["keyword_id"]
        if key not in rule.keyword_ids or key in result or row["currency"] != rule.currency:
            raise Blocked("ads_report_identity_or_currency_mismatch")
        if row["start_date"] != start or row["end_date"] != end:
            raise Blocked("ads_report_window_mismatch")
        if type(row["clicks"]) is not int or not 0 <= row["clicks"] <= 1000000000:
            raise Blocked("invalid_ads_report_clicks")
        result[key] = dict(row, cost=str(_decimal(row["cost"])), sales14d=str(_decimal(row["sales14d"])))
    return [result[key] for key in sorted(result)]


class AdsRules:
    def __init__(self, store):
        self.store = store

    def _profile(self, subject, rule):
        binding = self.store.allowed_ads_profiles(subject, rule.region).get(rule.profile_id)
        active = any(row["provider"] == "ads" and row["region"] == rule.region and row["active"]
                     for row in self.store.connections(subject))
        if not binding or binding["currency"] != rule.currency or not active:
            raise Blocked("ads_rule_profile_unavailable")

    def _row(self, db, company, ident, lock=False):
        query = select(ads_rules).where(ads_rules.c.company == company, ads_rules.c.id == ident)
        if lock:
            query = query.with_for_update()
        row = db.execute(query).mappings().first()
        if not row:
            raise LookupError("Ads rule unavailable")
        return dict(row)

    def _enabled(self, db, row, rule):
        enabled = db.scalar(select(companies.c.enabled).where(companies.c.id == row["company"]))
        if not enabled or not row["enabled"] or not rule.enabled:
            raise Blocked("ads_automation_paused")

    def _cooldown(self, row, rule, now, job_id=None):
        if row["pending_job"] and row["pending_job"] != job_id:
            raise Blocked("ads_rule_write_pending_reconciliation")
        if row["last_applied"] is not None and now < row["last_applied"] + rule.cooldown_seconds:
            raise Blocked("ads_rule_cooldown")

    def save(self, subject, rule):
        rule = rule if isinstance(rule, AdsRule) else AdsRule.model_validate(rule)
        company = self.store.identity(subject)["company"]
        self._profile(subject, rule)
        with self.store.engine.begin() as db:
            db.execute(select(companies).where(companies.c.id == company).with_for_update()).one()
            old = db.execute(select(ads_rules).where(ads_rules.c.company == company,
                ads_rules.c.region == rule.region, ads_rules.c.profile_id == rule.profile_id).with_for_update()).mappings().first()
            if old and old["pending_job"]:
                raise Blocked("ads_rule_write_pending_reconciliation")
            ident = old["id"] if old else secrets.token_hex(16)
            version = secrets.token_hex(16)
            values = dict(subject=subject, body=rule.model_dump_json(), currency=rule.currency,
                version=version, enabled=rule.enabled, next_at=0, report_state=None, evidence=None, evidence_digest=None)
            if old:
                db.execute(update(ads_rules).where(ads_rules.c.id == ident).values(**values))
            else:
                db.execute(insert(ads_rules).values(id=ident, company=company, region=rule.region,
                    profile_id=rule.profile_id, **values))
            db.execute(update(companies).where(companies.c.id == company).values(policy_version=secrets.token_hex(16)))
            self.store.record(db, subject, company, "ads_rule.saved")
        return {"id": ident, "version": version, "enabled": rule.enabled}

    def list(self, subject):
        company = self.store.identity(subject)["company"]
        with self.store.engine.connect() as db:
            return [dict(row) for row in db.execute(select(ads_rules).where(ads_rules.c.company == company)
                .order_by(ads_rules.c.id).limit(100)).mappings()]

    def get(self, subject, ident):
        company = self.store.identity(subject)["company"]
        with self.store.engine.connect() as db:
            row = self._row(db, company, ident)
        return row, AdsRule.model_validate_json(row["body"])

    def schedule(self, now=None):
        now = _now(now)
        result = []
        with self.store.engine.connect() as db:
            due = db.execute(select(ads_rules).join(companies, companies.c.id == ads_rules.c.company).where(
                ads_rules.c.enabled.is_(True), companies.c.enabled.is_(True), ads_rules.c.next_at <= now,
                ads_rules.c.pending_job.is_(None)).limit(100)).mappings().all()
        for row in due:
            rule = AdsRule.model_validate_json(row["body"])
            if row["last_applied"] is not None and now < row["last_applied"] + rule.cooldown_seconds:
                continue
            try:
                self._profile(row["subject"], rule)
                payload = {"rule_id": row["id"], "version": row["version"], "region": rule.region}
                dedup = f"ads-rule-tick:{row['id']}:{row['version']}:{int(now // rule.interval_seconds)}"
                ident = self.store.enqueue(row["subject"], "ads_rule", payload, dedup, True)
            except (Blocked, LookupError, PermissionError, ValueError):
                continue
            with self.store.engine.begin() as db:
                db.execute(update(ads_rules).where(ads_rules.c.id == row["id"], ads_rules.c.version == row["version"])
                    .values(next_at=now + rule.interval_seconds))
            result.append(ident)
        return result

    def _planner(self, db, job):
        saved = db.execute(select(jobs.c.company, jobs.c.payload, runtime.c.subject).join(runtime, runtime.c.job_id == jobs.c.id)
            .where(jobs.c.id == job["id"], jobs.c.lease == job["lease"], jobs.c.kind == "ads_rule",
                   jobs.c.status == "running", jobs.c.lease_until >= time.time()).with_for_update()).mappings().first()
        if not saved:
            raise Blocked("ads_rule_planner_lease_expired")
        who = db.execute(select(identities).where(identities.c.subject == saved["subject"],
                                                identities.c.company == saved["company"])).first()
        if not who:
            raise Blocked("ads_rule_actor_unavailable")
        payload = json.loads(saved["payload"])
        row = self._row(db, saved["company"], payload["rule_id"], lock=True)
        rule = AdsRule.model_validate_json(row["body"])
        if row["version"] != payload["version"] or rule.region != payload["region"]:
            raise Blocked("ads_rule_changed")
        self._enabled(db, row, rule)
        self._profile(saved["subject"], rule)
        return row, rule

    def update_report(self, job, report_id, start_date, end_date, requested_at=None):
        if not isinstance(report_id, str) or not 1 <= len(report_id) <= 128:
            raise Blocked("invalid_ads_rule_report_id")
        try:
            start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
        except (ValueError, TypeError):
            raise Blocked("invalid_ads_rule_report_window") from None
        with self.store.engine.begin() as db:
            row, rule = self._planner(db, job)
            if (end - start).days + 1 != rule.reporting_window_days:
                raise Blocked("ads_report_window_mismatch")
            if row["pending_job"]:
                raise Blocked("ads_rule_write_pending_reconciliation")
            old = json.loads(row["report_state"]) if row["report_state"] else None
            same_report = (old and old.get("report_id") == report_id and
                           old.get("start_date") == start_date and old.get("end_date") == end_date)
            if same_report and "requested_at" in old:
                acquired = _now(old["requested_at"])
                if requested_at is not None and _now(requested_at) != acquired:
                    raise Blocked("ads_rule_report_generation_time_changed")
            else:
                acquired = _now(requested_at)
            state = {"report_id": report_id, "start_date": start_date,
                     "end_date": end_date, "requested_at": acquired}
            if old != state:
                db.execute(update(ads_rules).where(ads_rules.c.id == row["id"])
                    .values(report_state=_json(state), evidence=None, evidence_digest=None))

    def _changes(self, rule, metrics, current_keywords, daily_spend, today):
        current = {str(row["keywordId"]): row for row in current_keywords}
        changes = []
        for metric in metrics:
            ident = metric["keyword_id"]
            if ident not in current:
                raise Blocked("ads_keyword_snapshot_missing")
            try:
                planned = plan_bid_change(current[ident]["bid"], metric, rule.model_dump(), today=today)
            except (ValueError, KeyError, TypeError, ArithmeticError):
                raise Blocked("invalid_ads_optimization_evidence") from None
            if planned["action"] == "hold":
                continue
            if planned["action"] == "increase" and (daily_spend is None or
                    _decimal(daily_spend["cost"]) >= rule.max_daily_spend):
                continue
            changes.append({"keywordId": ident, "bid": planned["proposed_bid"]})
        return changes

    def _payload(self, row, evidence, digest):
        identifiers = {change["keywordId"] for change in evidence["changes"]}
        snapshot = [item for item in evidence["current_keywords"] if str(item["keywordId"]) in identifiers]
        return {"region": row["region"], "profile_id": row["profile_id"], "entity": "keywords",
                "changes": evidence["changes"], "expected": _digest(snapshot),
                "_ads_rule": {"id": row["id"], "version": row["version"], "evidence_digest": digest}}

    def plan(self, job, rows, current_keywords, *, today=None, now=None, daily_spend=None):
        now = _now(now)
        today = today or datetime.now(timezone.utc).date()
        with self.store.engine.begin() as db:
            row, rule = self._planner(db, job)
            self._cooldown(row, rule, now)
            start, end = report_window(rule, today)
            report = json.loads(row["report_state"]) if row["report_state"] else {}
            if report.get("start_date") != start or report.get("end_date") != end or not report.get("report_id"):
                raise Blocked("ads_rule_report_missing_or_stale")
            _fresh_report(report, now)
            metrics = _metrics(rows, rule, start, end)
            snapshot = _keywords(current_keywords, set(rule.keyword_ids))
            spend = _spend(daily_spend, rule, today, now)
            changes = self._changes(rule, metrics, snapshot, spend, today)
            evidence = {"report": report, "metrics": metrics, "current_keywords": snapshot,
                        "daily_spend": spend, "changes": changes, "day": today.isoformat()}
            digest = _digest(evidence)
            db.execute(update(ads_rules).where(ads_rules.c.id == row["id"])
                .values(evidence=_json(evidence), evidence_digest=digest))
            if not changes:
                return {"code": "no_permitted_bid_change"}
            return {"code": "planned", "payload": self._payload(row, evidence, digest),
                    "dedup": f"ads-rule:{row['id']}:{row['version']}:{digest}"}

    def _child(self, db, subject, payload, *, lock=False, sending=True):
        guard = payload.get("_ads_rule")
        if not isinstance(guard, dict) or set(guard) != {"id", "version", "evidence_digest"}:
            raise Blocked("ads_rule_guard_missing")
        company = self.store.identity(subject)["company"]
        try:
            row = self._row(db, company, guard["id"], lock=lock)
        except LookupError:
            raise Blocked("ads_rule_unavailable") from None
        rule = AdsRule.model_validate_json(row["body"])
        if guard["version"] != row["version"]:
            raise Blocked("ads_rule_changed")
        if sending:
            self._enabled(db, row, rule)
            self._profile(subject, rule)
        try:
            evidence = json.loads(row["evidence"])
            if _digest(evidence) != row["evidence_digest"] or guard["evidence_digest"] != row["evidence_digest"]:
                raise ValueError()
            if evidence["report"] != json.loads(row["report_state"]):
                raise ValueError()
            if not evidence["changes"] or payload != self._payload(row, evidence, row["evidence_digest"]):
                raise ValueError()
        except (ValueError, TypeError, KeyError):
            raise Blocked("ads_rule_evidence_or_payload_changed") from None
        return row, rule, evidence

    def guard_update(self, subject, payload, current_keywords, *, job_id=None, today=None, now=None, daily_spend=None):
        today = today or datetime.now(timezone.utc).date()
        now = _now(now)
        with self.store.engine.connect() as db:
            row, rule, evidence = self._child(db, subject, payload)
            self._cooldown(row, rule, now, job_id)
        if evidence["day"] != today.isoformat():
            raise Blocked("ads_rule_evidence_stale")
        _fresh_report(evidence["report"], now)
        start, end = report_window(rule, today)
        metrics = _metrics(evidence["metrics"], rule, start, end)
        snapshot = _keywords(current_keywords, set(rule.keyword_ids))
        # Final snapshots may include only the changed keywords; immutable
        # evidence supplies held items, while every sent item must be fresh.
        changed_ids = {change["keywordId"] for change in payload["changes"]}
        if {str(item["keywordId"]) for item in snapshot} != changed_ids:
            raise Blocked("ads_rule_snapshot_identity_changed")
        old = {str(item["keywordId"]): item for item in evidence["current_keywords"]}
        for item in snapshot:
            if item != old[str(item["keywordId"])]:
                raise Blocked("ads_changed_since_queued")
        spend = _spend(daily_spend, rule, today, now)
        recomputed = self._changes(rule, metrics, evidence["current_keywords"], spend, today)
        if recomputed != payload["changes"]:
            raise Blocked("ads_rule_evidence_or_spend_changed")
        return True

    def _lease_child(self, db, subject, payload, job_id, lease):
        company = self.store.identity(subject)["company"]
        if not isinstance(lease, str) or not lease:
            raise Blocked("ads_rule_child_lease_missing")
        child = db.execute(select(jobs.c.company, jobs.c.payload, jobs.c.lease_until,
            runtime.c.phase, runtime.c.write_started).join(runtime, runtime.c.job_id == jobs.c.id)
            .where(jobs.c.id == job_id, jobs.c.company == company, jobs.c.kind == "ads_update",
                   jobs.c.status == "running", jobs.c.lease == lease,
                   jobs.c.lease_until >= time.time()).with_for_update()).mappings().first()
        if not child or json.loads(child["payload"]) != payload:
            raise Blocked("ads_rule_child_lease_unavailable")
        self._lease_live(child)
        return child

    def _lease_live(self, child):
        if child["lease_until"] < time.time():
            raise Blocked("ads_rule_child_lease_expired")

    def reserve_update(self, subject, payload, job_id, now=None, *, lease):
        now = _now(now)
        with self.store.engine.begin() as db:
            # All reservation transitions lock job/runtime before rule, matching
            # Store's worker fencing order. Never acquire a company lock here.
            child = self._lease_child(db, subject, payload, job_id, lease)
            row, rule, _ = self._child(db, subject, payload, lock=True)
            self._cooldown(row, rule, now, job_id)
            self._lease_live(child)
            if child["write_started"] or child["phase"] != "execute":
                raise Blocked("ads_rule_child_write_already_started")
            if row["pending_job"] == job_id:
                # A reclaimed lease may take over only a demonstrably unsent
                # child. Recovery never requeues an ambiguous marked write.
                if row["pending_lease"] != lease:
                    db.execute(update(ads_rules).where(ads_rules.c.id == row["id"])
                        .values(pending_lease=lease, last_attempt=now))
                return
            changed = db.execute(update(ads_rules).where(ads_rules.c.id == row["id"], ads_rules.c.pending_job.is_(None),
                ads_rules.c.version == row["version"]).values(pending_job=job_id, pending_lease=lease, last_attempt=now))
            if changed.rowcount != 1:
                raise Blocked("ads_rule_write_pending_reconciliation")

    def release_not_sent(self, subject, payload, job_id, *, lease):
        """Internal worker only: caller proves definite non-send/rejection first."""
        with self.store.engine.begin() as db:
            child = self._lease_child(db, subject, payload, job_id, lease)
            row, _, _ = self._child(db, subject, payload, lock=True, sending=False)
            if row["pending_job"] != job_id or row["pending_lease"] != lease or child["phase"] != "execute":
                raise Blocked("ads_rule_reservation_mismatch")
            self._lease_live(child)
            db.execute(update(ads_rules).where(ads_rules.c.id == row["id"]).values(pending_job=None, pending_lease=None))

    def mark_applied(self, subject, payload, job_id, now=None, *, lease):
        """Internal worker only, after all sent keyword bids match read-back."""
        now = _now(now)
        with self.store.engine.begin() as db:
            child = self._lease_child(db, subject, payload, job_id, lease)
            row, _, _ = self._child(db, subject, payload, lock=True, sending=False)
            if row["pending_job"] != job_id or child["phase"] != "reconcile" or child["write_started"]:
                raise Blocked("ads_rule_reservation_mismatch")
            self._lease_live(child)
            db.execute(update(ads_rules).where(ads_rules.c.id == row["id"])
                .values(pending_job=None, pending_lease=None, last_applied=now))
