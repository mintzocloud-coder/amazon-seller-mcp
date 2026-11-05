"""Sponsored Display adapter; separate from the Sponsored Products adapter.

Own entity path (/sd/...) and own media: plain application/json for most
endpoints, plus the versioned sd* types for budget usage, budget
recommendations, forecasts, targeting recommendations (v3.5) and bid
recommendations (v3.4), and the v4.0 headline recommendation pair. It never
routes through /sp/ or /sb/ and never uses SP/SB media types, SP floors, or
SP ceilings.

Transport and authorization are delegated to the shared AdsOps instance
(profile ownership, ads approval gate, before-send fence, 429 handling in the
transport layer). SD shapes differ from SP/SB in ways this adapter does not
paper over: bulk create/update bodies are BARE ARRAYS (not enveloped),
bulk responses are bare arrays of {code, description, <entity>Id} where code
is an HTTP status string, list endpoints are GETs with comma-joined query
filters, states are lowercase (enabled/paused/archived), and SD campaign
dates are YYYYMMDD. Money validation claims NO SD floor or ceiling: the
pinned SD schemas state no universal bid/budget floor, so provider
marketplace limits govern. Local bounds are spec batch sizes and string
lengths only.

Report download is WORKER-ONLY: GET /v2/reports/{reportId}/download
returns a 307 redirect whose Location is an AWS S3 path expiring after 30
seconds (pinned SD model). report_download_contract captures that Location
without following it and validates it against the operator-configured
download host allowlist; the location is a bearer secret and is never
returned in an MCP result or log. The status endpoint is wired with URL
keys stripped. The worker fetch (gateway.ads_sd_report_rows) streams the
contract location unauthenticated, redirects off, byte-capped, and
decodes with decode_sd_report. SD report creation via the deprecated v2
POST /sd/{recordType}/report is deliberately NOT wired (deprecated
endpoint; the project's rule bars deprecated APIs without a documented
compatibility requirement) — the v2 status/contract/fetch pieces remain
for v2 reportIds obtained outside this tree, while new SD reporting
goes through Reporting v3 (create_report kinds sd_campaigns/sd_ad_groups/
sd_targets in ads_ops).
"""
import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from .errors import Rejected, UncertainWrite

JSON_MEDIA = 'application/json'
BUDGET_USAGE_MEDIA = 'application/vnd.sdcampaignbudgetusage.v1+json'
BUDGET_REC_MEDIA = 'application/vnd.sdbudgetrecommendations.v3+json'
FORECAST_MEDIA = 'application/vnd.sdforecasts.v3.1+json'
TARGET_REC_MEDIA = 'application/vnd.sdtargetingrecommendations.v3.5+json'
TARGET_BID_REC_MEDIA = 'application/vnd.sdtargetingrecommendations.v3.4+json'
HEADLINE_REQ_MEDIA = 'application/vnd.sdheadlinerecommendationrequest.v4.0+json'
HEADLINE_RESP_MEDIA = 'application/vnd.sdheadlinerecommendationresponse.v4.0+json'

SD_STATES = {'enabled', 'paused', 'archived'}
MAX_JSON_CHARS = 100000


def _sd_int_id(value):
    if isinstance(value, bool):
        raise ValueError('SD numeric identifier required')
    if isinstance(value, int):
        if value <= 0:
            raise ValueError('SD numeric identifier required')
        return value
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,30}', value) and int(value) > 0:
        return int(value)
    raise ValueError('SD numeric identifier required')


def _sd_str_id(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 100 or any(ord(c) < 32 for c in value):
        raise ValueError('SD string identifier required (nonempty string, max 100 chars)')
    return value


def _sd_name(value, maximum=255):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum or any(ord(c) < 32 for c in value):
        raise ValueError('SD name required')
    return value.strip()


def _sd_state(value):
    if value not in SD_STATES:
        raise ValueError('SD states are enabled, paused and archived')
    return value


def _sd_date(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{8}', value):
        raise ValueError('SD date must be YYYYMMDD')
    try:
        datetime.strptime(value, '%Y%m%d')
    except ValueError as exc:
        raise ValueError('SD date must be YYYYMMDD') from exc
    return value


def _positive_money(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError('Positive SD amount required')
    try:
        amount = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError('Positive SD amount required') from exc
    if amount <= 0 or amount != amount or amount in (float('inf'), float('-inf')):
        raise ValueError('Positive SD amount required')
    return amount


def _bounded_json(value):
    if len(json.dumps(value, allow_nan=False)) > MAX_JSON_CHARS:
        raise ValueError('SD payload exceeds local JSON bound')
    return value


def _bounded_dict(value):
    if not isinstance(value, dict) or not value:
        raise ValueError('Nonempty SD object required')
    return _bounded_json(value)


def _bounded_list(value, minimum, maximum):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError('SD list of %d to %d items required' % (minimum, maximum))
    return value


def _filter_value(ids):
    _bounded_list(ids, 1, 100)
    return ','.join(str(_sd_int_id(value)) for value in ids)


def _object(data):
    if not isinstance(data, dict):
        raise Rejected('invalid_sd_response')
    return data


def _strip_urls(data):
    """Drop any URL-bearing keys from a status payload (bearer-secret rule)."""
    return {key: value for key, value in data.items() if 'url' not in key.lower()}


# Pinned SD model: the download redirect Location is an AWS S3 path, not a
# CloudFront distribution, so the S3 branch of the AdsOps host pattern is
# required here even when the operator allowlist also holds CloudFront hosts.
_SD_S3_HOST = r'(?:[a-z0-9][a-z0-9.-]{0,61}\.)?s3(?:[.-](?:[a-z]{2}(?:-gov)?-[a-z]+-\d|external-1))?\.amazonaws\.com'


@dataclass(frozen=True)
class SdReportDownloadContract:
    # Signed locations are bearer <redacted> and intentionally absent from repr/status.
    location: str = field(repr=False)
    issued_at: datetime
    expires_at: datetime
    max_compressed_bytes: int = 10_000_000
    max_uncompressed_bytes: int = 50_000_000
    follow_redirects: bool = False
    send_authorization: bool = False

    def is_fresh(self, now=None):
        """True only while the 30-second S3 path is still usable."""
        now = now or datetime.now(timezone.utc)
        return now < self.expires_at


def validate_sd_download_location(location, download_hosts):
    """Validate an SD download redirect Location. Raises Rejected, never a URL.

    Mirrors the SP report contract's URL rules, plus the SD-specific S3-only
    host requirement from the pinned model. The caller (worker) must still
    fetch within the 30-second expiry; validation alone does not extend it.
    """
    if (not isinstance(location, str) or not location or len(location) > 16384
            or any(ord(char) < 33 or ord(char) == 127 for char in location) or '\\' in location):
        raise Rejected('invalid_sd_report_location')
    try:
        parts = urlsplit(location)
        valid = (parts.scheme == 'https' and parts.hostname in download_hosts
                 and re.fullmatch(_SD_S3_HOST, parts.hostname) is not None
                 and not parts.username and not parts.password and parts.port is None
                 and parts.netloc == parts.hostname and not parts.fragment and bool(parts.path))
    except (ValueError, TypeError, AttributeError):
        valid = False
    if not valid:
        raise Rejected('invalid_sd_report_location')
    return location


def decode_sd_report(payload, *, max_bytes=10_000_000, max_uncompressed_bytes=50_000_000, max_rows=100000):
    """Decode bounded SD v2 report bytes into a list of row dicts.

    The pinned SD model does not state the v2 file encoding, so both
    sponsored-ads report encodings are accepted, nothing else: GZIP_JSON
    (via the shared decode_report) or plain JSON. Either way the result
    must be a list of dict rows within the caps, with finite floats;
    anything else fails closed. The worker fetch (gateway) enforces the
    same byte cap on the wire before this runs.
    """
    if not isinstance(payload, bytes) or not payload or len(payload) > max_bytes:
        raise ValueError('SD report size exceeded')
    try:
        from .ads_ops import decode_report
        return decode_report(payload, max_compressed_bytes=max_bytes,
                             max_uncompressed_bytes=max_uncompressed_bytes, max_rows=max_rows)
    except ValueError:
        pass
    def reject_constant(value):
        raise ValueError('Nonfinite SD report value')
    def finite_float(value):
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError('Nonfinite SD report value')
        return parsed
    try:
        data = json.loads(payload, parse_constant=reject_constant, parse_float=finite_float)
    except (UnicodeError, RecursionError, ValueError) as exc:
        raise ValueError('Invalid SD report payload') from exc
    if not isinstance(data, list) or len(data) > max_rows or any(not isinstance(row, dict) for row in data):
        raise ValueError('Bounded SD report row array required')
    return data


class SponsoredDisplayOps:
    """SD adapter. Constructed with the shared AdsOps instance (gateway.sd)."""

    def __init__(self, sp):
        self._sp = sp

    async def _request(self, subject, region, profile_id, method, path, *, body=None,
                       media_type=None, accept_type=None, params=None, before_send=None,
                       capture_redirect=False):
        return await self._sp._request(subject, region, profile_id, method, path, body=body,
                                       media_type=media_type, accept_type=accept_type,
                                       params=params, before_send=before_send,
                                       capture_redirect=capture_redirect)

    # -- shared parsing -------------------------------------------------------------
    def _array_outcomes(self, data, id_key, items):
        if not isinstance(data, list) or len(data) != len(items):
            raise UncertainWrite('invalid_sd_mutation_response')
        results = []
        for index, item in enumerate(data):
            if not isinstance(item, dict):
                raise UncertainWrite('invalid_sd_mutation_response')
            code = item.get('code')
            code_text = str(code) if isinstance(code, (str, int)) else ''
            identifier = item.get(id_key)
            if identifier is not None:
                try:
                    identifier = _sd_int_id(identifier) if id_key != 'ruleId' else _sd_str_id(identifier)
                except ValueError as exc:
                    raise UncertainWrite('invalid_sd_result_identity') from exc
            row = {'index': index, 'entity_id': identifier,
                   'status': 'submitted' if code_text.startswith('2') else 'rejected'}
            if row['status'] == 'rejected':
                row['code'] = code_text if re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', code_text) else 'PROVIDER_REJECTED'
            results.append(row)
        return {'results': results, 'readback_required': any(row['status'] != 'rejected' for row in results)}

    def _list_params(self, *, start_index=0, count=100, states=None, ids=None, name=None):
        if type(start_index) is not int or start_index < 0:
            raise ValueError('SD startIndex must be a nonnegative integer')
        if type(count) is not int or not 1 <= count <= 100:
            raise ValueError('SD count must be 1 to 100')
        params = {'startIndex': start_index, 'count': count}
        if states is not None:
            _bounded_list(states, 1, 10)
            params['stateFilter'] = ', '.join(_sd_state(state) for state in states)
        if name is not None:
            params['name'] = _sd_name(name)
        for key, values in (ids or {}).items():
            params[key] = _filter_value(values)
        return params

    async def _get_list(self, subject, region, profile_id, path, key, params):
        data = await self._request(subject, region, profile_id, 'GET', path,
                                   media_type=JSON_MEDIA, params=params)
        if not isinstance(data, list):
            raise Rejected('invalid_sd_list_response')
        return {key: data, 'count': len(data), 'startIndex': params['startIndex']}

    async def _get_one(self, subject, region, profile_id, path):
        data = await self._request(subject, region, profile_id, 'GET', path, media_type=JSON_MEDIA)
        return _object(data)

    def _bulk_items(self, items, *, id_key, required, allowed, check):
        checked = []
        for item in _bounded_list(items, 1, 100):
            if not isinstance(item, dict) or not item:
                raise ValueError('SD object required')
            if id_key is not None and id_key not in item:
                raise ValueError('SD update requires %s' % id_key)
            if required is not None and not required <= set(item):
                raise ValueError('SD create requires %s' % ', '.join(sorted(required)))
            if set(item) - allowed:
                raise ValueError('Unsupported SD fields')
            checked.append(check(item))
        return _bounded_json(checked)

    def _typed_fields(self, item, out):
        if 'state' in item:
            out['state'] = _sd_state(item['state'])
        if 'name' in item:
            out['name'] = _sd_name(item['name'])
        if 'budget' in item:
            out['budget'] = _positive_money(item['budget'])
        if 'budgetType' in item:
            if item['budgetType'] != 'daily':
                raise ValueError('SD budgetType is daily')
            out['budgetType'] = item['budgetType']
        if 'bid' in item:
            out['bid'] = _positive_money(item['bid'])
        if 'defaultBid' in item:
            out['defaultBid'] = _positive_money(item['defaultBid'])
        for field in ('startDate', 'endDate'):
            if field in item:
                out[field] = _sd_date(item[field])
        for field in ('campaignId', 'adGroupId', 'adId', 'targetId'):
            if field in item:
                out[field] = _sd_int_id(item[field])
        return out

    # -- campaigns ------------------------------------------------------------------
    async def list_campaigns(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                             campaign_ids=None, portfolio_ids=None, name=None):
        ids = {}
        if campaign_ids is not None:
            ids['campaignIdFilter'] = campaign_ids
        if portfolio_ids is not None:
            ids['portfolioIdFilter'] = portfolio_ids
        params = self._list_params(start_index=start_index, count=count, states=states, ids=ids, name=name)
        return await self._get_list(subject, region, profile_id, '/sd/campaigns', 'campaigns', params)

    async def get_campaign(self, subject, region, profile_id, campaign_id):
        return await self._get_one(subject, region, profile_id, '/sd/campaigns/' + str(_sd_int_id(campaign_id)))

    async def list_campaigns_extended(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                                      campaign_ids=None, portfolio_ids=None, name=None):
        ids = {}
        if campaign_ids is not None:
            ids['campaignIdFilter'] = campaign_ids
        if portfolio_ids is not None:
            ids['portfolioIdFilter'] = portfolio_ids
        params = self._list_params(start_index=start_index, count=count, states=states, ids=ids, name=name)
        return await self._get_list(subject, region, profile_id, '/sd/campaigns/extended', 'campaigns', params)

    async def get_campaign_extended(self, subject, region, profile_id, campaign_id):
        return await self._get_one(subject, region, profile_id,
                                   '/sd/campaigns/extended/' + str(_sd_int_id(campaign_id)))

    def _campaign_item(self, item):
        out = {}
        for field in ('tactic', 'costType', 'portfolioId'):
            if field in item:
                out[field] = _sd_str_id(item[field]) if field == 'portfolioId' else item[field]
        return self._typed_fields(item, out)

    async def create_campaigns(self, subject, region, profile_id, campaigns, before_send=None):
        items = self._bulk_items(campaigns, id_key=None, required=None,
                                 allowed={'name', 'budgetType', 'budget', 'startDate', 'endDate', 'costType',
                                          'state', 'tactic', 'portfolioId'}, check=self._campaign_item)
        data = await self._request(subject, region, profile_id, 'POST', '/sd/campaigns',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'campaignId', items)

    async def update_campaigns(self, subject, region, profile_id, campaigns, before_send=None):
        items = self._bulk_items(campaigns, id_key='campaignId', required=None,
                                 allowed={'campaignId', 'name', 'budgetType', 'budget', 'startDate', 'endDate',
                                          'costType', 'state', 'tactic', 'portfolioId'}, check=self._campaign_item)
        data = await self._request(subject, region, profile_id, 'PUT', '/sd/campaigns',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'campaignId', items)

    async def delete_campaign(self, subject, region, profile_id, campaign_id, before_send=None):
        data = await self._request(subject, region, profile_id, 'DELETE',
                                   '/sd/campaigns/' + str(_sd_int_id(campaign_id)),
                                   media_type=JSON_MEDIA, before_send=before_send)
        return _object(data)

    # -- ad groups --------------------------------------------------------------------
    async def list_ad_groups(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                             campaign_ids=None, ad_group_ids=None, name=None):
        ids = {}
        if campaign_ids is not None:
            ids['campaignIdFilter'] = campaign_ids
        if ad_group_ids is not None:
            ids['adGroupIdFilter'] = ad_group_ids
        params = self._list_params(start_index=start_index, count=count, states=states, ids=ids, name=name)
        return await self._get_list(subject, region, profile_id, '/sd/adGroups', 'adGroups', params)

    async def get_ad_group(self, subject, region, profile_id, ad_group_id):
        return await self._get_one(subject, region, profile_id, '/sd/adGroups/' + str(_sd_int_id(ad_group_id)))

    async def list_ad_groups_extended(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                                      campaign_ids=None, ad_group_ids=None, name=None):
        ids = {}
        if campaign_ids is not None:
            ids['campaignIdFilter'] = campaign_ids
        if ad_group_ids is not None:
            ids['adGroupIdFilter'] = ad_group_ids
        params = self._list_params(start_index=start_index, count=count, states=states, ids=ids, name=name)
        return await self._get_list(subject, region, profile_id, '/sd/adGroups/extended', 'adGroups', params)

    async def get_ad_group_extended(self, subject, region, profile_id, ad_group_id):
        return await self._get_one(subject, region, profile_id,
                                   '/sd/adGroups/extended/' + str(_sd_int_id(ad_group_id)))

    def _ad_group_item(self, item):
        out = {}
        for field in ('bidOptimization', 'creativeType'):
            if field in item:
                out[field] = item[field]
        return self._typed_fields(item, out)

    async def create_ad_groups(self, subject, region, profile_id, ad_groups, before_send=None):
        items = self._bulk_items(ad_groups, id_key=None, required={'campaignId', 'name', 'state'},
                                 allowed={'campaignId', 'name', 'state', 'defaultBid', 'bidOptimization',
                                          'creativeType'}, check=self._ad_group_item)
        data = await self._request(subject, region, profile_id, 'POST', '/sd/adGroups',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'adGroupId', items)

    async def update_ad_groups(self, subject, region, profile_id, ad_groups, before_send=None):
        items = self._bulk_items(ad_groups, id_key='adGroupId', required=None,
                                 allowed={'adGroupId', 'campaignId', 'name', 'state', 'defaultBid',
                                          'bidOptimization', 'creativeType'}, check=self._ad_group_item)
        data = await self._request(subject, region, profile_id, 'PUT', '/sd/adGroups',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'adGroupId', items)

    async def delete_ad_group(self, subject, region, profile_id, ad_group_id, before_send=None):
        data = await self._request(subject, region, profile_id, 'DELETE',
                                   '/sd/adGroups/' + str(_sd_int_id(ad_group_id)),
                                   media_type=JSON_MEDIA, before_send=before_send)
        return _object(data)

    # -- product ads --------------------------------------------------------------------
    async def list_product_ads(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                               ad_ids=None, ad_group_ids=None, campaign_ids=None):
        ids = {}
        if ad_ids is not None:
            ids['adIdFilter'] = ad_ids
        if ad_group_ids is not None:
            ids['adGroupIdFilter'] = ad_group_ids
        if campaign_ids is not None:
            ids['campaignIdFilter'] = campaign_ids
        params = self._list_params(start_index=start_index, count=count, states=states, ids=ids)
        return await self._get_list(subject, region, profile_id, '/sd/productAds', 'productAds', params)

    async def get_product_ad(self, subject, region, profile_id, ad_id):
        return await self._get_one(subject, region, profile_id, '/sd/productAds/' + str(_sd_int_id(ad_id)))

    async def list_product_ads_extended(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                                        ad_ids=None, ad_group_ids=None, campaign_ids=None):
        ids = {}
        if ad_ids is not None:
            ids['adIdFilter'] = ad_ids
        if ad_group_ids is not None:
            ids['adGroupIdFilter'] = ad_group_ids
        if campaign_ids is not None:
            ids['campaignIdFilter'] = campaign_ids
        params = self._list_params(start_index=start_index, count=count, states=states, ids=ids)
        return await self._get_list(subject, region, profile_id, '/sd/productAds/extended', 'productAds', params)

    async def get_product_ad_extended(self, subject, region, profile_id, ad_id):
        return await self._get_one(subject, region, profile_id,
                                   '/sd/productAds/extended/' + str(_sd_int_id(ad_id)))

    def _product_ad_item(self, item):
        out = {}
        for field in ('adName', 'asin', 'sku', 'landingPageType', 'landingPageURL'):
            if field in item:
                out[field] = item[field]
        return self._typed_fields(item, out)

    async def create_product_ads(self, subject, region, profile_id, ads, before_send=None):
        items = self._bulk_items(ads, id_key=None, required={'adGroupId', 'campaignId', 'state'},
                                 allowed={'adGroupId', 'campaignId', 'state', 'adName', 'asin', 'sku',
                                          'landingPageType', 'landingPageURL'}, check=self._product_ad_item)
        data = await self._request(subject, region, profile_id, 'POST', '/sd/productAds',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'adId', items)

    async def update_product_ads(self, subject, region, profile_id, ads, before_send=None):
        items = self._bulk_items(ads, id_key='adId', required=None,
                                 allowed={'adId', 'state'}, check=self._product_ad_item)
        data = await self._request(subject, region, profile_id, 'PUT', '/sd/productAds',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'adId', items)

    async def delete_product_ad(self, subject, region, profile_id, ad_id, before_send=None):
        data = await self._request(subject, region, profile_id, 'DELETE',
                                   '/sd/productAds/' + str(_sd_int_id(ad_id)),
                                   media_type=JSON_MEDIA, before_send=before_send)
        return _object(data)

    # -- targets / negative targets -------------------------------------------------------
    def _target_list_params(self, *, start_index, count, states, target_ids, ad_group_ids, campaign_ids):
        ids = {}
        if target_ids is not None:
            ids['targetIdFilter'] = target_ids
        if ad_group_ids is not None:
            ids['adGroupIdFilter'] = ad_group_ids
        if campaign_ids is not None:
            ids['campaignIdFilter'] = campaign_ids
        return self._list_params(start_index=start_index, count=count, states=states, ids=ids)

    async def list_targets(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                           target_ids=None, ad_group_ids=None, campaign_ids=None):
        params = self._target_list_params(start_index=start_index, count=count, states=states,
                                          target_ids=target_ids, ad_group_ids=ad_group_ids,
                                          campaign_ids=campaign_ids)
        return await self._get_list(subject, region, profile_id, '/sd/targets', 'targets', params)

    async def get_target(self, subject, region, profile_id, target_id):
        return await self._get_one(subject, region, profile_id, '/sd/targets/' + str(_sd_int_id(target_id)))

    async def list_targets_extended(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                                    target_ids=None, ad_group_ids=None, campaign_ids=None):
        params = self._target_list_params(start_index=start_index, count=count, states=states,
                                          target_ids=target_ids, ad_group_ids=ad_group_ids,
                                          campaign_ids=campaign_ids)
        return await self._get_list(subject, region, profile_id, '/sd/targets/extended', 'targets', params)

    async def get_target_extended(self, subject, region, profile_id, target_id):
        return await self._get_one(subject, region, profile_id,
                                   '/sd/targets/extended/' + str(_sd_int_id(target_id)))

    def _target_item(self, item, *, negative):
        out = {}
        for field in ('expressionType', 'expression'):
            if field in item:
                out[field] = item[field]
        return self._typed_fields(item, out)

    async def create_targets(self, subject, region, profile_id, targets, before_send=None):
        items = self._bulk_items(targets, id_key=None, required={'adGroupId', 'expressionType', 'expression'},
                                 allowed={'adGroupId', 'expressionType', 'expression', 'state', 'bid'},
                                 check=lambda item: self._target_item(item, negative=False))
        data = await self._request(subject, region, profile_id, 'POST', '/sd/targets',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'targetId', items)

    async def update_targets(self, subject, region, profile_id, targets, before_send=None):
        items = self._bulk_items(targets, id_key='targetId', required=None,
                                 allowed={'targetId', 'adGroupId', 'expressionType', 'expression', 'state', 'bid'},
                                 check=lambda item: self._target_item(item, negative=False))
        data = await self._request(subject, region, profile_id, 'PUT', '/sd/targets',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'targetId', items)

    async def delete_target(self, subject, region, profile_id, target_id, before_send=None):
        data = await self._request(subject, region, profile_id, 'DELETE',
                                   '/sd/targets/' + str(_sd_int_id(target_id)),
                                   media_type=JSON_MEDIA, before_send=before_send)
        return _object(data)

    async def list_negative_targets(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                                    target_ids=None, ad_group_ids=None, campaign_ids=None):
        params = self._target_list_params(start_index=start_index, count=count, states=states,
                                          target_ids=target_ids, ad_group_ids=ad_group_ids,
                                          campaign_ids=campaign_ids)
        return await self._get_list(subject, region, profile_id, '/sd/negativeTargets', 'negativeTargets', params)

    async def get_negative_target(self, subject, region, profile_id, target_id):
        return await self._get_one(subject, region, profile_id,
                                   '/sd/negativeTargets/' + str(_sd_int_id(target_id)))

    async def list_negative_targets_extended(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                                             target_ids=None, ad_group_ids=None, campaign_ids=None):
        params = self._target_list_params(start_index=start_index, count=count, states=states,
                                          target_ids=target_ids, ad_group_ids=ad_group_ids,
                                          campaign_ids=campaign_ids)
        return await self._get_list(subject, region, profile_id, '/sd/negativeTargets/extended',
                                    'negativeTargets', params)

    async def get_negative_target_extended(self, subject, region, profile_id, target_id):
        return await self._get_one(subject, region, profile_id,
                                   '/sd/negativeTargets/extended/' + str(_sd_int_id(target_id)))

    async def create_negative_targets(self, subject, region, profile_id, targets, before_send=None):
        items = self._bulk_items(targets, id_key=None,
                                 required={'adGroupId', 'expressionType', 'expression', 'state'},
                                 allowed={'adGroupId', 'expressionType', 'expression', 'state'},
                                 check=lambda item: self._target_item(item, negative=True))
        data = await self._request(subject, region, profile_id, 'POST', '/sd/negativeTargets',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'targetId', items)

    async def update_negative_targets(self, subject, region, profile_id, targets, before_send=None):
        items = self._bulk_items(targets, id_key='targetId', required=None,
                                 allowed={'targetId', 'adGroupId', 'expressionType', 'expression', 'state'},
                                 check=lambda item: self._target_item(item, negative=True))
        data = await self._request(subject, region, profile_id, 'PUT', '/sd/negativeTargets',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'targetId', items)

    async def delete_negative_target(self, subject, region, profile_id, target_id, before_send=None):
        data = await self._request(subject, region, profile_id, 'DELETE',
                                   '/sd/negativeTargets/' + str(_sd_int_id(target_id)),
                                   media_type=JSON_MEDIA, before_send=before_send)
        return _object(data)

    # -- creatives ------------------------------------------------------------------------
    async def list_creatives(self, subject, region, profile_id, *, start_index=0, count=100,
                             ad_group_ids=None, creative_ids=None):
        ids = {}
        if ad_group_ids is not None:
            ids['adGroupIdFilter'] = ad_group_ids
        if creative_ids is not None:
            ids['creativeIdFilter'] = creative_ids
        params = self._list_params(start_index=start_index, count=count, ids=ids)
        return await self._get_list(subject, region, profile_id, '/sd/creatives', 'creatives', params)

    def _creative_item(self, item):
        out = {}
        for field in ('creativeType', 'properties', 'consentToTranslate'):
            if field in item:
                out[field] = item[field]
        return self._typed_fields(item, out)

    async def create_creatives(self, subject, region, profile_id, creatives, before_send=None):
        items = self._bulk_items(creatives, id_key=None, required={'adGroupId', 'properties'},
                                 allowed={'adGroupId', 'properties', 'creativeType', 'consentToTranslate'},
                                 check=self._creative_item)
        data = await self._request(subject, region, profile_id, 'POST', '/sd/creatives',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'creativeId', items)

    async def update_creatives(self, subject, region, profile_id, creatives, before_send=None):
        items = self._bulk_items(creatives, id_key='creativeId', required={'properties'},
                                 allowed={'creativeId', 'properties', 'creativeType'},
                                 check=self._creative_item)
        # CreativeUpdate schema requires creativeId AND properties; _bulk_items
        # enforces id presence, required here enforces properties presence.
        data = await self._request(subject, region, profile_id, 'PUT', '/sd/creatives',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'creativeId', items)

    async def preview_creative(self, subject, region, profile_id, preview):
        body = _bounded_dict(preview)
        if not {'creative', 'previewConfiguration'} <= set(body):
            raise ValueError('SD creative preview requires creative and previewConfiguration')
        data = await self._request(subject, region, profile_id, 'POST', '/sd/creatives/preview',
                                   body=body, media_type=JSON_MEDIA)
        return _object(data)

    async def list_moderation_creatives(self, subject, region, profile_id, language, *, start_index=0, count=100,
                                        ad_group_ids=None, creative_ids=None):
        ids = {}
        if ad_group_ids is not None:
            ids['adGroupIdFilter'] = ad_group_ids
        if creative_ids is not None:
            ids['creativeIdFilter'] = creative_ids
        params = self._list_params(start_index=start_index, count=count, ids=ids)
        params['language'] = _sd_str_id(language)
        return await self._get_list(subject, region, profile_id, '/sd/moderation/creatives', 'creatives', params)

    # -- brand safety -----------------------------------------------------------------------
    async def list_brand_safety_deny(self, subject, region, profile_id, *, start_index=0, count=100):
        params = self._list_params(start_index=start_index, count=count)
        return await self._get_list(subject, region, profile_id, '/sd/brandSafety/deny', 'denyList', params)

    async def create_brand_safety_deny(self, subject, region, profile_id, domains, before_send=None):
        items = [_bounded_dict(domain) for domain in _bounded_list(domains, 1, 10000)]
        data = await self._request(subject, region, profile_id, 'POST', '/sd/brandSafety/deny',
                                   body={'domains': items}, media_type=JSON_MEDIA, before_send=before_send)
        return _object(data)

    async def delete_brand_safety_deny(self, subject, region, profile_id, before_send=None):
        data = await self._request(subject, region, profile_id, 'DELETE', '/sd/brandSafety/deny',
                                   media_type=JSON_MEDIA, before_send=before_send)
        return _object(data)

    async def brand_safety_status(self, subject, region, profile_id):
        return await self._get_one(subject, region, profile_id, '/sd/brandSafety/status')

    async def brand_safety_request_status(self, subject, region, profile_id, request_id):
        return await self._get_one(subject, region, profile_id,
                                   '/sd/brandSafety/' + _sd_str_id(request_id) + '/status')

    async def brand_safety_request_results(self, subject, region, profile_id, request_id, *, start_index=0, count=100):
        params = self._list_params(start_index=start_index, count=count)
        return await self._get_list(subject, region, profile_id,
                                    '/sd/brandSafety/' + _sd_str_id(request_id) + '/results', 'results', params)

    # -- reports (status + worker-only download contract) ----------------------------------
    async def report_status(self, subject, region, profile_id, report_id):
        data = await self._request(subject, region, profile_id, 'GET', '/v2/reports/' + _sd_str_id(report_id),
                                   media_type=JSON_MEDIA)
        return _strip_urls(_object(data))

    async def report_download_contract(self, subject, region, profile_id, report_id):
        """Worker-only contract. Never expose the location in an MCP result or log.

        Pinned SD model: GET /v2/reports/{reportId}/download answers 307
        with a Location header holding an AWS S3 path that expires after 30
        seconds. The transport captures the redirect instead of following it
        (follow_redirects=False, no auth/cookies on the later worker fetch);
        if the path expires before the worker downloads, a new report request
        must be created — the contract is never refreshed or re-fetched here.
        Consumer MUST stream with the byte caps, no auth/cookies, redirects
        off, trust_env=False and a bounded timeout, and decode with bounded
        expansion (see the SP worker consumer in gateway.ads_report_rows).
        Exact allowed S3 hosts are operator configuration, never tool arguments.
        """
        data = await self._request(subject, region, profile_id, 'GET',
                                   '/v2/reports/' + _sd_str_id(report_id) + '/download',
                                   media_type=JSON_MEDIA, capture_redirect=True)
        if not isinstance(data, dict) or data.get('status_code') != 307:
            raise Rejected('invalid_sd_report_download_response')
        location = validate_sd_download_location(data.get('location'), self._sp.download_hosts)
        issued_at = datetime.now(timezone.utc)
        return SdReportDownloadContract(location=location, issued_at=issued_at,
                                        expires_at=issued_at + timedelta(seconds=30))

    # -- recommendations -----------------------------------------------------------------------
    async def targets_recommendations(self, subject, region, profile_id, request):
        body = _bounded_dict(request)
        if not {'tactic', 'products', 'typeFilter'} <= set(body):
            raise ValueError('SD targeting recommendations require tactic, products and typeFilter')
        data = await self._request(subject, region, profile_id, 'POST', '/sd/targets/recommendations',
                                   body=body, media_type=TARGET_REC_MEDIA)
        return _object(data)

    async def targets_bid_recommendations(self, subject, region, profile_id, request):
        # Versioned schemas differ across v3.1-v3.4 and the pinned policy does
        # not version-pin; media v3.4 is used and required fields are left to
        # provider validation rather than invented here.
        body = _bounded_dict(request)
        data = await self._request(subject, region, profile_id, 'POST', '/sd/targets/bid/recommendations',
                                   body=body, media_type=TARGET_BID_REC_MEDIA)
        return _object(data)

    async def campaign_budget_recommendations(self, subject, region, profile_id, campaign_ids):
        body = {'campaignIds': [str(_sd_int_id(value)) for value in _bounded_list(campaign_ids, 1, 100)]}
        data = await self._request(subject, region, profile_id, 'POST', '/sd/campaigns/budgetRecommendations',
                                   body=body, media_type=BUDGET_REC_MEDIA)
        return _object(data)

    async def creative_headline_recommendations(self, subject, region, profile_id, request):
        body = _bounded_dict(request)
        data = await self._request(subject, region, profile_id, 'POST', '/sd/recommendations/creative/headline',
                                   body=body, media_type=HEADLINE_REQ_MEDIA, accept_type=HEADLINE_RESP_MEDIA)
        return _object(data)

    # -- optimization rules ----------------------------------------------------------------------
    async def list_optimization_rules(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                                      name=None, rule_ids=None, ad_group_ids=None):
        ids = {}
        if ad_group_ids is not None:
            ids['adGroupIdFilter'] = ad_group_ids
        params = self._list_params(start_index=start_index, count=count, states=states, ids=ids, name=name)
        # optimizationRuleIdFilter values are strings, not ints.
        if rule_ids is not None:
            _bounded_list(rule_ids, 1, 100)
            params['optimizationRuleIdFilter'] = ','.join(_sd_str_id(value) for value in rule_ids)
        return await self._get_list(subject, region, profile_id, '/sd/optimizationRules', 'optimizationRules', params)

    async def get_optimization_rule(self, subject, region, profile_id, rule_id):
        return await self._get_one(subject, region, profile_id, '/sd/optimizationRules/' + _sd_str_id(rule_id))

    def _optimization_rule_item(self, item):
        out = {}
        for field in ('ruleName', 'ruleConditions'):
            if field in item:
                out[field] = item[field]
        return self._typed_fields(item, out)

    async def create_optimization_rules(self, subject, region, profile_id, rules, before_send=None):
        items = self._bulk_items(rules, id_key=None, required={'ruleConditions', 'state'},
                                 allowed={'ruleConditions', 'ruleName', 'state'},
                                 check=self._optimization_rule_item)
        data = await self._request(subject, region, profile_id, 'POST', '/sd/optimizationRules',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'ruleId', items)

    async def update_optimization_rules(self, subject, region, profile_id, rules, before_send=None):
        items = self._bulk_items(rules, id_key='ruleId', required=None,
                                 allowed={'ruleId', 'ruleConditions', 'ruleName', 'state'},
                                 check=self._optimization_rule_item)
        data = await self._request(subject, region, profile_id, 'PUT', '/sd/optimizationRules',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'ruleId', items)

    def _associated_rule_ids(self, rule_ids):
        _bounded_list(rule_ids, 1, 1)
        return {'optimizationRuleIds': [_sd_str_id(rule_ids[0])]}

    async def associate_optimization_rules(self, subject, region, profile_id, ad_group_id, rule_ids, before_send=None):
        body = self._associated_rule_ids(rule_ids)
        data = await self._request(subject, region, profile_id, 'POST',
                                   '/sd/adGroups/' + str(_sd_int_id(ad_group_id)) + '/optimizationRules',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'ruleId', [{'ruleId': body['optimizationRuleIds'][0]}])

    async def list_associated_optimization_rules(self, subject, region, profile_id, ad_group_id):
        return await self._get_one(subject, region, profile_id,
                                   '/sd/adGroups/' + str(_sd_int_id(ad_group_id)) + '/optimizationRules')

    async def disassociate_optimization_rules(self, subject, region, profile_id, ad_group_id, rule_ids, before_send=None):
        body = self._associated_rule_ids(rule_ids)
        data = await self._request(subject, region, profile_id, 'POST',
                                   '/sd/adGroups/' + str(_sd_int_id(ad_group_id)) + '/optimizationRules/disassociate',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        return self._array_outcomes(data, 'ruleId', [{'ruleId': body['optimizationRuleIds'][0]}])

    # -- forecasts ---------------------------------------------------------------------------------
    async def forecasts(self, subject, region, profile_id, request):
        body = _bounded_dict(request)
        data = await self._request(subject, region, profile_id, 'POST', '/sd/forecasts',
                                   body=body, media_type=FORECAST_MEDIA)
        return _object(data)

    # -- budget rules --------------------------------------------------------------------------------
    def _budget_rule_details(self, items, *, for_update):
        checked = []
        for item in _bounded_list(items, 1, 25):
            if not isinstance(item, dict) or not item:
                raise ValueError('SD budget rule object required')
            if for_update and 'ruleId' not in item:
                raise ValueError('SD budget rule update requires ruleId')
            out = dict(item)
            if 'ruleId' in out:
                out['ruleId'] = _sd_str_id(out['ruleId'])
            checked.append(_bounded_json(out))
        return checked

    async def create_budget_rules(self, subject, region, profile_id, rules, before_send=None):
        body = {'budgetRulesDetails': self._budget_rule_details(rules, for_update=False)}
        data = await self._request(subject, region, profile_id, 'POST', '/sd/budgetRules',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        data = _object(data)
        if not isinstance(data.get('responses'), list):
            raise UncertainWrite('invalid_sd_budget_rule_response')
        return {'responses': data['responses'], 'readback_required': True}

    async def update_budget_rules(self, subject, region, profile_id, rules, before_send=None):
        body = {'budgetRulesDetails': self._budget_rule_details(rules, for_update=True)}
        data = await self._request(subject, region, profile_id, 'PUT', '/sd/budgetRules',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        data = _object(data)
        if not isinstance(data.get('responses'), list):
            raise UncertainWrite('invalid_sd_budget_rule_response')
        return {'responses': data['responses'], 'readback_required': True}

    async def list_budget_rules(self, subject, region, profile_id, page_size, *, next_token=None):
        if type(page_size) is not int or page_size < 1:
            raise ValueError('SD budget rule pageSize is required and must be a positive integer')
        params = {'pageSize': page_size}
        if next_token is not None:
            if not isinstance(next_token, str) or not 1 <= len(next_token) <= 4096:
                raise ValueError('Bounded SD pagination token required')
            params['nextToken'] = next_token
        data = await self._request(subject, region, profile_id, 'GET', '/sd/budgetRules',
                                   media_type=JSON_MEDIA, params=params)
        return _object(data)

    async def get_budget_rule(self, subject, region, profile_id, rule_id):
        return await self._get_one(subject, region, profile_id, '/sd/budgetRules/' + _sd_str_id(rule_id))

    async def list_budget_rule_campaigns(self, subject, region, profile_id, rule_id, page_size, *, next_token=None):
        if type(page_size) is not int or page_size < 1:
            raise ValueError('SD budget rule pageSize is required and must be a positive integer')
        params = {'pageSize': page_size}
        if next_token is not None:
            if not isinstance(next_token, str) or not 1 <= len(next_token) <= 4096:
                raise ValueError('Bounded SD pagination token required')
            params['nextToken'] = next_token
        data = await self._request(subject, region, profile_id, 'GET',
                                   '/sd/budgetRules/' + _sd_str_id(rule_id) + '/campaigns',
                                   media_type=JSON_MEDIA, params=params)
        return _object(data)

    async def associate_budget_rules(self, subject, region, profile_id, campaign_id, budget_rule_ids, before_send=None):
        body = {'budgetRuleIds': [_sd_str_id(value) for value in _bounded_list(budget_rule_ids, 1, 25)]}
        data = await self._request(subject, region, profile_id, 'POST',
                                   '/sd/campaigns/' + str(_sd_int_id(campaign_id)) + '/budgetRules',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        data = _object(data)
        if not isinstance(data.get('responses'), list):
            raise UncertainWrite('invalid_sd_budget_rule_response')
        return {'responses': data['responses'], 'readback_required': True}

    async def list_campaign_budget_rules(self, subject, region, profile_id, campaign_id):
        return await self._get_one(subject, region, profile_id,
                                   '/sd/campaigns/' + str(_sd_int_id(campaign_id)) + '/budgetRules')

    async def disassociate_budget_rule(self, subject, region, profile_id, campaign_id, budget_rule_id, before_send=None):
        data = await self._request(subject, region, profile_id, 'DELETE',
                                   '/sd/campaigns/' + str(_sd_int_id(campaign_id)) + '/budgetRules/' + _sd_str_id(budget_rule_id),
                                   media_type=JSON_MEDIA, before_send=before_send)
        return _object(data)

    async def campaign_budget_usage(self, subject, region, profile_id, campaign_ids):
        body = {'campaignIds': [str(_sd_int_id(value)) for value in _bounded_list(campaign_ids, 1, 100)]}
        data = await self._request(subject, region, profile_id, 'POST', '/sd/campaigns/budget/usage',
                                   body=body, media_type=BUDGET_USAGE_MEDIA)
        return _object(data)

    # -- locations -------------------------------------------------------------------------------------
    async def list_locations(self, subject, region, profile_id, *, start_index=0, count=100, states=None,
                             ad_group_ids=None, campaign_ids=None):
        ids = {}
        if ad_group_ids is not None:
            ids['adGroupIdFilter'] = ad_group_ids
        if campaign_ids is not None:
            ids['campaignIdFilter'] = campaign_ids
        params = self._list_params(start_index=start_index, count=count, states=states, ids=ids)
        return await self._get_list(subject, region, profile_id, '/sd/locations', 'locations', params)

    def _location_item(self, item):
        if item['state'] != 'enabled':
            raise ValueError('SD location create state is enabled')
        return {'adGroupId': _sd_int_id(item['adGroupId']), 'expression': item['expression'], 'state': 'enabled'}

    async def create_locations(self, subject, region, profile_id, locations, before_send=None):
        items = self._bulk_items(locations, id_key=None, required={'adGroupId', 'expression', 'state'},
                                 allowed={'adGroupId', 'expression', 'state'},
                                 check=self._location_item)
        data = await self._request(subject, region, profile_id, 'POST', '/sd/locations',
                                   body=items, media_type=JSON_MEDIA, before_send=before_send)
        # POST /sd/locations returns the created Location objects, not codes.
        if not isinstance(data, list) or len(data) != len(items):
            raise UncertainWrite('invalid_sd_location_response')
        return {'locations': data, 'readback_required': True}

    async def delete_locations(self, subject, region, profile_id, location_ids, before_send=None):
        _bounded_list(location_ids, 1, 100)
        body = {'locationExpressionIdFilter': {'include': [_sd_int_id(value) for value in location_ids]}}
        data = await self._request(subject, region, profile_id, 'POST', '/sd/locations/delete',
                                   body=body, media_type=JSON_MEDIA, before_send=before_send)
        if not isinstance(data, list) or len(data) != len(location_ids):
            raise UncertainWrite('invalid_sd_location_delete_response')
        results = []
        for index, item in enumerate(data):
            if not isinstance(item, dict):
                raise UncertainWrite('invalid_sd_location_delete_response')
            submitted = item.get('code') == 'SUCCESS'
            results.append({'index': index, 'entity_id': item.get('locationExpressionId'),
                            'status': 'submitted' if submitted else 'rejected'})
        return {'results': results, 'readback_required': any(row['status'] != 'rejected' for row in results)}
