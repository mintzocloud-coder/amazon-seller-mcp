import unittest
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from dataclasses import replace
from automation import Snapshot, Policy, decide


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 10, 24, tzinfo=timezone.utc)
        self.s = Snapshot('company-a', 'US', 'sku1', 'USD', self.now, D('20'), D('8'), D('1'))
        self.p = Policy('company-a', 'US', 'USD', True, D('12'), D('25'), D('0.10'), D('0.20'), D('2'))

    def test_price_floor(self):
        self.assertEqual(decide(self.s, self.p, self.now, price=D('5')).price, D('18.00'))

    def test_price_ceiling(self):
        self.assertEqual(decide(self.s, self.p, self.now, price=D('100')).price, D('22.00'))

    def test_missing_cost_blocks_price_but_not_bid(self):
        r = decide(replace(self.s, landed_cost=None), self.p, self.now, price=D('19'), bid=D('1.1'))
        self.assertIsNone(r.price)
        self.assertEqual(r.bid, D('1.10'))
        self.assertIn('missing_cost', r.reasons)

    def test_cross_tenant(self):
        with self.assertRaises(ValueError):
            decide(self.s, replace(self.p, company='other'), self.now)

    def test_wrong_marketplace_or_currency(self):
        for p in (replace(self.p, marketplace='UK'), replace(self.p, currency='INR')):
            with self.assertRaises(ValueError):
                decide(self.s, p, self.now)

    def test_stale_and_future_data(self):
        for date in (self.now-timedelta(hours=3), self.now+timedelta(seconds=1)):
            self.assertIsNone(decide(replace(self.s, observed_at=date), self.p, self.now, price=D('19')).price)

    def test_pause(self):
        r = decide(self.s, replace(self.p, enabled=False), self.now, price=D('19'), bid=D('1.1'))
        self.assertEqual(r.reasons, ('paused',))
        self.assertIsNone(r.price)
        self.assertIsNone(r.bid)

    def test_missing_price_limits(self):
        r = decide(self.s, replace(self.p, min_price=None), self.now, price=D('19'))
        self.assertIsNone(r.price)

    def test_bid_limit(self):
        self.assertEqual(decide(self.s, self.p, self.now, bid=D('10')).bid, D('1.20'))

    def test_invalid_money(self):
        for v in (D('NaN'), D('Infinity'), D('-1')):
            with self.assertRaises(ValueError):
                decide(self.s, self.p, self.now, price=v)

    def test_invalid_policy(self):
        with self.assertRaises(ValueError):
            decide(self.s, replace(self.p, min_price=D('30')), self.now, price=D('19'))

    def test_unchanged_has_no_write(self):
        r = decide(self.s, self.p, self.now, price=D('20'), bid=D('1'))
        self.assertIsNone(r.price)
        self.assertIsNone(r.bid)

    def test_floor_above_step_skips(self):
        r = decide(self.s, replace(self.p, min_price=D('24')), self.now, price=D('24'))
        self.assertIsNone(r.price)


if __name__ == '__main__':
    unittest.main()
