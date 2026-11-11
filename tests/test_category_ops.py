import asyncio
import unittest

from seller_backend.category_ops import CategoryOperations
from seller_backend.errors import Rejected

MARKET = 'ATVPDKIKX0DER'


def catalog_item(asin, rank=42, brand='Acme', title='Test Widget'):
    item = {'asin': asin}
    item['summaries'] = [{'marketplaceId': MARKET, 'itemName': title}]
    item['attributes'] = {'brand': [{'value': brand}]} if brand else {}
    item['salesRanks'] = [{'marketplaceId': MARKET,
                           'classificationRanks': [{'classificationId': '1', 'rank': rank}]}]
    return item


def offers_response(prices, sellers=None, currency='USD'):
    sellers = sellers or ['S1'] * len(prices)
    return {'payload': {'Offers': [
        {'SellerId': s, 'ListingPrice': {'Money': {'CurrencyCode': currency, 'Amount': p}}}
        for s, p in zip(sellers, prices)],
        'Summary': {'TotalOfferCount': len(prices)}}}


class FakeSeller:
    def __init__(self, items, offers, feedback_fail=False):
        self.items = items
        self.offers = offers
        self.feedback_fail = feedback_fail
        self.calls = []

    async def search_catalog(self, subject, payload):
        self.calls.append('search_catalog')
        found = list(self.items.values())[:payload.get('page_size', 20)]
        return {'items': found}

    async def get_item_offers(self, subject, payload):
        self.calls.append('get_item_offers')
        return self.offers[payload['asin']]

    async def get_item_browse_node(self, subject, payload):
        self.calls.append('get_item_browse_node')
        if self.feedback_fail:
            raise Rejected('feedback_forbidden')
        return {'payload': {'browseNodeId': '123', 'displayName': 'Area Rugs'}}

    async def get_browse_node_return_topics(self, subject, payload):
        self.calls.append('get_browse_node_return_topics')
        if self.feedback_fail:
            raise Rejected('feedback_forbidden')
        return {'payload': {'browseNodeId': '123', 'topics': [
            {'topic': 'Too small', 'browseNodeMetrics': {}}]}}

    async def get_browse_node_return_trends(self, subject, payload):
        self.calls.append('get_browse_node_return_trends')
        if self.feedback_fail:
            raise Rejected('feedback_forbidden')
        return {'payload': {'returnTrends': [
            {'topic': 'Too small', 'trendMetrics': []}]}}

    async def get_browse_node_review_topics(self, subject, payload):
        self.calls.append('get_browse_node_review_topics')
        if self.feedback_fail:
            raise Rejected('feedback_forbidden')
        return {'payload': {'topics': {'positiveTopics': [{'topic': 'Soft'}],
                                       'negativeTopics': [{'topic': 'Thin'}]}}}

    async def get_browse_node_review_trends(self, subject, payload):
        self.calls.append('get_browse_node_review_trends')
        if self.feedback_fail:
            raise Rejected('feedback_forbidden')
        return {'payload': {'returnTrends': []}}


class FakeGateway:
    def __init__(self, seller):
        self.seller = seller

    async def ensure_market(self, subject, region, market):
        return None


def make_ops(feedback_fail=False):
    items = {'B000000001': catalog_item('B000000001', rank=5, brand='Acme'),
             'B000000002': catalog_item('B000000002', rank=15, brand='Acme'),
             'B000000003': catalog_item('B000000003', rank=25, brand='Other')}
    offers = {'B000000001': offers_response(['10.00', '11.00'], ['S1', 'S2']),
              'B000000002': offers_response(['20.00'], ['S1']),
              'B000000003': offers_response(['30.00', '31.00'], ['S2', 'S3'])}
    seller = FakeSeller(items, offers, feedback_fail=feedback_fail)
    return CategoryOperations(FakeGateway(seller)), seller


class CategoryOpsTests(unittest.TestCase):
    def test_research_category(self):
        ops, _ = make_ops()
        out = asyncio.run(ops.research_category('alice', 'NA', MARKET, 'Area Rugs',
                                                product_type='Rug', sample_size=3))
        self.assertEqual(out['sample']['search_keywords'], ['Area Rugs'])
        self.assertEqual(out['summary']['sample_size'], 3)
        self.assertEqual(out['summary']['sales_rank']['median'], 15)
        self.assertEqual(out['summary']['lowest_price']['min'], '10.00')
        self.assertTrue(any('product_type is recorded as context' in w for w in out['warnings']))
        unavailable = {e['metric'] for e in out['unavailable']}
        self.assertIn('return_ratio', unavailable)
        self.assertIn('seller_count', unavailable)
        self.assertEqual(out['trend_data']['status'], 'UNAVAILABLE')

    def test_demand(self):
        ops, _ = make_ops()
        out = asyncio.run(ops.analyze_demand('alice', 'NA', MARKET, 'Area Rugs'))
        self.assertEqual(out['demand_proxy']['distribution']['median'], 15)
        self.assertEqual(out['buyer_preferences']['data']['positive_topics'][0]['topic'], 'Soft')
        unavailable = {e['metric'] for e in out['unavailable']}
        self.assertIn('search_volume', unavailable)
        self.assertIn('seasonal_pattern', unavailable)

    def test_competition(self):
        ops, _ = make_ops()
        out = asyncio.run(ops.analyze_competition('alice', 'NA', MARKET, 'Area Rugs'))
        self.assertEqual(len(out['competitors']), 3)
        self.assertEqual(out['summary']['brands']['top_brand'], 'Acme')
        self.assertEqual(out['review_signals']['data']['negative_topics'][0]['topic'], 'Thin')

    def test_returns_split(self):
        ops, _ = make_ops()
        out = asyncio.run(ops.analyze_returns('alice', 'NA', MARKET, 'Area Rugs'))
        self.assertEqual(out['browse_node_id'], '123')
        self.assertEqual(out['category_wide']['return_topics']['data'][0]['topic'], 'Too small')
        self.assertEqual(out['product_specific']['status'], 'UNAVAILABLE')
        self.assertEqual(out['unavailable'][0]['metric'], 'return_ratio')

    def test_returns_feedback_unavailable_warns_not_crashes(self):
        ops, _ = make_ops(feedback_fail=True)
        out = asyncio.run(ops.analyze_returns('alice', 'NA', MARKET, 'Area Rugs'))
        self.assertEqual(out['category_wide']['return_topics']['status'], 'UNAVAILABLE')
        self.assertTrue(any('browse_node_unresolved' in w for w in out['warnings']))

    def test_keywords(self):
        ops, _ = make_ops()
        out = asyncio.run(ops.research_keywords('alice', 'NA', MARKET, ['area rug', 'washable rug']))
        self.assertEqual(len(out['keywords']), 2)
        first = out['keywords'][0]
        self.assertEqual(first['catalog_match_count_first_page'], 3)
        self.assertIn('NOT search volume', first['catalog_match_note'])
        self.assertEqual(first['search_volume']['status'], 'UNAVAILABLE')
        self.assertEqual(first['competition_proxy'][0]['offer_count'], 2)

    def test_empty_search_fails_closed(self):
        seller = FakeSeller({}, {})
        ops = CategoryOperations(FakeGateway(seller))
        with self.assertRaises(Rejected):
            asyncio.run(ops.research_category('alice', 'NA', MARKET, 'No Such Thing'))

    def test_mixed_currency_sample_fails(self):
        items = {'B000000001': catalog_item('B000000001', rank=5),
                 'B000000002': catalog_item('B000000002', rank=15)}
        offers = {'B000000001': offers_response(['10.00'], currency='USD'),
                  'B000000002': offers_response(['9.00'], currency='EUR')}
        ops = CategoryOperations(FakeGateway(FakeSeller(items, offers)))
        with self.assertRaises(ValueError):
            asyncio.run(ops.research_category('alice', 'NA', MARKET, 'Area Rugs'))


if __name__ == '__main__':
    unittest.main()
