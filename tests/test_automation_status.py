"""Regression tests for read-only automation visibility."""
import tempfile
import unittest
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import insert, select, update

from seller_backend.automation_status import automation_overview
from seller_backend.ads_rules import ads_rules
from seller_backend.budget_rules import budget_rules
from seller_backend.listing_rules import listing_content_rules
from seller_backend.store import Store, companies, costs, jobs, price_rules, runtime


class AutomationStatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'status.db'),
                           Fernet.generate_key())
        self.store.initialize()
        self.store.provision('alice', 'a')
        self.store.provision('bob', 'b')

    def tearDown(self):
        self.store.engine.dispose()
        self.tmp.cleanup()

    def rule(self, table, ident, company='a', enabled=False, sku='sku'):
        values = dict(id=ident, company=company,
                      subject='alice' if company == 'a' else 'bob',
                      body='{}', version='v1', enabled=enabled, next_at=0)
        if table is price_rules:
            values.update(marketplace='US', sku=sku)
        elif table is listing_content_rules:
            values.update(region='NA', marketplace_id='US-ID', sku=sku,
                          attribute='item_name', language_tag='en_US')
        else:
            values.update(region='NA', profile_id=ident, currency='USD')
        with self.store.engine.begin() as db:
            db.execute(insert(table).values(**values))

    def test_empty_and_disabled_only_are_not_ready(self):
        empty = automation_overview(self.store, 'alice')
        self.assertTrue(empty['enabled'])
        self.assertEqual(empty['coverage']['production_readiness'], 'not_verified')
        self.assertEqual(empty['coverage']['catalog_coverage'], 'unknown')
        self.assertIn('no_enabled_rules', empty['coverage']['blockers'])
        self.assertEqual(empty['reconciliation']['unverified_job_count'], 0)
        self.assertIsNone(empty['reconciliation']['oldest_unverified_job_created_at'])
        for name, table in [('price', price_rules), ('listing_content', listing_content_rules),
                            ('ads_bid', ads_rules), ('ads_budget', budget_rules)]:
            self.rule(table, name)
        disabled = automation_overview(self.store, 'alice')
        for counts in disabled['coverage']['rules'].values():
            self.assertEqual(counts, dict(total=1, enabled=0, disabled=1,
                                          configuration_state='disabled_only'))
        self.assertIn('no_enabled_rules', disabled['coverage']['blockers'])

    def test_cost_matching_and_tenant_isolation(self):
        self.rule(price_rules, 'p1', enabled=True, sku='one')
        self.rule(price_rules, 'p2', enabled=True, sku='two')
        self.rule(price_rules, 'p3', sku='disabled')
        self.rule(ads_rules, 'ads-b', company='b', enabled=True)
        with self.store.engine.begin() as db:
            db.execute(insert(costs), [
                dict(id='c1', company='a', marketplace='US', sku='one', currency='USD', landed_cost='1'),
                dict(id='c2', company='b', marketplace='US', sku='two', currency='USD', landed_cost='1'),
                dict(id='c3', company='a', marketplace='CA', sku='two', currency='CAD', landed_cost='1'),
            ])
        result = automation_overview(self.store, 'alice')
        coverage = result['coverage']
        self.assertEqual(coverage['enabled_price_rules_missing_costs'], 1)
        self.assertEqual(coverage['cost_row_count'], 2)
        self.assertEqual(coverage['rules']['price']['enabled'], 2)
        self.assertEqual(coverage['rules']['ads_bid']['total'], 0)
        self.assertIn('enabled_price_rules_missing_costs', coverage['blockers'])
        self.assertNotIn('no_enabled_rules', coverage['blockers'])
        with self.store.engine.begin() as db:
            db.execute(update(companies).where(companies.c.id == 'a').values(enabled=False))
        self.assertIn('company_automation_paused',
                      automation_overview(self.store, 'alice')['coverage']['blockers'])
        with self.assertRaises(PermissionError):
            automation_overview(self.store, 'unprovisioned')

    def test_all_history_unverified_counts_do_not_promote_acceptance(self):
        for index, status in enumerate(['needs_reconciliation', 'submitted', 'queued',
                                         'succeeded', 'unknown-status']):
            job_id = self.store.enqueue('alice', 'listing_patch', {}, str(index))
            with self.store.engine.begin() as db:
                db.execute(update(jobs).where(jobs.c.id == job_id).values(status=status, created=index + 1))
                if status in {'queued', 'succeeded'}:
                    db.execute(update(runtime).where(runtime.c.job_id == job_id).values(phase='reconcile'))
        other = self.store.enqueue('bob', 'listing_patch', {}, 'other')
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == other)
                       .values(status='needs_reconciliation', created=0))
            # A missing runtime must not hide an uncertain job.
            from sqlalchemy import delete
            uncertain = db.scalar(select(jobs.c.id).where(jobs.c.company == 'a',
                                                         jobs.c.status == 'needs_reconciliation'))
            db.execute(delete(runtime).where(runtime.c.job_id == uncertain))
        for index in range(105):
            job_id = self.store.enqueue('alice', 'create_report', {}, 'new-' + str(index))
            with self.store.engine.begin() as db:
                db.execute(update(jobs).where(jobs.c.id == job_id).values(status='succeeded'))
        self.assertEqual(len(self.store.jobs('alice')), 100)
        before = self.store.jobs('alice')
        result = automation_overview(self.store, 'alice')
        recon = result['reconciliation']
        self.assertEqual(recon['unverified_job_count'], 3)
        self.assertEqual(recon['oldest_unverified_job_created_at'], 1)
        self.assertEqual(recon['job_counts']['submitted'], 1)
        self.assertEqual(recon['job_counts']['needs_reconciliation'], 1)
        self.assertEqual(recon['job_counts']['succeeded'], 106)
        self.assertEqual(recon['job_counts']['other'], 1)
        self.assertFalse(recon['automatic_verification_guaranteed'])
        self.assertIn('unverified_jobs_present', result['coverage']['blockers'])
        self.assertEqual(before, self.store.jobs('alice'))

    def test_overview_issues_only_reads(self):
        from sqlalchemy import event
        statements = []

        def capture(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement.lstrip().split(None, 1)[0].upper())

        event.listen(self.store.engine, 'before_cursor_execute', capture)
        try:
            automation_overview(self.store, 'alice')
        finally:
            event.remove(self.store.engine, 'before_cursor_execute', capture)
        self.assertTrue(statements)
        self.assertEqual(set(statements), {'SELECT'})
