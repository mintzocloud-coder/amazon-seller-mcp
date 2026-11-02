import asyncio
import inspect
import json
import unittest

from seller_backend.errors import Rejected, Retryable
from seller_backend.research_ops import ResearchOperations

MARKET = 'ATVPDKIKX0DER'


def catalog_item(asin, rank=42, images=3, title='Test Widget'):
    item = {'asin': asin}
    if title is not None:
        item['summaries'] = [{'marketplaceId': MARKET, 'itemName': title}]
    if images is not None:
        item['images'] = [{'marketplaceId': MARKET,
                           'images': [{'variant': 'MAIN'}] * images}]
    if rank is not None:
        item['salesRanks'] = [{'marketplaceId': MARKET,
                               'classificationRanks': [{'classificationId': '1', 'rank': rank}]}]
    return item


def offers_response(prices, currency='USD'):
    return {'payload': {'Offers': [
        {'ListingPrice': {'Money': {'CurrencyCode': currency, 'Amount': p}}} for p in prices],
        'Summary': {'TotalOfferCount': len(prices)}}}


def fee_response(amount, currency='USD'):
    money = {'CurrencyCode': currency, 'Amount': amount}
    total = {'Money': money}
    estimate = {'TotalFeesEstimate': total}
    result = {'FeesEstimate': estimate}
    return {'payload': {'FeesEstimateResult': result}}


class FakeSeller:
    def __init__(self, items, offers, fees, fail=None, paginate=False, envelope=False):
        self.items = items
        self.offers = offers
        self.fees = fees
        self.fail = fail or {}
        self.paginate = paginate
        self.envelope = envelope
        self.calls = []
        self.in_flight = 0
        self.max_in_flight = 0

    async def _track(self, name):
        self.calls.append(name)
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        await asyncio.sleep(0.01)
        self.in_flight -= 1

    def _maybe_fail(self, name):
        if name in self.fail:
            raise self.fail[name]

    async def search_catalog(self, subject, payload):
        self._maybe_fail('search_catalog')
        await self._track('search_catalog')
        if 'identifiers' in payload:
            found = [self.items[a] for a in payload['identifiers'] if a in self.items]
        else:
            found = list(self.items.values())[:payload.get('page_size', 20)]
        out = {'items': found}
        if self.paginate:
            if self.envelope:
                out = {'payload': {'items': found, 'pagination': {'nextPageToken': 'tok'}}}
            else:
                out['nextToken'] = 'tok'
        elif self.envelope:
            out = {'payload': {'items': found}}
        return out

    async def get_catalog_item(self, subject, payload):
        self._maybe_fail('get_catalog_item')
        await self._track('get_catalog_item')
        item = self.items.get(payload['asin'])
        if item is None:
            raise Rejected('catalog_item_missing')
        if self.envelope:
            return {'payload': item}
        return item

    async def get_item_offers(self, subject, payload):
        self._maybe_fail('get_item_offers')
        await self._track('get_item_offers')
        return self.offers[payload['asin']]

    async def estimate_fees(self, subject, payload):
        self._maybe_fail('estimate_fees')
        await self._track('estimate_fees')
        return self.fees[payload['asin']]


class FakeAds:
    def __init__(self, campaigns=None, fail=None):
        self.campaigns = campaigns if campaigns is not None else []
        self.fail = fail
        self.calls = []

    async def list_campaigns(self, subject, region, profile_id, max_results=100):
        self.calls.append('list_campaigns')
        if self.fail is not None:
            raise self.fail
        return {'campaigns': self.campaigns}


class FakeGateway:
    def __init__(self, seller, ads, allowed={(('NA', MARKET))}):
        self.seller = seller
        self.ads = ads
        self.allowed = allowed
        self.calls = []

    async def ensure_market(self, subject, region, market):
        self.calls.append('ensure_market')
        if (region, market) not in self.allowed:
            raise Rejected('marketplace_not_participating')


def make_ops(items, offers, fees, ads=None, fail=None, paginate=False, allowed={(('NA', MARKET))},
             envelope=False):
    seller = FakeSeller(items, offers, fees, fail=fail, paginate=paginate, envelope=envelope)
    gateway = FakeGateway(seller, ads or FakeAds(), allowed=allowed)
    return ResearchOperations(gateway), gateway


class OpportunityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        items = {'B0AAAAAAAA': catalog_item('B0AAAAAAAA', rank=42),
                 'B0BBBBBBBB': catalog_item('B0BBBBBBBB', rank=5000, images=1)}
        offers = {'B0AAAAAAAA': offers_response(['19.99', '24.50']),
                  'B0BBBBBBBB': offers_response(['29.99'])}
        fees = {'B0AAAAAAAA': fee_response('5.50'), 'B0BBBBBBBB': fee_response('6.00')}
        self.ops, self.gateway = make_ops(items, offers, fees)

    async def test_opportunity_from_keywords(self):
        result = await self.ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'])
        self.assertEqual(result['candidate_count'], 2)
        self.assertEqual(result['pagination'], 'single_page_only')
        self.assertIsNotNone(result['candidates'][0]['score'])
        json.dumps(result)  # JSON-safe (no Decimal leakage)

    async def test_opportunity_from_seeds_and_input_rules(self):
        result = await self.ops.product_opportunity('alice', 'NA', MARKET,
                                                    seed_asins=['B0AAAAAAAA'])
        self.assertEqual(result['candidate_count'], 1)
        with self.assertRaises(ValueError):
            await self.ops.product_opportunity('alice', 'NA', MARKET,
                                               keywords=['x'], seed_asins=['B0AAAAAAAA'])
        with self.assertRaises(ValueError):
            await self.ops.product_opportunity('alice', 'NA', MARKET)
        with self.assertRaises(ValueError):
            await self.ops.product_opportunity('alice', 'NA', MARKET,
                                               keywords=['x'], price='10.00')

    async def test_malformed_item_skipped_with_warning(self):
        items = {'B0AAAAAAAA': catalog_item('B0AAAAAAAA'), 'BAD': {'nope': True}}
        offers = {'B0AAAAAAAA': offers_response(['19.99'])}
        ops, _ = make_ops(items, offers, {'B0AAAAAAAA': fee_response('5.00')})
        result = await ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'])
        self.assertEqual(result['candidate_count'], 1)
        self.assertIn('skipped_malformed_catalog_item', result['warnings'])

    async def test_required_catalog_failure_aborts(self):
        ops, _ = make_ops({}, {}, {}, fail={'search_catalog': Rejected('catalog_unauthorized')})
        with self.assertRaises(Rejected):
            await ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'])

    async def test_no_auto_pagination(self):
        ops, gateway = make_ops({'B0AAAAAAAA': catalog_item('B0AAAAAAAA')},
                                {'B0AAAAAAAA': offers_response(['19.99'])},
                                {'B0AAAAAAAA': fee_response('5.00')}, paginate=True)
        result = await ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'])
        self.assertEqual(gateway.seller.calls.count('search_catalog'), 1)
        self.assertIn('single_page_only', result['warnings'])

    async def test_spapi_payload_envelope_unwrapped(self):
        # Real SP-API responses nest the body under 'payload'; the layer must
        # read through the envelope for both search results and single items.
        ops, _ = make_ops({'B0AAAAAAAA': catalog_item('B0AAAAAAAA')},
                          {'B0AAAAAAAA': offers_response(['19.99'])},
                          {'B0AAAAAAAA': fee_response('5.00')}, envelope=True)
        result = await ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'])
        self.assertEqual(result['candidate_count'], 1)
        item = await ops.analyze_competitor('alice', 'NA', MARKET, 'B0AAAAAAAA')
        self.assertEqual(item['asin'], 'B0AAAAAAAA')

    async def test_real_pagination_token_warns(self):
        ops, _ = make_ops({'B0AAAAAAAA': catalog_item('B0AAAAAAAA')},
                          {'B0AAAAAAAA': offers_response(['19.99'])},
                          {'B0AAAAAAAA': fee_response('5.00')},
                          paginate=True, envelope=True)
        result = await ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'])
        self.assertIn('single_page_only', result['warnings'])

    async def test_oversized_search_fails_closed(self):
        class OversizedSeller(FakeSeller):
            async def search_catalog(self, subject, payload):
                return {'items': [catalog_item('B0AAAAAAAA')] * 21}
        gateway = FakeGateway(OversizedSeller({}, {}, {}), FakeAds())
        ops = ResearchOperations(gateway)
        with self.assertRaises(Rejected):
            await ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'])

    async def test_tenant_scoping(self):
        with self.assertRaises(Rejected):
            await self.ops.product_opportunity('alice', 'NA', 'OTHER', keywords=['widget'])
        with self.assertRaises(PermissionError):
            await self.ops.product_opportunity('', 'NA', MARKET, keywords=['widget'])

    async def test_ads_auth_failure_warns_not_aborts(self):
        ops, _ = make_ops({'B0AAAAAAAA': catalog_item('B0AAAAAAAA')},
                          {'B0AAAAAAAA': offers_response(['19.99'])},
                          {'B0AAAAAAAA': fee_response('5.00')},
                          ads=FakeAds(fail=Rejected('ads_connection_required')))
        result = await ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'],
                                               profile_id='123')
        self.assertEqual(result['candidate_count'], 1)
        self.assertEqual(result['ads']['status'], 'unavailable')
        self.assertIn('ads_authorization_unavailable', result['warnings'])

    async def test_ads_retryable_propagates(self):
        ops, _ = make_ops({'B0AAAAAAAA': catalog_item('B0AAAAAAAA')},
                          {'B0AAAAAAAA': offers_response(['19.99'])},
                          {'B0AAAAAAAA': fee_response('5.00')},
                          ads=FakeAds(fail=Retryable('ads_throttled')))
        with self.assertRaises(Retryable):
            await ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'],
                                          profile_id='123')

    async def test_small_quota_delay_retried_in_request(self):
        class FlakySeller(FakeSeller):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.failures = 0

            async def search_catalog(self, subject, payload):
                if self.failures < 2:
                    self.failures += 1
                    raise Retryable('local_quota', delay=1)
                return await super().search_catalog(subject, payload)

        seller = FlakySeller({'B0AAAAAAAA': catalog_item('B0AAAAAAAA')},
                             {'B0AAAAAAAA': offers_response(['19.99'])},
                             {'B0AAAAAAAA': fee_response('5.00')})
        ops = ResearchOperations(FakeGateway(seller, FakeAds()))
        result = await ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'])
        self.assertEqual(seller.failures, 2)
        self.assertEqual(result['candidate_count'], 1)

    async def test_quota_budget_exhaustion_propagates(self):
        class AlwaysThrottledSeller(FakeSeller):
            async def search_catalog(self, subject, payload):
                raise Retryable('local_quota', delay=1)

        seller = AlwaysThrottledSeller({'B0AAAAAAAA': catalog_item('B0AAAAAAAA')},
                                       {'B0AAAAAAAA': offers_response(['19.99'])},
                                       {'B0AAAAAAAA': fee_response('5.00')})
        ops = ResearchOperations(FakeGateway(seller, FakeAds()), quota_budget=2)
        with self.assertRaises(Retryable):
            await ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'])

    async def test_mixed_currency_fails_closed(self):
        ops, _ = make_ops({'B0AAAAAAAA': catalog_item('B0AAAAAAAA')},
                          {'B0AAAAAAAA': offers_response(['19.99'], currency='EUR')},
                          {'B0AAAAAAAA': fee_response('5.00')})
        with self.assertRaises(ValueError):
            await ops.analyze_competitor('alice', 'NA', MARKET, 'B0AAAAAAAA',
                                         price='20.00', currency='USD')

    async def test_only_allowed_provider_calls(self):
        result = await self.ops.product_opportunity('alice', 'NA', MARKET, keywords=['widget'],
                                                    profile_id='123')
        allowed = {'ensure_market', 'search_catalog', 'get_catalog_item',
                   'get_item_offers', 'estimate_fees', 'list_campaigns'}
        kinds = set(self.gateway.calls) | set(self.gateway.seller.calls) | set(self.gateway.ads.calls)
        self.assertTrue(kinds <= allowed, kinds)
        json.dumps(result)


class CompareTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        asins = ['B0AAAAAAAA', 'B0BBBBBBBB', 'B0CCCCCCCC', 'B0DDDDDDDD', 'B0EEEEEEEE',
                 'B0FFFFFFFF', 'B0GGGGGGGG', 'B0HHHHHHHH', 'B0IIIIIIII', 'B0JJJJJJJJ']
        items = {a: catalog_item(a, rank=100 * (i + 1)) for i, a in enumerate(asins)}
        offers = {a: offers_response(['19.99']) for a in asins}
        fees = {a: fee_response('5.00') for a in asins}
        self.asins = asins
        self.ops, self.gateway = make_ops(items, offers, fees)

    async def test_compare_rows_matrix_ranking(self):
        result = await self.ops.compare_competitor_asins('alice', 'NA', MARKET, self.asins[:3])
        self.assertEqual(len(result['rows']), 3)
        self.assertEqual(result['ranked_asins'][0], 'B0AAAAAAAA')  # best rank wins
        self.assertIn('B0AAAAAAAA', result['missing_data_matrix'])
        self.assertTrue(result['missing_data_matrix']['B0AAAAAAAA']['title'])

    async def test_compare_input_rules(self):
        with self.assertRaises(ValueError):
            await self.ops.compare_competitor_asins('alice', 'NA', MARKET, ['B0AAAAAAAA'])
        with self.assertRaises(ValueError):
            await self.ops.compare_competitor_asins('alice', 'NA', MARKET,
                                                    ['B0AAAAAAAA', 'B0AAAAAAAA'])
        with self.assertRaises(ValueError):
            await self.ops.compare_competitor_asins('alice', 'NA', MARKET, self.asins + ['B0KKKKKKKK'])

    async def test_concurrency_cap(self):
        result = await self.ops.compare_competitor_asins('alice', 'NA', MARKET, self.asins)
        self.assertEqual(len(result['rows']), 10)
        self.assertLessEqual(self.gateway.seller.max_in_flight, 4)


class SingleAsinTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        items = {'B0AAAAAAAA': catalog_item('B0AAAAAAAA')}
        offers = {'B0AAAAAAAA': offers_response(['19.99', '24.50'])}
        fees = {'B0AAAAAAAA': fee_response('5.50')}
        self.ops, _ = make_ops(items, offers, fees)

    async def test_analyze_has_no_sales_estimate(self):
        result = await self.ops.analyze_competitor('alice', 'NA', MARKET, 'B0AAAAAAAA',
                                                   price='29.99', currency='USD')
        text = json.dumps(result)
        self.assertNotIn('sales_estimate', text)
        self.assertNotIn('estimated_sales', text)
        self.assertEqual(result['offers']['lowest_price'], '19.99')
        self.assertEqual(result['fee_estimate'], '5.50')
        self.assertEqual(result['evidence_completeness']['catalog_sections_total'], 9)

    async def test_profitability_hand_computed(self):
        result = await self.ops.calculate_profitability('alice', 'NA', MARKET, 'B0AAAAAAAA',
                                                        'USD', '29.99', '10.00', '2.50',
                                                        other_costs=['1.00'])
        self.assertEqual(result['total_cost'], '13.50')
        self.assertEqual(result['contribution'], '10.99')
        self.assertEqual(result['margin_pct'], '36.65')
        self.assertEqual(result['break_even_price'], '19.00')
        self.assertTrue(result['break_even_approximate'])

    async def test_score_insufficient_is_none_not_zero(self):
        items = {'B0AAAAAAAA': catalog_item('B0AAAAAAAA', rank=None, images=None, title=None)}
        offers = {'B0AAAAAAAA': offers_response([])}
        ops, _ = make_ops(items, offers, {'B0AAAAAAAA': fee_response('5.00')})
        result = await ops.score_launch_opportunity('alice', 'NA', MARKET, 'B0AAAAAAAA')
        self.assertIsNone(result['score'])
        self.assertEqual(result['reason'], 'insufficient_evidence')

    async def test_score_sufficient(self):
        result = await self.ops.score_launch_opportunity('alice', 'NA', MARKET, 'B0AAAAAAAA',
                                                         price='29.99', currency='USD',
                                                         cost='10.00')
        self.assertIsNotNone(result['score'])
        self.assertIn(result['confidence'], ('low', 'medium', 'high'))
        self.assertIn('calculation', result)

    async def test_no_snapshot_parameter_anywhere(self):
        for method in (self.ops.product_opportunity, self.ops.analyze_competitor,
                       self.ops.compare_competitor_asins, self.ops.calculate_profitability,
                       self.ops.score_launch_opportunity):
            self.assertNotIn('snapshot', inspect.signature(method).parameters)


if __name__ == '__main__':
    unittest.main()
