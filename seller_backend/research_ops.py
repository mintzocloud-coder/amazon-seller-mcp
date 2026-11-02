"""Tenant-scoped research orchestration over the existing Gateway.

Read-only. No new provider transport, persistence, or write path is introduced:
every fact comes from Gateway.seller / Gateway.ads, bounded to one company,
one region, one marketplace (and one Ads profile when Ads is requested).
Evidence is collected fresh inside each request; no caller-supplied snapshot
is accepted anywhere in this module, and no pagination token is ever followed.

Failure semantics (fail closed):
- Required evidence quota delays are retried inside the request within a per-call time budget and only budget-exhausting quota failures abort.
- Missing optional Ads authorization becomes a warning with a partial result.
- Ads throttling/transport failures stay typed retryable failures.
- Mixed currency, malformed provider data, duplicate ASINs and oversized
  provider results fail closed.
"""
import asyncio
from datetime import datetime, timezone

from .errors import Rejected, Retryable
from . import research


def _unwrap(response, code):
    """Return the provider payload, unwrapping the SP-API envelope when present.

    SellerOperations returns the raw provider JSON, so a real Catalog response
    nests its body under 'payload'. Test fixtures that already omit the envelope
    are accepted unchanged. Anything else fails closed.
    """
    if not isinstance(response, dict):
        raise Rejected(code)
    payload = response.get('payload', response)
    if not isinstance(payload, dict):
        raise Rejected(code)
    return payload


class ResearchOperations:
    """Orchestrate research evidence through the existing Gateway."""

    def __init__(self, gateway, quota_budget=90.0):
        if gateway is None:
            raise ValueError('Gateway required')
        self.gateway = gateway
        self.quota_budget = quota_budget
        self._sem = asyncio.Semaphore(4)

    # -- context and snapshot -------------------------------------------------

    @staticmethod
    def _subject(subject):
        if not isinstance(subject, str) or not subject:
            raise PermissionError('Authenticated subject required')
        return subject

    async def _snapshot(self, subject, region, marketplace_id):
        """Verify participation, then stamp a fresh internal snapshot."""
        research.validate_region(region)
        research.validate_marketplace_id(marketplace_id)
        await self.gateway.ensure_market(subject, region, marketplace_id)
        snapshot = {'marketplace_id': marketplace_id, 'region': region,
                    'collected_at': datetime.now(timezone.utc).isoformat()}
        research.validate_snapshot(snapshot, marketplace_id, region)
        return snapshot

    async def _bounded(self, make_coro, budget=None):
        """Run one evidence call, absorbing quota delays in-request.

        A Retryable is slept and retried while the cumulative wait stays
        within the given budget (default: the per-call quota budget, 90
        seconds); a delay that would exceed the remaining budget propagates
        instead, so a drained bucket never turns into an unbounded wait.
        This matters for broad keyword searches: many candidates share the
        same rate-limited buckets, so a fixed attempt count drains before
        the queue clears. Callers pass budget=0 when a failure must
        propagate immediately (optional Ads evidence).
        """
        if budget is None:
            budget = self.quota_budget
        waited = 0.0
        while True:
            try:
                async with self._sem:
                    return await make_coro()
            except Retryable as exc:
                if waited + exc.delay > budget:
                    raise
                await asyncio.sleep(exc.delay)
                waited += exc.delay

    # -- raw provider reads (single page only, never paginated) ----------------

    async def _search(self, subject, payload):
        # The snapshot proves freshness and tenancy; it is never sent to the provider.
        data = await self._bounded(lambda: self.gateway.seller.search_catalog(subject, payload))
        body = _unwrap(data, 'invalid_catalog_search_response')
        items = body.get('items', [])
        if not isinstance(items, list):
            raise Rejected('invalid_catalog_search_response')
        if len(items) > 20:
            raise Rejected('oversized_catalog_search_result')
        pagination = body.get('pagination')
        next_token = body.get('nextToken')
        if isinstance(pagination, dict):
            next_token = next_token or pagination.get('nextPageToken')
        return items, next_token

    async def _catalog_item(self, subject, snapshot, asin):
        return await self._bounded(lambda: self.gateway.seller.get_catalog_item(subject, {
            'region': snapshot['region'], 'marketplace_id': snapshot['marketplace_id'],
            'asin': asin, 'included_data': list(research.CATALOG_SECTIONS)}))

    async def _offers(self, subject, snapshot, asin):
        return await self._bounded(lambda: self.gateway.seller.get_item_offers(subject, {
            'region': snapshot['region'], 'marketplace_id': snapshot['marketplace_id'],
            'asin': asin}))

    async def _fees(self, subject, snapshot, asin, currency, price, amazon_fulfilled):
        return await self._bounded(lambda: self.gateway.seller.estimate_fees(subject, {
            'region': snapshot['region'], 'marketplace_id': snapshot['marketplace_id'],
            'asin': asin, 'currency': currency, 'price': price,
            'amazon_fulfilled': amazon_fulfilled, 'identifier': asin}))

    async def _ads_section(self, subject, region, profile_id):
        """Optional Ads evidence. Authorization problems warn; throttling propagates as a retryable failure."""
        if profile_id is None:
            return None
        try:
            data = await self._bounded(
                lambda: self.gateway.ads.list_campaigns(subject, region, profile_id, max_results=100),
                budget=0)
        except Retryable:
            raise
        except (Rejected, ValueError, PermissionError, LookupError):
            return {'status': 'unavailable', 'profile_id': profile_id,
                    'warning': 'ads_authorization_unavailable'}
        if not isinstance(data, dict) or not isinstance(data.get('campaigns'), list):
            return {'status': 'unavailable', 'profile_id': profile_id,
                    'warning': 'ads_response_invalid'}
        campaigns = []
        for row in data['campaigns']:
            if not isinstance(row, dict):
                continue
            entry = {}
            if isinstance(row.get('campaignId'), (str, int)):
                entry['campaign_id'] = str(row['campaignId'])
            if isinstance(row.get('name'), str):
                entry['name'] = row['name']
            if isinstance(row.get('state'), str):
                entry['state'] = row['state']
            if entry:
                campaigns.append(entry)
        return {'status': 'available', 'profile_id': profile_id,
                'campaign_count': len(campaigns), 'campaigns': campaigns}

    # -- shared helpers ---------------------------------------------------------

    @staticmethod
    def _price_pair(price, currency):
        if price is None and currency is None:
            return None, None
        if price is None or currency is None:
            raise ValueError('Price and currency are required together')
        return research.validate_money(price, 'price'), research.validate_currency(currency)

    @staticmethod
    def _check_offers_currency(offers, currency):
        if currency is not None and offers.get('currency') is not None and offers['currency'] != currency:
            raise ValueError('Mixed currency in provider data')

    async def _fee_amount(self, subject, snapshot, asin, currency, price, amazon_fulfilled):
        data = await self._fees(subject, snapshot, asin, currency, price, amazon_fulfilled)
        return research.normalize_fee_estimate(data, currency)['estimated_fees']

    def _factors(self, catalog, offers, price, currency, cost, fee_amount, ads_section):
        margin_pct = None
        if price is not None and cost is not None and fee_amount is not None:
            margin_pct = research.calculate_profitability(
                price, cost, 0, [], fee_amount)['margin_pct']
        ads_count = None
        if ads_section is not None and ads_section.get('status') == 'available':
            ads_count = ads_section['campaign_count']
        lowest = offers.get('lowest_price') if offers else None
        return {
            'demand': research.demand_value(catalog.get('sales_ranks') if catalog else None),
            'competition': research.competition_value(offers.get('offer_count') if offers else None),
            'price_room': research.price_room_value(price, lowest),
            'margin': research.margin_value(margin_pct),
            'listing_quality': research.listing_quality_value(
                catalog.get('image_count') if catalog else None,
                catalog.get('title') is not None if catalog else None,
                catalog.get('dimensions') is not None if catalog else None),
            'ads_breadth': research.ads_breadth_value(ads_count),
        }

    async def _candidate(self, subject, snapshot, item, price, currency, cost,
                         amazon_fulfilled, ads_section):
        """Build one opportunity candidate. Malformed catalog rows raise Rejected
        with an invalid_catalog_item* code so the caller can skip just that row."""
        catalog = research.normalize_catalog_item(item)
        asin = catalog['asin']
        offers = research.normalize_offers(await self._offers(subject, snapshot, asin), asin)
        self._check_offers_currency(offers, currency)
        fee_amount = None
        if price is not None:
            fee_amount = await self._fee_amount(subject, snapshot, asin, currency, price, amazon_fulfilled)
        factors = self._factors(catalog, offers, price, currency, cost, fee_amount, ads_section)
        score = research.score_opportunity(factors)
        best_ranks = [entry['rank'] for entry in catalog['sales_ranks']
                      if isinstance(entry.get('rank'), int)]
        candidate = {'asin': asin, 'title': catalog['title'], 'brand': catalog['brand'],
                     'image_count': catalog['image_count'],
                     'dimensions_present': catalog['dimensions'] is not None,
                     'offer_count': offers['offer_count'], 'lowest_price': offers['lowest_price'],
                     'currency': offers['currency'],
                     'best_sales_rank': min(best_ranks) if best_ranks else None,
                     'fee_estimate': fee_amount,
                     'score': score['score'], 'score_breakdown': score}
        if score['score'] is None:
            candidate['score_reason'] = score['reason']
        else:
            candidate['confidence'] = score['confidence']
        return candidate

    # -- public orchestration ---------------------------------------------------

    async def product_opportunity(self, subject, region, marketplace_id, keywords=None,
                                  seed_asins=None, price=None, currency=None, cost=None,
                                  profile_id=None, amazon_fulfilled=True):
        subject = self._subject(subject)
        if (keywords is None) == (seed_asins is None):
            raise ValueError('Exactly one of keywords or seed ASINs is required')
        words = research.validate_keywords(keywords) if keywords is not None else None
        seeds = research.validate_seed_asins(seed_asins) if seed_asins is not None else None
        price, currency = self._price_pair(price, currency)
        cost = research.validate_money(cost, 'cost') if cost is not None else None
        if not isinstance(amazon_fulfilled, bool):
            raise ValueError('amazon_fulfilled must be boolean')
        snapshot = await self._snapshot(subject, region, marketplace_id)
        payload = {'region': region, 'marketplace_id': marketplace_id,
                   'included_data': list(research.CATALOG_SECTIONS), 'page_size': 20}
        if words is not None:
            payload['keywords'] = words
        else:
            payload['identifiers'] = seeds
            payload['identifier_type'] = 'ASIN'
        items, next_token = await self._search(subject, payload)
        items = research.check_provider_rows(items, 'catalog_items', research.MAX_CANDIDATES)
        ads_section = await self._ads_section(subject, region, profile_id)
        warnings = []
        if ads_section is not None and ads_section.get('status') != 'available':
            warnings.append(ads_section['warning'])
        if next_token is not None:
            warnings.append('single_page_only')
        tasks = [self._candidate(subject, snapshot, item, price, currency, cost,
                                 amazon_fulfilled, ads_section) for item in items]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        candidates = []
        for result in results:
            if isinstance(result, Rejected) and str(result).startswith('invalid_catalog_item'):
                warnings.append('skipped_malformed_catalog_item')
                continue
            if isinstance(result, Exception):
                raise result
            candidates.append(result)
        ranked = research.rank_candidates(candidates)
        return research.serialize({
            'marketplace_id': marketplace_id, 'region': region,
            'query': {'keywords': words} if words is not None else {'seed_asins': seeds},
            'candidates': ranked, 'candidate_count': len(ranked),
            'pagination': 'single_page_only', 'ads': ads_section,
            'warnings': warnings, 'snapshot_collected_at': snapshot['collected_at']})

    async def analyze_competitor(self, subject, region, marketplace_id, asin,
                                 price=None, currency=None, profile_id=None,
                                 amazon_fulfilled=True):
        subject = self._subject(subject)
        asin = research.validate_asin(asin)
        price, currency = self._price_pair(price, currency)
        if not isinstance(amazon_fulfilled, bool):
            raise ValueError('amazon_fulfilled must be boolean')
        snapshot = await self._snapshot(subject, region, marketplace_id)
        catalog = research.normalize_catalog_item(
            await self._catalog_item(subject, snapshot, asin))
        offers = research.normalize_offers(await self._offers(subject, snapshot, asin), asin)
        self._check_offers_currency(offers, currency)
        fee_amount = None
        if price is not None:
            fee_amount = await self._fee_amount(subject, snapshot, asin, currency, price, amazon_fulfilled)
        ads_section = await self._ads_section(subject, region, profile_id)
        warnings = []
        if ads_section is not None and ads_section.get('status') != 'available':
            warnings.append(ads_section['warning'])
        # No sales estimate is ever produced: sales volume cannot be inferred from rank.
        return research.serialize({
            'asin': asin, 'marketplace_id': marketplace_id, 'region': region,
            'catalog': {'title': catalog['title'], 'brand': catalog['brand'],
                        'image_count': catalog['image_count'],
                        'dimensions': catalog['dimensions'],
                        'relationship_count': catalog['relationship_count'],
                        'classification_ids': catalog['classification_ids'],
                        'sales_ranks': catalog['sales_ranks'],
                        'present_sections': catalog['present_sections']},
            'offers': {'offer_count': offers['offer_count'], 'lowest_price': offers['lowest_price'],
                       'currency': offers['currency']},
            'fee_estimate': fee_amount,
            'evidence_completeness': {
                'catalog_sections_present': catalog['present_sections'],
                'catalog_sections_count': len(catalog['present_sections']),
                'catalog_sections_total': len(research.CATALOG_SECTIONS),
                'offers_present': offers['offer_count'] is not None,
                'fee_estimate_present': fee_amount is not None},
            'ads': ads_section, 'warnings': warnings,
            'snapshot_collected_at': snapshot['collected_at']})

    async def compare_competitor_asins(self, subject, region, marketplace_id, asins,
                                       profile_id=None):
        subject = self._subject(subject)
        asins = research.validate_compare_asins(asins)
        snapshot = await self._snapshot(subject, region, marketplace_id)
        ads_section = await self._ads_section(subject, region, profile_id)
        warnings = []
        if ads_section is not None and ads_section.get('status') != 'available':
            warnings.append(ads_section['warning'])

        async def collect(asin):
            catalog = research.normalize_catalog_item(
                await self._catalog_item(subject, snapshot, asin))
            offers = research.normalize_offers(await self._offers(subject, snapshot, asin), asin)
            return catalog, offers

        collected = await asyncio.gather(*[collect(asin) for asin in asins])
        rows = []
        scores = {}
        for asin, (catalog, offers) in zip(asins, collected):
            row = research.comparison_row(asin, catalog, offers)
            factors = {
                'demand': research.demand_value(catalog['sales_ranks']),
                'competition': research.competition_value(offers['offer_count']),
                'price_room': None, 'margin': None,
                'listing_quality': research.listing_quality_value(
                    catalog['image_count'], catalog['title'] is not None,
                    catalog['dimensions'] is not None),
                'ads_breadth': research.ads_breadth_value(
                    ads_section['campaign_count']
                    if ads_section is not None and ads_section.get('status') == 'available' else None),
            }
            score = research.score_opportunity(factors)
            row['score'] = score['score']
            row['score_breakdown'] = score
            rows.append(row)
            scores[asin] = score
        ranked = research.rank_candidates(rows)
        fields = ('title', 'brand', 'image_count', 'offer_count', 'lowest_price', 'best_sales_rank')
        return research.serialize({
            'marketplace_id': marketplace_id, 'region': region,
            'rows': rows, 'ranked_asins': [row['asin'] for row in ranked],
            'factor_scores': scores,
            'missing_data_matrix': research.missing_data_matrix(rows, fields),
            'ads': ads_section, 'warnings': warnings,
            'snapshot_collected_at': snapshot['collected_at']})

    async def calculate_profitability(self, subject, region, marketplace_id, asin, currency,
                                      price, landed_cost, inbound_cost, other_costs=None,
                                      amazon_fulfilled=True):
        subject = self._subject(subject)
        asin = research.validate_asin(asin)
        currency = research.validate_currency(currency)
        price = research.validate_money(price, 'price')
        landed = research.validate_money(landed_cost, 'landed_cost')
        inbound = research.validate_money(inbound_cost, 'inbound_cost')
        others = [research.validate_money(cost, 'other_cost') for cost in (other_costs or [])]
        if not isinstance(amazon_fulfilled, bool):
            raise ValueError('amazon_fulfilled must be boolean')
        snapshot = await self._snapshot(subject, region, marketplace_id)
        fee_amount = await self._fee_amount(subject, snapshot, asin, currency, price, amazon_fulfilled)
        result = research.calculate_profitability(price, landed, inbound, others, fee_amount)
        result.update({'asin': asin, 'marketplace_id': marketplace_id, 'region': region,
                       'currency': currency, 'amazon_fulfilled': amazon_fulfilled})
        return research.serialize(result)

    async def score_launch_opportunity(self, subject, region, marketplace_id, asin,
                                       price=None, currency=None, cost=None,
                                       profile_id=None, amazon_fulfilled=True):
        subject = self._subject(subject)
        asin = research.validate_asin(asin)
        price, currency = self._price_pair(price, currency)
        cost = research.validate_money(cost, 'cost') if cost is not None else None
        if not isinstance(amazon_fulfilled, bool):
            raise ValueError('amazon_fulfilled must be boolean')
        snapshot = await self._snapshot(subject, region, marketplace_id)
        catalog = research.normalize_catalog_item(
            await self._catalog_item(subject, snapshot, asin))
        offers = research.normalize_offers(await self._offers(subject, snapshot, asin), asin)
        self._check_offers_currency(offers, currency)
        fee_amount = None
        if price is not None:
            fee_amount = await self._fee_amount(subject, snapshot, asin, currency, price, amazon_fulfilled)
        ads_section = await self._ads_section(subject, region, profile_id)
        warnings = []
        if ads_section is not None and ads_section.get('status') != 'available':
            warnings.append(ads_section['warning'])
        factors = self._factors(catalog, offers, price, currency, cost, fee_amount, ads_section)
        score = research.score_opportunity(factors)
        return research.serialize({
            'asin': asin, 'marketplace_id': marketplace_id, 'region': region,
            'score': score['score'],
            'reason': None if score['score'] is not None else score['reason'],
            'confidence': score.get('confidence'),
            'coverage': score['coverage'],
            'present_factors': score['present_factors'],
            'missing_factors': score['missing_factors'],
            'weights_used': score.get('weights_used'),
            'calculation': score.get('calculation'),
            'factor_values': factors,
            'evidence': {'title_present': catalog['title'] is not None,
                         'offer_count': offers['offer_count'],
                         'fee_estimate_present': fee_amount is not None},
            'ads': ads_section, 'warnings': warnings,
            'snapshot_collected_at': snapshot['collected_at']})
