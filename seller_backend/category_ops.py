"""Tenant-scoped category research over the existing Gateway.

Read-only, mirroring ResearchOperations: every fact comes from
Gateway.seller, bounded to one company, one region, one marketplace.
One search page only; no pagination token is ever followed; no
caller-supplied snapshot is accepted.

Failure semantics (fail closed, same as the research layer):
- Required evidence quota delays are retried inside the request within
  a per-call time budget; budget-exhausting quota failures abort.
- Customer Feedback evidence is OPTIONAL: authorization problems become
  a warning with a partial result, throttling propagates as Retryable.
- Malformed provider data, mixed currencies and duplicate ASINs fail
  closed; a malformed sample row is skipped with a warning, never
  silently repaired, and a sample that ends up empty fails closed.
- Nothing here is a category census: every aggregate is labelled with
  its sample size, and metrics without an official API surface are
  returned as explicit UNAVAILABLE entries, never estimated.
"""

import asyncio
from datetime import datetime, timezone

from .errors import Rejected, Retryable
from . import category as cat
from . import research


def _unwrap(response, code):
    if not isinstance(response, dict):
        raise Rejected(code)
    payload = response.get('payload', response)
    if not isinstance(payload, dict):
        raise Rejected(code)
    return payload


class CategoryOperations:
    """Orchestrate category evidence through the existing Gateway."""

    def __init__(self, gateway, quota_budget=90.0):
        if gateway is None:
            raise ValueError('Gateway required')
        self.gateway = gateway
        self.quota_budget = quota_budget
        self._sem = asyncio.Semaphore(4)

    @staticmethod
    def _subject(subject):
        if not isinstance(subject, str) or not subject:
            raise PermissionError('Authenticated subject required')
        return subject

    async def _snapshot(self, subject, region, marketplace_id):
        research.validate_region(region)
        research.validate_marketplace_id(marketplace_id)
        await self.gateway.ensure_market(subject, region, marketplace_id)
        snapshot = {'marketplace_id': marketplace_id, 'region': region,
                    'collected_at': datetime.now(timezone.utc).isoformat()}
        research.validate_snapshot(snapshot, marketplace_id, region)
        return snapshot

    async def _bounded(self, make_coro, budget=None):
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

    async def _search(self, subject, snapshot, keywords, page_size):
        data = await self._bounded(lambda: self.gateway.seller.search_catalog(subject, {
            'region': snapshot['region'], 'marketplace_id': snapshot['marketplace_id'],
            'keywords': keywords, 'page_size': page_size,
            'included_data': list(research.CATALOG_SECTIONS)}))
        body = _unwrap(data, 'invalid_catalog_search_response')
        items = body.get('items', [])
        if not isinstance(items, list):
            raise Rejected('invalid_catalog_search_response')
        pagination = body.get('pagination')
        if isinstance(pagination, dict) and pagination.get('nextPageToken'):
            raise Rejected('paginated_category_search_result')
        if body.get('nextToken'):
            raise Rejected('paginated_category_search_result')
        if len(items) > page_size:
            raise Rejected('oversized_catalog_search_result')
        research.check_provider_rows(items, 'catalog_items')
        return items

    async def _offers(self, subject, snapshot, asin):
        return await self._bounded(lambda: self.gateway.seller.get_item_offers(subject, {
            'region': snapshot['region'], 'marketplace_id': snapshot['marketplace_id'],
            'asin': asin}))

    async def _feedback(self, subject, snapshot, method, **kwargs):
        """Optional feedback evidence: auth problems warn, throttling raises."""
        try:
            call = getattr(self.gateway.seller, method)
            return await self._bounded(lambda: call(subject, {
                'region': snapshot['region'], 'marketplace_id': snapshot['marketplace_id'],
                **kwargs}), budget=0)
        except Retryable:
            raise
        except (Rejected, ValueError, PermissionError, LookupError):
            return None

    async def _sample_rows(self, subject, snapshot, items):
        """Build per-ASIN rows from search items plus one offers call each.

        Mirrors the research layer: catalog facts come from the search item
        itself (full included_data), not a second catalog fetch. Malformed
        rows warn and skip; an empty sample fails closed.
        """
        asins = []
        for item in items:
            if not isinstance(item, dict):
                continue
            asin = item.get('asin')
            if isinstance(asin, str) and asin not in asins:
                asins.append(asin)
        by_asin = {}
        for item in items:
            if isinstance(item, dict) and isinstance(item.get('asin'), str):
                by_asin.setdefault(item['asin'], item)
        rows = []
        warnings = []

        async def one(asin):
            try:
                catalog = research.normalize_catalog_item(by_asin[asin])
                offers = cat.normalize_category_offers(await self._offers(subject, snapshot, asin), asin)
            except (Rejected, ValueError) as exc:
                return None, 'skipped_asin_' + asin + ':' + type(exc).__name__
            best = [entry['rank'] for entry in catalog['sales_ranks']
                    if isinstance(entry.get('rank'), int)]
            return {'asin': asin, 'title': catalog['title'], 'brand': catalog['brand'],
                    'best_sales_rank': min(best) if best else None,
                    'offer_count': offers['offer_count'], 'seller_count': offers['seller_count'],
                    'seller_ids': offers['seller_ids'],
                    'lowest_price': offers['lowest_price'], 'currency': offers['currency']}, None

        results = await asyncio.gather(*[one(asin) for asin in asins])
        for row, warning in results:
            if warning is not None:
                warnings.append(warning)
            elif row is not None:
                rows.append(row)
        if not rows:
            raise Rejected('empty_category_sample')
        return rows, warnings

    async def _browse_node(self, subject, snapshot, asins):
        """Most frequent browse node across up to 3 seed ASINs, else None."""
        counts = {}
        order = []
        for asin in asins[:3]:
            data = await self._feedback(subject, snapshot, 'get_item_browse_node', asin=asin)
            if data is None:
                continue
            try:
                node = cat.normalize_browse_node(data)
            except (Rejected, ValueError):
                continue
            node_id = node['browse_node_id']
            counts[node_id] = counts.get(node_id, 0) + 1
            if node_id not in order:
                order.append(node_id)
        if not counts:
            return None
        return max(order, key=lambda node_id: counts[node_id])

    async def _feedback_sections(self, subject, snapshot, node_id):
        """Browse-node feedback sections; each unavailable section warns."""
        sections = {}
        warnings = []
        calls = (('return_topics', 'get_browse_node_return_topics', 'returns'),
                 ('return_trends', 'get_browse_node_return_trends', None),
                 ('review_topics', 'get_browse_node_review_topics', 'reviews'))
        for label, method, kind in calls:
            data = await self._feedback(subject, snapshot, method, browse_node_id=node_id)
            if data is None:
                sections[label] = {'status': 'UNAVAILABLE',
                                   'reason': 'customer_feedback_unavailable_for_this_account'}
                warnings.append('feedback_' + label + '_unavailable')
                continue
            try:
                if kind is None:
                    sections[label] = {'status': 'available',
                                       'trends': cat.normalize_feedback_trends(data)}
                else:
                    sections[label] = {'status': 'available',
                                       'data': cat.normalize_feedback_topics(data, kind)}
            except (Rejected, ValueError):
                sections[label] = {'status': 'UNAVAILABLE', 'reason': 'invalid_feedback_response'}
                warnings.append('feedback_' + label + '_invalid')
        return sections, warnings

    def _context(self, category=None, product_type=None, item_type_keyword=None,
                 date_range=None, fulfillment_model=None):
        context = {}
        if category is not None:
            context['category'] = category
        if product_type is not None:
            context['product_type'] = product_type
        if item_type_keyword is not None:
            context['item_type_keyword'] = item_type_keyword
        if date_range is not None:
            context['date_range'] = date_range
        if fulfillment_model is not None:
            context['fulfillment_model'] = fulfillment_model
        return context

    async def research_category(self, subject, region, marketplace_id, category,
                                product_type=None, item_type_keyword=None, date_range=None,
                                fulfillment_model=None, sample_size=None):
        subject = self._subject(subject)
        category = cat.validate_category_text(category)
        product_type = cat.validate_category_text(product_type, 'product_type') if product_type is not None else None
        item_type_keyword = cat.validate_category_text(item_type_keyword, 'item_type_keyword') if item_type_keyword is not None else None
        date_range = cat.validate_date_range(date_range)
        fulfillment_model = cat.validate_fulfillment_model(fulfillment_model)
        size = cat.validate_sample_size(sample_size)
        snapshot = await self._snapshot(subject, region, marketplace_id)
        envelope = cat.base_envelope(snapshot, self._context(
            category, product_type, item_type_keyword, date_range, fulfillment_model))
        envelope['warnings'].append(
            'product_type is recorded as context only: the Catalog search API does not '
            'filter by product type, so this sample is keyword-defined, not product-type-defined')
        keywords = [item_type_keyword] if item_type_keyword else [category]
        items = await self._search(subject, snapshot, keywords, size)
        if not items:
            raise Rejected('empty_category_sample')
        rows, row_warnings = await self._sample_rows(subject, snapshot, items)
        envelope['warnings'].extend(row_warnings)
        envelope['sample'] = {'search_keywords': keywords, 'rows': rows}
        envelope['summary'] = cat.summarize_sample_rows(rows)
        envelope['trend_data'] = {'status': 'UNAVAILABLE',
                                  'reason': cat.UNAVAILABLE_CATEGORY_METRICS['units_sold_trend'],
                                  'note': 'Category trend series require user-provided Seller Central exports (Phase 3 import).'}
        envelope['unavailable'] = cat.unavailable_entries(
            'units_sold_trend', 'net_sales_trend', 'glance_views_trend',
            'search_to_purchase_ratio', 'conversion_rate_by_price_range',
            'return_ratio', 'seller_count', 'brand_count', 'asin_count',
            'advertisement_spend')
        return envelope

    async def analyze_demand(self, subject, region, marketplace_id, category,
                             item_type_keyword=None, date_range=None, sample_size=None):
        subject = self._subject(subject)
        category = cat.validate_category_text(category)
        item_type_keyword = cat.validate_category_text(item_type_keyword, 'item_type_keyword') if item_type_keyword is not None else None
        date_range = cat.validate_date_range(date_range)
        size = cat.validate_sample_size(sample_size)
        snapshot = await self._snapshot(subject, region, marketplace_id)
        envelope = cat.base_envelope(snapshot, self._context(
            category, None, item_type_keyword, date_range, None))
        keywords = [item_type_keyword] if item_type_keyword else [category]
        items = await self._search(subject, snapshot, keywords, size)
        if not items:
            raise Rejected('empty_category_sample')
        rows, row_warnings = await self._sample_rows(subject, snapshot, items)
        envelope['warnings'].extend(row_warnings)
        envelope['demand_proxy'] = {
            'basis': 'sales-rank distribution across the sample; a rank is NOT units sold',
            'distribution': cat.summarize_sample_rows(rows)['sales_rank'],
            'sample_size': len(rows)}
        node_id = await self._browse_node(subject, snapshot, [row['asin'] for row in rows])
        if node_id is not None:
            sections, feedback_warnings = await self._feedback_sections(subject, snapshot, node_id)
            envelope['warnings'].extend(feedback_warnings)
            envelope['buyer_preferences'] = sections.get('review_topics', {'status': 'UNAVAILABLE'})
        else:
            envelope['buyer_preferences'] = {'status': 'UNAVAILABLE',
                                             'reason': 'browse_node_unresolved'}
            envelope['warnings'].append('browse_node_unresolved_buyer_preferences_unavailable')
        envelope['unavailable'] = cat.unavailable_entries(
            'units_sold_trend', 'net_sales_trend', 'glance_views_trend',
            'search_volume', 'popular_keywords', 'search_to_purchase_ratio',
            'conversion_rate_by_price_range', 'seasonal_pattern', 'category_growth')
        envelope['note'] = ('Search volume and popular keywords require Brand Analytics '
                            'reports, which require Brand Registry enrollment; without a '
                            'verified enrollment they are UNAVAILABLE, not estimated. '
                            'Own-catalog sales/traffic are available through the Reports '
                            'API flow and belong to the Phase 5 workflow, not this sync tool.')
        return envelope

    async def analyze_competition(self, subject, region, marketplace_id, category,
                                  item_type_keyword=None, sample_size=None):
        subject = self._subject(subject)
        category = cat.validate_category_text(category)
        item_type_keyword = cat.validate_category_text(item_type_keyword, 'item_type_keyword') if item_type_keyword is not None else None
        size = cat.validate_sample_size(sample_size)
        snapshot = await self._snapshot(subject, region, marketplace_id)
        envelope = cat.base_envelope(snapshot, self._context(
            category, None, item_type_keyword, None, None))
        keywords = [item_type_keyword] if item_type_keyword else [category]
        items = await self._search(subject, snapshot, keywords, size)
        if not items:
            raise Rejected('empty_category_sample')
        rows, row_warnings = await self._sample_rows(subject, snapshot, items)
        envelope['warnings'].extend(row_warnings)
        envelope['competitors'] = rows
        envelope['summary'] = cat.summarize_sample_rows(rows)
        node_id = await self._browse_node(subject, snapshot, [row['asin'] for row in rows])
        if node_id is not None:
            sections, feedback_warnings = await self._feedback_sections(subject, snapshot, node_id)
            envelope['warnings'].extend(feedback_warnings)
            envelope['review_signals'] = sections.get('review_topics', {'status': 'UNAVAILABLE'})
        else:
            envelope['review_signals'] = {'status': 'UNAVAILABLE', 'reason': 'browse_node_unresolved'}
            envelope['warnings'].append('browse_node_unresolved_review_signals_unavailable')
        envelope['unavailable'] = cat.unavailable_entries('seller_count', 'brand_count', 'asin_count')
        return envelope

    async def analyze_returns(self, subject, region, marketplace_id, category,
                              item_type_keyword=None, sample_size=None):
        subject = self._subject(subject)
        category = cat.validate_category_text(category)
        item_type_keyword = cat.validate_category_text(item_type_keyword, 'item_type_keyword') if item_type_keyword is not None else None
        size = cat.validate_sample_size(sample_size)
        snapshot = await self._snapshot(subject, region, marketplace_id)
        envelope = cat.base_envelope(snapshot, self._context(
            category, None, item_type_keyword, None, None))
        keywords = [item_type_keyword] if item_type_keyword else [category]
        items = await self._search(subject, snapshot, keywords, size)
        if not items:
            raise Rejected('empty_category_sample')
        rows, row_warnings = await self._sample_rows(subject, snapshot, items)
        envelope['warnings'].extend(row_warnings)
        node_id = await self._browse_node(subject, snapshot, [row['asin'] for row in rows])
        if node_id is not None:
            envelope['browse_node_id'] = node_id
            sections, feedback_warnings = await self._feedback_sections(subject, snapshot, node_id)
            envelope['warnings'].extend(feedback_warnings)
            envelope['category_wide'] = {'return_topics': sections['return_topics'],
                                         'return_trends': sections['return_trends']}
        else:
            envelope['category_wide'] = {'return_topics': {'status': 'UNAVAILABLE',
                                                           'reason': 'browse_node_unresolved'},
                                         'return_trends': {'status': 'UNAVAILABLE',
                                                           'reason': 'browse_node_unresolved'}}
            envelope['warnings'].append('browse_node_unresolved_return_signals_unavailable')
        # Product-specific return observations are intentionally empty in
        # Phase 2: no official API returns per-ASIN return rates, and
        # browse-node topics must never be presented as per-ASIN facts.
        envelope['product_specific'] = {
            'status': 'UNAVAILABLE',
            'reason': 'no_official_api_per_asin_return_rate',
            'note': 'Per-ASIN return facts require the seller\'s own returns reports (Phase 5 workflow).'}
        envelope['unavailable'] = cat.unavailable_entries('return_ratio')
        envelope['note'] = ('Return topics are reasons customers mention, not a return '
                            'ratio: no marketplace-wide denominator exists in any official '
                            'API, so no ratio is computed. Imported Seller Central return '
                            'percentages arrive with Phase 3 import, labelled as imports.')
        return envelope

    async def research_keywords(self, subject, region, marketplace_id, keywords):
        subject = self._subject(subject)
        words = cat.validate_category_keywords(keywords)
        snapshot = await self._snapshot(subject, region, marketplace_id)
        envelope = cat.base_envelope(snapshot, {'keywords': words})
        results = []
        for word in words:
            items = await self._search(subject, snapshot, [word], 10)
            top = []
            for item in items[:3]:
                if isinstance(item, dict) and isinstance(item.get('asin'), str):
                    top.append(item['asin'])
            competition = []
            for asin in top:
                try:
                    offers = cat.normalize_category_offers(await self._offers(subject, snapshot, asin), asin)
                    competition.append({'asin': asin, 'offer_count': offers['offer_count'],
                                        'seller_count': offers['seller_count']})
                except (Rejected, ValueError):
                    competition.append({'asin': asin, 'status': 'UNAVAILABLE',
                                        'reason': 'offer_lookup_failed'})
            results.append({'keyword': word,
                            'catalog_match_count_first_page': len(items),
                            'catalog_match_note': 'first-page catalog matches only; this is NOT search volume',
                            'top_matched_asins': top,
                            'competition_proxy': competition,
                            'search_volume': {'status': 'UNAVAILABLE',
                                              'reason': cat.UNAVAILABLE_CATEGORY_METRICS['search_volume']}})
        envelope['keywords'] = results
        envelope['unavailable'] = cat.unavailable_entries('search_volume', 'popular_keywords')
        return envelope
