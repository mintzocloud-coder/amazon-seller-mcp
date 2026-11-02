import copy
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import select, update

from seller_backend.errors import Blocked
from seller_backend.listing_rules import ListingRule, ListingRules, listing_metadata, listing_content_rules, plan_listing
from seller_backend.store import Store, jobs
from seller_backend.worker import fingerprint


MARKET = 'ATVPDKIKX0DER'


def rule(**changes):
    return ListingRule(**{'region': 'NA', 'marketplace_id': MARKET, 'sku': 'SKU', 'product_type': 'PRODUCT',
                          'attribute': 'item_name', 'language_tag': 'en_US', 'transform': 'normalize_whitespace', **changes})


def attributes(value='  Approved \t product\n name  '):
    return {'item_name': [{'value': value, 'marketplace_id': MARKET, 'language_tag': 'en_US'}],
            'purchasable_offer': [{'currency': 'USD', 'our_price': [{'value': 20}]}]}


class PlanningTests(unittest.TestCase):
    def test_normalizes_without_semantic_invention_or_source_mutation(self):
        original = attributes()
        snapshot = copy.deepcopy(original)
        result = plan_listing(rule(), original)
        self.assertEqual(result['patches'][0]['value'][0]['value'], 'Approved product name')
        self.assertEqual(original, snapshot)
        self.assertEqual(plan_listing(rule(), attributes('Approved product name'))['code'], 'already_matches')

    def test_approved_replacement_is_literal_and_count_bound(self):
        approved = rule(transform='approved_replacement', approved_values=['Seller {approved} copy'])
        self.assertEqual(plan_listing(approved, attributes())['patches'][0]['value'][0]['value'], 'Seller {approved} copy')
        bullets = {'bullet_point': [{'value': 'One', 'marketplace_id': MARKET, 'language_tag': 'en_US'},
                                   {'value': 'Two', 'marketplace_id': MARKET, 'language_tag': 'en_US'}]}
        self.assertEqual(plan_listing(rule(attribute='bullet_point', transform='approved_replacement', approved_values=['A']), bullets)['code'], 'replacement_count_mismatch')

    def test_preserves_other_market_language_and_nonvalue_fields(self):
        original = attributes()
        original['item_name'][0]['custom_selector'] = 'keep'
        original['item_name'] += [{'value': 'French', 'marketplace_id': MARKET, 'language_tag': 'fr_FR'},
                                  {'value': 'Canada', 'marketplace_id': 'CA', 'language_tag': 'en_CA'}]
        result = plan_listing(rule(), original)['patches'][0]['value']
        self.assertEqual(result[0]['custom_selector'], 'keep')
        self.assertEqual(result[1:], original['item_name'][1:])

    def test_ambiguous_missing_invalid_and_oversize_content_fail_closed(self):
        cases = [{}, {'item_name': []}, {'item_name': [{'value': 'Name'}]},
                 {'item_name': [{'value': 1, 'marketplace_id': MARKET, 'language_tag': 'en_US'}]},
                 attributes('x' * 201), attributes('   ')]
        duplicated = attributes(); duplicated['item_name'] *= 2; cases.append(duplicated)
        for original in cases:
            with self.subTest(original=original):
                self.assertNotEqual(plan_listing(rule(), original)['code'], 'planned')

    def test_configuration_restricts_scope_operations_and_approved_values(self):
        for changes in [{'attribute': 'purchasable_offer'}, {'attribute': 'generic_keyword'},
                        {'language_tag': ''}, {'region': 'XX'}, {'transform': 'generate'},
                        {'transform': 'approved_replacement'}, {'approved_values': ['Unauthorized']},
                        {'transform': 'approved_replacement', 'approved_values': [' ']},
                        {'transform': 'approved_replacement', 'approved_values': ['x' * 201]},
                        {'company': 'foreign'}]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                rule(**changes)


class Gateway:
    def __init__(self):
        self.attrs = attributes()
        self.reads = []

    async def get_listing(self, subject, payload):
        self.reads.append((subject, payload))
        return {'attributes': copy.deepcopy(self.attrs)}


class RuleStorageTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'rules.db'), Fernet.generate_key())
        self.store.initialize(); listing_metadata.create_all(self.store.engine)
        self.store.provision('alice', 'a'); self.store.provision('bob', 'b')
        self.store.connect('alice', 'seller', 'NA', 'seller-a', 'refresh')
        self.rules = ListingRules(self.store)
        self.gateway = Gateway()

    def tearDown(self):
        self.store.engine.dispose(); self.tmp.cleanup()

    def payload(self, saved):
        planned = plan_listing(rule(), attributes())
        return {'region': 'NA', 'marketplace_id': MARKET, 'sku': 'SKU', 'product_type': 'PRODUCT',
                'patches': planned['patches'], 'expected': fingerprint(attributes()),
                '_listing_rule': {'id': saved['id'], 'version': saved['version']}}

    async def test_company_isolation_versions_and_rule_pause(self):
        first = self.rules.save('alice', rule())
        second = self.rules.save('alice', rule())
        self.assertEqual(first['id'], second['id']); self.assertNotEqual(first['version'], second['version'])
        self.assertEqual(self.rules.list('bob'), [])
        with self.assertRaises(LookupError):
            self.rules.get('bob', first['id'])
        stopped = self.rules.set_enabled('alice', first['id'], False)
        self.assertFalse(stopped['enabled']); self.assertNotEqual(stopped['version'], second['version'])
        self.assertEqual(await self.rules.schedule(self.gateway), [])

    async def test_scheduler_reads_fresh_and_queues_guarded_autonomous_patch_once(self):
        saved = self.rules.save('alice', rule())
        queued = await self.rules.schedule(self.gateway)
        self.assertEqual(len(queued), 1)
        job = self.store.get_job('alice', queued[0])
        import json
        payload = json.loads(job['payload'])
        self.assertTrue(job['autonomous']); self.assertEqual(job['kind'], 'listing_patch')
        self.assertEqual(payload['_listing_rule'], {'id': saved['id'], 'version': saved['version']})
        self.assertEqual(payload['expected'], fingerprint(attributes()))
        self.assertEqual(await self.rules.schedule(self.gateway), [])

    async def test_pending_or_unknown_job_blocks_new_automatic_writes(self):
        saved = self.rules.save('alice', rule())
        queued = await self.rules.schedule(self.gateway)
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == queued[0]).values(status='needs_reconciliation'))
            db.execute(update(listing_content_rules).values(next_at=0))
        self.assertEqual(await self.rules.schedule(self.gateway), [])
        self.rules.save('alice', rule(transform='approved_replacement', approved_values=['Different approved content']))
        self.assertEqual(await self.rules.schedule(self.gateway), [])

    async def test_noop_pause_and_crossmarket_array_never_enqueue(self):
        self.rules.save('alice', rule())
        self.gateway.attrs = attributes('Approved product name')
        self.assertEqual(await self.rules.schedule(self.gateway), [])
        with self.store.engine.begin() as db:
            db.execute(update(listing_content_rules).values(next_at=0))
        self.gateway.attrs = attributes()
        self.gateway.attrs['item_name'].append({'value': 'Foreign', 'marketplace_id': 'OTHER', 'language_tag': 'en_US'})
        self.assertEqual(await self.rules.schedule(self.gateway), [])
        self.store.set_enabled('alice', False)
        self.assertEqual(await self.rules.schedule(self.gateway), [])

    async def test_final_guard_requires_trusted_fresh_matching_preview(self):
        saved = self.rules.save('alice', rule())
        payload = self.payload(saved)
        with self.assertRaises(Blocked):
            self.rules.guard_patch('alice', payload, attributes())
        approval = self.rules.preview_approval('alice', payload, {'status': 'VALID', 'issues': []})
        self.rules.guard_patch('alice', payload, attributes(), approval=approval)
        with self.assertRaises(Blocked):
            self.rules.guard_patch('alice', payload, attributes(), approval=replace(approval, expires_at=0))
        foreign = ListingRules(self.store).preview_approval('alice', payload, {'status': 'VALID', 'issues': []})
        with self.assertRaises(Blocked):
            self.rules.guard_patch('alice', payload, attributes(), approval=foreign)
        bad = copy.deepcopy(payload); bad['patches'][0]['value'][0]['value'] = 'Invented'
        with self.assertRaises(Blocked):
            self.rules.guard_patch('alice', bad, attributes(), approval=approval)

    async def test_final_guard_blocks_changed_rule_snapshot_company_pause_and_revoked_connection(self):
        saved = self.rules.save('alice', rule()); payload = self.payload(saved)
        approval = self.rules.preview_approval('alice', payload, {'status': 'VALID', 'issues': []})
        with self.assertRaises(Blocked):
            self.rules.guard_patch('alice', payload, attributes('Manual change'), approval=approval)
        self.store.set_enabled('alice', False)
        with self.assertRaises(Blocked):
            self.rules.guard_patch('alice', payload, attributes(), approval=approval)
        self.store.set_enabled('alice', True)
        self.rules.set_enabled('alice', saved['id'], False)
        with self.assertRaises(Blocked):
            self.rules.guard_patch('alice', payload, attributes(), approval=approval)

    async def test_preview_rejection_and_error_evidence_fail_closed(self):
        saved = self.rules.save('alice', rule()); payload = self.payload(saved)
        for response in ({}, {'status': 'ACCEPTED'}, {'status': 'VALID', 'issues': [{'severity': 'ERROR'}]},
                         {'status': 'VALID', 'issues': 'invalid'}):
            with self.assertRaises(Blocked):
                self.rules.preview_approval('alice', payload, response)

    async def test_dispatch_crash_before_enqueue_recovers_frozen_reservation(self):
        from unittest.mock import patch
        self.rules.save('alice', rule())
        with patch.object(self.store, 'enqueue', side_effect=RuntimeError('crash')):
            with self.assertRaises(RuntimeError):
                await self.rules.schedule(self.gateway)
        with self.store.engine.connect() as db:
            saved = dict(db.execute(select(listing_content_rules)).mappings().one())
        self.assertIsNotNone(saved['pending_payload'])
        self.gateway.attrs = attributes('Manual change after reservation')
        queued = await self.rules.schedule(self.gateway)
        self.assertEqual(len(queued), 1)
        import json
        queued_payload = json.loads(self.store.get_job('alice', queued[0])['payload'])
        self.assertEqual(queued_payload['expected'], fingerprint(attributes()))
        with self.assertRaises(Blocked):
            self.rules.guard_patch('alice', queued_payload, self.gateway.attrs)

    async def test_dispatch_crash_after_enqueue_links_existing_job_without_duplicate(self):
        from unittest.mock import patch
        self.rules.save('alice', rule())
        enqueue = self.store.enqueue
        def crash(*args, **kwargs):
            enqueue(*args, **kwargs)
            raise RuntimeError('crash after enqueue')
        with patch.object(self.store, 'enqueue', side_effect=crash):
            with self.assertRaises(RuntimeError):
                await self.rules.schedule(self.gateway)
        existing = self.store.jobs('alice')
        self.assertEqual(len(existing), 1)
        self.assertEqual(await self.rules.schedule(self.gateway), [existing[0]['id']])
        self.assertEqual(len(self.store.jobs('alice')), 1)
        with self.store.engine.connect() as db:
            saved = dict(db.execute(select(listing_content_rules)).mappings().one())
        self.assertEqual(saved['pending_job_id'], existing[0]['id'])
        self.assertIsNone(saved['pending_payload'])
        self.assertEqual(await self.rules.schedule(self.gateway), [])

    async def test_revoked_regional_connection_stops_final_send(self):
        saved = self.rules.save('alice', rule()); payload = self.payload(saved)
        approval = self.rules.preview_approval('alice', payload, {'status': 'VALID', 'issues': []})
        self.store.disconnect('alice', 'seller', 'NA')
        with self.assertRaises(Blocked):
            self.rules.guard_patch('alice', payload, attributes(), approval=approval)

    async def test_rule_edited_during_snapshot_read_cannot_queue_old_plan(self):
        self.rules.save('alice', rule())
        async def read(subject, target):
            self.rules.save('alice', rule(transform='approved_replacement', approved_values=['New approved text']))
            return {'attributes': attributes()}
        self.gateway.get_listing = read
        self.assertEqual(await self.rules.schedule(self.gateway), [])
        self.assertEqual(self.store.jobs('alice'), [])

    async def test_rule_edit_after_valid_guard_is_caught_by_atomic_store_write_guard(self):
        self.rules.save('alice', rule())
        ident = (await self.rules.schedule(self.gateway))[0]
        job = self.store.claim(ident)
        payload = job['payload']
        approval = self.rules.preview_approval('alice', payload, {'status': 'VALID', 'issues': []})
        self.rules.guard_patch('alice', payload, attributes(), approval)
        # Simulate another request editing the rule between the per-rule check
        # and Store.guard(mark_write=True) in the worker's before-send callback.
        self.rules.save('alice', rule(transform='approved_replacement', approved_values=['New approved content']))
        with self.assertRaisesRegex(Blocked, 'policy_changed_or_paused'):
            self.store.guard(job, mark_write=True)

    async def test_rule_toggle_after_valid_guard_invalidates_queued_company_policy(self):
        saved = self.rules.save('alice', rule())
        ident = (await self.rules.schedule(self.gateway))[0]
        job = self.store.claim(ident)
        payload = job['payload']
        approval = self.rules.preview_approval('alice', payload, {'status': 'VALID', 'issues': []})
        self.rules.guard_patch('alice', payload, attributes(), approval)
        self.rules.set_enabled('alice', saved['id'], False)
        with self.assertRaisesRegex(Blocked, 'policy_changed_or_paused'):
            self.store.guard(job, mark_write=True)


if __name__ == '__main__':
    unittest.main()
