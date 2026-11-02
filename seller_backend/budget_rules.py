"""Standing, company-bound campaign daily-budget policies. No model or provider transport.

Only trusted worker code may call update_report/plan with gateway-fetched data.
Tool callers supply the standing policy, never performance metrics or evidence.
"""
import hashlib
import json
import math
import secrets
import time
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_UP, localcontext
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import (Boolean, Column, Float, MetaData, String, Table, Text,
                        UniqueConstraint, insert, select, update)

from .ads_ops import _id, _date, _evidence_rows, _evidence_count, _evidence_money
from .errors import Blocked
from .store import companies, identities, jobs, runtime


budget_rule_meta = MetaData()
budget_rules = Table("budget_rules", budget_rule_meta,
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


class BudgetRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    region: Literal["NA", "EU", "FE"]
    profile_id: Identifier
    currency: Literal["USD", "GBP", "INR", "CAD", "MXN", "EUR"]
    campaign_ids: list[Identifier] = Field(min_length=1, max_length=25)
    target_acos: Decimal = Field(gt=0, le=1, allow_inf_nan=False)
    min_clicks: int = Field(strict=True, ge=20, le=1000000)
    min_spend: Decimal = Field(gt=0, le=1000000, allow_inf_nan=False)
    min_daily_budget: Decimal = Field(ge=Decimal(".01"), le=10000, allow_inf_nan=False)
    max_daily_budget: Decimal = Field(ge=Decimal(".01"), le=10000, allow_inf_nan=False)
    max_step: Decimal = Field(default=Decimal(".05"), gt=0, le=Decimal(".10"), allow_inf_nan=False)
    cooldown_seconds: int = Field(default=86400, strict=True, ge=86400, le=2592000)
    reporting_window_days: int = Field(default=14, strict=True, ge=14, le=31)
    reporting_lag_days: int = Field(default=15, strict=True, ge=15, le=60)
    max_combined_daily_budget: Decimal = Field(gt=0, le=25000000, allow_inf_nan=False)
    max_daily_spend: Decimal = Field(gt=0, le=1000000, allow_inf_nan=False)
    interval_seconds: int = Field(default=3600, strict=True, ge=3600, le=86400)
    enabled: bool = True

    @model_validator(mode="after")
    def bounds(self):
        if self.min_daily_budget > self.max_daily_budget:
            raise ValueError("Invalid daily-budget bounds")
        if len(set(self.campaign_ids)) != len(self.campaign_ids):
            raise ValueError("Campaign IDs must be unique")
        if self.reporting_window_days + self.reporting_lag_days > 95:
            raise ValueError("Reporting range exceeds retention")
        if self.min_daily_budget * len(self.campaign_ids) > self.max_combined_daily_budget:
            raise ValueError("Combined ceiling cannot fit minimum budgets")
        for amount in (self.min_daily_budget, self.max_daily_budget, self.max_combined_daily_budget):
            if amount != amount.quantize(Decimal(".01")):
                raise ValueError("Budget bounds require currency cents")
        return self


def report_window(rule, today=None):
    today = _today(today)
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
        raise Blocked("budget_rule_report_generation_time_missing")
    requested_at = _now(report["requested_at"])
    if not 0 <= now - requested_at <= 86400:
        raise Blocked("budget_rule_report_generation_stale_or_future")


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


def _today(value):
    # The worker resolves this from verified Ads profile timezone, never the
    # server clock or a request-body date. Fail closed when that is unavailable.
    if type(value) is not date:
        raise Blocked("budget_rule_profile_local_date_required")
    return value


def _spend(value, rule, today, now):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"cost", "currency", "day", "fetched_at", "requested_at"}:
        raise Blocked("invalid_budget_daily_spend_provenance")
    fetched, requested = _now(value["fetched_at"]), _now(value["requested_at"])
    if (value["currency"] != rule.currency or value["day"] != today.isoformat()
            or not 0 <= now - requested <= 3600 or not requested <= fetched <= now):
        raise Blocked("stale_or_mismatched_budget_daily_spend")
    try:
        cost = str(_evidence_money(value["cost"]))
    except (ValueError, TypeError, ArithmeticError):
        raise Blocked("invalid_budget_daily_spend") from None
    return {"cost": cost, "currency": rule.currency,
            "day": today.isoformat(), "fetched_at": fetched, "requested_at": requested}


def _campaigns(value, allowed):
    if not isinstance(value, list) or len(value) != len(allowed):
        raise Blocked("invalid_budget_campaign_snapshot")
    found = {}
    for row in value:
        if not isinstance(row, dict):
            raise Blocked("invalid_budget_campaign_snapshot")
        ident = str(row.get("campaignId", ""))
        if ident not in allowed or ident in found or row.get("state") != "ENABLED":
            raise Blocked("budget_campaign_not_active_or_scoped")
        # Snapshots come exclusively from the SP /sp/campaigns/list endpoint.
        # Reject explicitly conflicting product metadata if a gateway adds it.
        if row.get("adProduct", "SPONSORED_PRODUCTS") != "SPONSORED_PRODUCTS":
            raise Blocked("budget_campaign_not_sponsored_products")
        budget = row.get("budget")
        if not isinstance(budget, dict) or budget.get("budgetType") != "DAILY":
            raise Blocked("budget_campaign_requires_daily_budget")
        amount = _decimal(budget.get("budget"))
        if not Decimal(".01") <= amount <= 1000000 or amount != amount.quantize(Decimal(".01")):
            raise Blocked("invalid_budget_campaign_budget")
        found[ident] = row
    ordered = [found[key] for key in sorted(found)]
    if len(_json(ordered).encode()) > 100000:
        raise Blocked("budget_campaign_snapshot_too_large")
    return ordered


def normalize_campaign_report(rows, *, campaign_ids, currency, start_date, end_date):
    """Validate every row before selecting scope from a completed backend report.

    Missing campaign-days represent no reported activity. The worker establishes
    authorized profile, completed report ID, report window and generation time.
    """
    _evidence_rows(rows)
    start, end = _date(start_date), _date(end_date)
    if start > end or (end - start).days >= 31:
        raise ValueError("Bounded exact campaign report window required")
    selected = [_id(value) for value in campaign_ids]
    if not 1 <= len(selected) <= 25 or len(set(selected)) != len(selected):
        raise ValueError("Unique bounded campaign scope required")
    totals = {key: {"clicks": 0, "cost": Decimal(0), "sales14d": Decimal(0)} for key in selected}
    required = {"date", "campaignId", "cost", "sales14d", "purchases14d", "clicks",
                "impressions", "campaignBudgetCurrencyCode"}
    seen = set()
    with localcontext() as context:
        context.prec = 50
        for row in rows:
            if not required <= set(row):
                raise ValueError("Complete campaign report columns required")
            key, observed = _id(row["campaignId"]), _date(row["date"])
            if not start <= observed <= end or row["campaignBudgetCurrencyCode"] != currency:
                raise ValueError("Campaign report date or currency mismatch")
            if (key, observed) in seen:
                raise ValueError("Duplicate campaign and date row")
            seen.add((key, observed))
            clicks = _evidence_count(row["clicks"])
            _evidence_count(row["impressions"])
            _evidence_count(row["purchases14d"])
            cost, sales = _evidence_money(row["cost"]), _evidence_money(row["sales14d"])
            if key in totals:
                total = totals[key]
                total["clicks"] = _evidence_count(total["clicks"] + clicks)
                total["cost"] = _evidence_money(total["cost"] + cost)
                total["sales14d"] = _evidence_money(total["sales14d"] + sales)
    return [{"campaign_id": key, "currency": currency, "start_date": start_date, "end_date": end_date,
             "clicks": totals[key]["clicks"], "cost": str(totals[key]["cost"]),
             "sales14d": str(totals[key]["sales14d"])} for key in sorted(totals)]


def _metrics(rows, rule, start, end):
    if not isinstance(rows, list) or len(rows) != len(rule.campaign_ids):
        raise Blocked("invalid_budget_report_evidence")
    found = {}
    fields = {"campaign_id", "currency", "start_date", "end_date", "clicks", "cost", "sales14d"}
    for row in rows:
        if not isinstance(row, dict) or set(row) != fields:
            raise Blocked("invalid_budget_report_evidence")
        key = row["campaign_id"]
        if key not in rule.campaign_ids or key in found or row["currency"] != rule.currency:
            raise Blocked("budget_report_identity_or_currency_mismatch")
        if row["start_date"] != start or row["end_date"] != end:
            raise Blocked("budget_report_window_mismatch")
        try:
            _evidence_count(row["clicks"])
            found[key] = dict(row, cost=str(_evidence_money(row["cost"])),
                              sales14d=str(_evidence_money(row["sales14d"])))
        except (ValueError, TypeError, ArithmeticError):
            raise Blocked("invalid_budget_report_evidence") from None
    return [found[key] for key in sorted(found)]


class BudgetRules:
    def __init__(self, store):
        self.store = store

    def _profile(self, subject, rule):
        binding = self.store.allowed_ads_profiles(subject, rule.region).get(rule.profile_id)
        active = any(row["provider"] == "ads" and row["region"] == rule.region and row["active"]
                     for row in self.store.connections(subject))
        if not binding or binding["currency"] != rule.currency or not active:
            raise Blocked("budget_rule_profile_unavailable")

    def _row(self, db, company, ident, lock=False):
        query = select(budget_rules).where(budget_rules.c.company == company, budget_rules.c.id == ident)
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
            raise Blocked("budget_rule_write_pending_reconciliation")
        if row["last_applied"] is not None and now < row["last_applied"] + rule.cooldown_seconds:
            raise Blocked("budget_rule_cooldown")

    def save(self, subject, rule):
        rule = rule if isinstance(rule, BudgetRule) else BudgetRule.model_validate(rule)
        company = self.store.identity(subject)["company"]
        self._profile(subject, rule)
        with self.store.engine.begin() as db:
            db.execute(select(companies).where(companies.c.id == company).with_for_update()).one()
            old = db.execute(select(budget_rules).where(budget_rules.c.company == company,
                budget_rules.c.region == rule.region, budget_rules.c.profile_id == rule.profile_id).with_for_update()).mappings().first()
            if old and old["pending_job"]:
                raise Blocked("budget_rule_write_pending_reconciliation")
            ident = old["id"] if old else secrets.token_hex(16)
            version = secrets.token_hex(16)
            values = dict(subject=subject, body=rule.model_dump_json(), currency=rule.currency,
                version=version, enabled=rule.enabled, next_at=0, report_state=None, evidence=None, evidence_digest=None)
            if old:
                db.execute(update(budget_rules).where(budget_rules.c.id == ident).values(**values))
            else:
                db.execute(insert(budget_rules).values(id=ident, company=company, region=rule.region,
                    profile_id=rule.profile_id, **values))
            db.execute(update(companies).where(companies.c.id == company).values(policy_version=secrets.token_hex(16)))
            self.store.record(db, subject, company, "budget_rule.saved")
        return {"id": ident, "version": version, "enabled": rule.enabled}

    def list(self, subject):
        company = self.store.identity(subject)["company"]
        with self.store.engine.connect() as db:
            return [dict(row) for row in db.execute(select(budget_rules).where(budget_rules.c.company == company)
                .order_by(budget_rules.c.id).limit(100)).mappings()]

    def get(self, subject, ident):
        company = self.store.identity(subject)["company"]
        with self.store.engine.connect() as db:
            row = self._row(db, company, ident)
        return row, BudgetRule.model_validate_json(row["body"])

    def schedule(self, now=None):
        now = _now(now)
        result = []
        with self.store.engine.connect() as db:
            due = db.execute(select(budget_rules).join(companies, companies.c.id == budget_rules.c.company).where(
                budget_rules.c.enabled.is_(True), companies.c.enabled.is_(True), budget_rules.c.next_at <= now,
                budget_rules.c.pending_job.is_(None)).limit(100)).mappings().all()
        for row in due:
            rule = BudgetRule.model_validate_json(row["body"])
            if row["last_applied"] is not None and now < row["last_applied"] + rule.cooldown_seconds:
                continue
            try:
                self._profile(row["subject"], rule)
                payload = {"rule_id": row["id"], "version": row["version"], "region": rule.region}
                dedup = f"budget-rule-tick:{row['id']}:{row['version']}:{int(now // rule.interval_seconds)}"
                ident = self.store.enqueue(row["subject"], "ads_budget_rule", payload, dedup, True)
            except (Blocked, LookupError, PermissionError, ValueError):
                continue
            with self.store.engine.begin() as db:
                db.execute(update(budget_rules).where(budget_rules.c.id == row["id"], budget_rules.c.version == row["version"])
                    .values(next_at=now + rule.interval_seconds))
            result.append(ident)
        return result

    def _planner(self, db, job):
        saved = db.execute(select(jobs.c.company, jobs.c.payload, runtime.c.subject).join(runtime, runtime.c.job_id == jobs.c.id)
            .where(jobs.c.id == job["id"], jobs.c.lease == job["lease"], jobs.c.kind == "ads_budget_rule",
                   jobs.c.status == "running", jobs.c.lease_until >= time.time()).with_for_update()).mappings().first()
        if not saved:
            raise Blocked("budget_rule_planner_lease_expired")
        who = db.execute(select(identities).where(identities.c.subject == saved["subject"],
                                                identities.c.company == saved["company"])).first()
        if not who:
            raise Blocked("budget_rule_actor_unavailable")
        payload = json.loads(saved["payload"])
        row = self._row(db, saved["company"], payload["rule_id"], lock=True)
        rule = BudgetRule.model_validate_json(row["body"])
        if row["version"] != payload["version"] or rule.region != payload["region"]:
            raise Blocked("budget_rule_changed")
        self._enabled(db, row, rule)
        self._profile(saved["subject"], rule)
        return row, rule

    def update_report(self, job, report_id, start_date, end_date, requested_at=None):
        if not isinstance(report_id, str) or not 1 <= len(report_id) <= 128:
            raise Blocked("invalid_budget_rule_report_id")
        try:
            start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
        except (ValueError, TypeError):
            raise Blocked("invalid_budget_rule_report_window") from None
        with self.store.engine.begin() as db:
            row, rule = self._planner(db, job)
            if (end - start).days + 1 != rule.reporting_window_days:
                raise Blocked("ads_report_window_mismatch")
            if row["pending_job"]:
                raise Blocked("budget_rule_write_pending_reconciliation")
            old = json.loads(row["report_state"]) if row["report_state"] else None
            same_report = old and old.get("report_id") == report_id
            if same_report and (old.get("start_date") != start_date or old.get("end_date") != end_date):
                raise Blocked("budget_rule_report_window_changed")
            if same_report and "requested_at" in old:
                acquired = _now(old["requested_at"])
                if requested_at is not None and _now(requested_at) != acquired:
                    raise Blocked("budget_rule_report_generation_time_changed")
            else:
                if requested_at is None:
                    raise Blocked("budget_rule_report_generation_time_missing")
                acquired = _now(requested_at)
            state = {"report_id": report_id, "start_date": start_date,
                     "end_date": end_date, "requested_at": acquired}
            if old != state:
                db.execute(update(budget_rules).where(budget_rules.c.id == row["id"])
                    .values(report_state=_json(state), evidence=None, evidence_digest=None))

    def _changes(self, rule, metrics, current_campaigns, daily_spend, today):
        current = {str(row["campaignId"]): row for row in current_campaigns}
        changes = []
        total = sum((_decimal(row["budget"]["budget"]) for row in current_campaigns), Decimal(0))
        # This is a configured-scope ceiling, never an account-wide assertion.
        if total > rule.max_combined_daily_budget:
            raise Blocked("budget_configured_scope_ceiling_exceeded")
        for metric in metrics:
            ident = metric["campaign_id"]
            amount = _decimal(current[ident]["budget"]["budget"])
            if not rule.min_daily_budget <= amount <= rule.max_daily_budget:
                raise Blocked("budget_current_outside_policy_bounds")
            if metric["clicks"] < rule.min_clicks or _decimal(metric["cost"]) < rule.min_spend:
                continue
            cost, sales = _decimal(metric["cost"]), _decimal(metric["sales14d"])
            ratio = cost / sales if sales else None
            if ratio is None or ratio > rule.target_acos * Decimal("1.1"):
                proposed = max(rule.min_daily_budget, amount * (1 - rule.max_step))
                proposed = proposed.quantize(Decimal(".01"), rounding=ROUND_UP)
            elif ratio < rule.target_acos * Decimal(".9"):
                if daily_spend is None or _decimal(daily_spend["cost"]) >= rule.max_daily_spend:
                    continue
                proposed = min(rule.max_daily_budget, amount * (1 + rule.max_step))
                proposed = proposed.quantize(Decimal(".01"), rounding=ROUND_DOWN)
            else:
                continue
            if proposed == amount or abs(proposed - amount) > amount * rule.max_step:
                continue
            changes.append({"campaignId": ident, "budget": float(proposed)})
        # Provider batches need not be atomic.
        # Do not fund increases from simultaneous reductions: each intermediate
        # provider ordering must also fit the existing-scope ceiling.
        increases = sum((max(Decimal(0), _decimal(c["budget"]) -
            _decimal(current[c["campaignId"]]["budget"]["budget"])) for c in changes), Decimal(0))
        if total + increases > rule.max_combined_daily_budget:
            changes = [c for c in changes if _decimal(c["budget"]) <
                       _decimal(current[c["campaignId"]]["budget"]["budget"])]
        return changes

    def _payload(self, row, evidence, digest):
        identifiers = {change["campaignId"] for change in evidence["changes"]}
        snapshot = [item for item in evidence["current_campaigns"] if str(item["campaignId"]) in identifiers]
        return {"region": row["region"], "profile_id": row["profile_id"], "entity": "campaigns",
                "changes": evidence["changes"], "expected": _digest(snapshot),
                "_budget_rule": {"id": row["id"], "version": row["version"], "evidence_digest": digest}}

    def plan(self, job, rows, current_campaigns, *, today=None, now=None, daily_spend=None):
        now = _now(now)
        today = _today(today)
        with self.store.engine.begin() as db:
            row, rule = self._planner(db, job)
            self._cooldown(row, rule, now)
            start, end = report_window(rule, today)
            report = json.loads(row["report_state"]) if row["report_state"] else {}
            if report.get("start_date") != start or report.get("end_date") != end or not report.get("report_id"):
                raise Blocked("budget_rule_report_missing_or_stale")
            _fresh_report(report, now)
            try:
                normalized = normalize_campaign_report(rows, campaign_ids=rule.campaign_ids,
                    currency=rule.currency, start_date=start, end_date=end)
                metrics = _metrics(normalized, rule, start, end)
            except (ValueError, TypeError, KeyError, ArithmeticError):
                raise Blocked("invalid_budget_report_evidence") from None
            snapshot = _campaigns(current_campaigns, set(rule.campaign_ids))
            spend = _spend(daily_spend, rule, today, now)
            changes = self._changes(rule, metrics, snapshot, spend, today)
            evidence = {"report": report, "metrics": metrics, "current_campaigns": snapshot,
                        "daily_spend": spend, "changes": changes, "day": today.isoformat()}
            digest = _digest(evidence)
            if row["evidence_digest"] and row["evidence_digest"] != digest:
                raise Blocked("budget_rule_evidence_immutable")
            if not changes:
                return {"code": "no_permitted_budget_change"}
            db.execute(update(budget_rules).where(budget_rules.c.id == row["id"])
                .values(evidence=_json(evidence), evidence_digest=digest))
            return {"code": "planned", "payload": self._payload(row, evidence, digest),
                    "dedup": f"budget-rule:{row['id']}:{row['version']}:{digest}"}

    def _child(self, db, subject, payload, *, lock=False, sending=True):
        guard = payload.get("_budget_rule")
        if not isinstance(guard, dict) or set(guard) != {"id", "version", "evidence_digest"}:
            raise Blocked("budget_rule_guard_missing")
        company = self.store.identity(subject)["company"]
        try:
            row = self._row(db, company, guard["id"], lock=lock)
        except LookupError:
            raise Blocked("budget_rule_unavailable") from None
        rule = BudgetRule.model_validate_json(row["body"])
        if guard["version"] != row["version"]:
            raise Blocked("budget_rule_changed")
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
            raise Blocked("budget_rule_evidence_or_payload_changed") from None
        return row, rule, evidence

    def guard_update(self, subject, payload, current_campaigns, *, job_id=None, today=None, now=None, daily_spend=None):
        today = _today(today)
        now = _now(now)
        with self.store.engine.connect() as db:
            row, rule, evidence = self._child(db, subject, payload)
            self._cooldown(row, rule, now, job_id)
        if evidence["day"] != today.isoformat():
            raise Blocked("budget_rule_evidence_stale")
        _fresh_report(evidence["report"], now)
        start, end = report_window(rule, today)
        metrics = _metrics(evidence["metrics"], rule, start, end)
        snapshot = _campaigns(current_campaigns, set(rule.campaign_ids))
        # Every selected campaign, including held ones, is freshly fetched.
        # Otherwise an external increase to a held campaign can evade the sum.
        if snapshot != evidence["current_campaigns"]:
            raise Blocked("ads_changed_since_queued")
        spend = _spend(daily_spend, rule, today, now)
        recomputed = self._changes(rule, metrics, snapshot, spend, today)
        if recomputed != payload["changes"]:
            raise Blocked("budget_rule_evidence_or_spend_changed")
        return True

    def _lease_child(self, db, subject, payload, job_id, lease):
        company = self.store.identity(subject)["company"]
        if not isinstance(lease, str) or not lease:
            raise Blocked("budget_rule_child_lease_missing")
        child = db.execute(select(jobs.c.company, jobs.c.payload, jobs.c.lease_until,
            runtime.c.phase, runtime.c.write_started).join(runtime, runtime.c.job_id == jobs.c.id)
            .where(jobs.c.id == job_id, jobs.c.company == company, jobs.c.kind == "ads_update",
                   jobs.c.status == "running", jobs.c.lease == lease,
                   jobs.c.lease_until >= time.time()).with_for_update()).mappings().first()
        if not child or json.loads(child["payload"]) != payload:
            raise Blocked("budget_rule_child_lease_unavailable")
        self._lease_live(child)
        return child

    def _lease_live(self, child):
        if child["lease_until"] < time.time():
            raise Blocked("budget_rule_child_lease_expired")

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
                raise Blocked("budget_rule_child_write_already_started")
            if row["pending_job"] == job_id:
                # A reclaimed lease may take over only a demonstrably unsent
                # child. Recovery never requeues an ambiguous marked write.
                if row["pending_lease"] != lease:
                    db.execute(update(budget_rules).where(budget_rules.c.id == row["id"])
                        .values(pending_lease=lease, last_attempt=now))
                return
            changed = db.execute(update(budget_rules).where(budget_rules.c.id == row["id"], budget_rules.c.pending_job.is_(None),
                budget_rules.c.version == row["version"]).values(pending_job=job_id, pending_lease=lease, last_attempt=now))
            if changed.rowcount != 1:
                raise Blocked("budget_rule_write_pending_reconciliation")

    def release_not_sent(self, subject, payload, job_id, *, lease):
        """Internal worker only: caller proves definite non-send/rejection first."""
        with self.store.engine.begin() as db:
            child = self._lease_child(db, subject, payload, job_id, lease)
            row, _, _ = self._child(db, subject, payload, lock=True, sending=False)
            if row["pending_job"] != job_id or row["pending_lease"] != lease or child["phase"] != "execute":
                raise Blocked("budget_rule_reservation_mismatch")
            self._lease_live(child)
            db.execute(update(budget_rules).where(budget_rules.c.id == row["id"]).values(pending_job=None, pending_lease=None))

    def mark_applied(self, subject, payload, job_id, now=None, *, lease):
        """Internal worker only, after all sent campaign daily budgets match read-back."""
        now = _now(now)
        with self.store.engine.begin() as db:
            child = self._lease_child(db, subject, payload, job_id, lease)
            row, _, _ = self._child(db, subject, payload, lock=True, sending=False)
            if row["pending_job"] != job_id or child["phase"] != "reconcile" or child["write_started"]:
                raise Blocked("budget_rule_reservation_mismatch")
            self._lease_live(child)
            db.execute(update(budget_rules).where(budget_rules.c.id == row["id"])
                .values(pending_job=None, pending_lease=None, last_applied=now))
