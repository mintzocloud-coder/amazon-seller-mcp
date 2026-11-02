import tempfile
import unittest
from pathlib import Path
from datetime import datetime,timezone
from cryptography.fernet import Fernet
from seller_backend.store import Store
from seller_backend.policies import Policies,PriceRule,plan_price


def rule(**kw):
    return PriceRule(**{'marketplace':'US','sku':'sku1','currency':'USD','product_type':'PRODUCT',
      'minimum_price':'10','maximum_price':'30','target_price':'25','maximum_step':'0.10',
      'fixed_fee':'1','fee_rate':'0.15','margin_rate':'0.20','tax_rate':'0',**kw})


def listing():
    return {'purchasable_offer':[{'marketplace_id':'ATVPDKIKX0DER','audience':'ALL','currency':'USD',
      'our_price':[{'schedule':[{'value_with_tax':20}]}],'minimum_seller_allowed_price':[{'schedule':[{'value_with_tax':12}]}]}]}


class PricePlanningTests(unittest.TestCase):
    def test_fees_and_margin_floor_then_step(self):
        p=plan_price(rule(),listing(),'8')
        self.assertEqual(p['target'],'22.00')
        self.assertEqual(p['floor'],'13.85')
        self.assertEqual(p['patches'][0]['value'][0]['minimum_seller_allowed_price'],listing()['purchasable_offer'][0]['minimum_seller_allowed_price'])

    def test_missing_cost(self):
        self.assertEqual(plan_price(rule(),listing(),None)['code'],'missing_cost')

    def test_cost_change_above_step_blocks(self):
        self.assertEqual(plan_price(rule(),listing(),'20')['code'],'no_permitted_price_change')

    def test_ambiguous_offer_or_scheduled_price_blocks(self):
        attrs=listing();attrs['purchasable_offer']*=2
        self.assertEqual(plan_price(rule(),attrs,'8')['code'],'ambiguous_offer')
        attrs=listing();attrs['purchasable_offer'][0]['our_price'][0]['schedule'][0]['start_at']='2030-01-01'
        self.assertEqual(plan_price(rule(),attrs,'8')['code'],'scheduled_or_discounted_offer')

    def test_invalid_rates_and_wrong_currency(self):
        for kw in ({'fee_rate':'0.8'},{'currency':'INR'},{'minimum_price':'40'},{'maximum_step':'1'}):
            with self.assertRaises(ValueError):rule(**kw)

    def test_india_maximum_retail_price_is_respected(self):
        attrs=listing();offer=attrs['purchasable_offer'][0]
        offer['marketplace_id']='A21TJRUUN4KGV';offer['currency']='INR'
        offer['maximum_retail_price']=[{'schedule':[{'value_with_tax':21}]}]
        result=plan_price(rule(marketplace='IN',currency='INR'),attrs,'8')
        self.assertEqual(result['target'],'21.00')


class PolicyStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'p.db'),Fernet.generate_key())
        self.store.initialize();self.store.provision('alice','a');self.store.provision('bob','b');self.p=Policies(self.store)

    def tearDown(self):self.store.engine.dispose();self.tmp.cleanup()

    def test_rule_upsert_version_and_isolation(self):
        first=self.p.save('alice',rule());second=self.p.save('alice',rule(target_price='24'))
        self.assertEqual(first['id'],second['id']);self.assertNotEqual(first['version'],second['version'])
        self.assertEqual(self.p.list('bob'),[])
        with self.assertRaises(LookupError):self.p.get('bob',first['id'])

    def test_due_schedule_deduplicates_and_pause_stops(self):
        self.p.save('alice',rule())
        self.assertEqual(len(self.p.schedule()),1)
        self.assertEqual(self.p.schedule(),[])
        self.store.set_enabled('alice',False)
        self.assertEqual(self.p.schedule(),[])
