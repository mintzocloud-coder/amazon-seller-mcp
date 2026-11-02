"""Admin authorization, scope, sanitization and atomic pause controls."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet
from sqlalchemy import select, insert, update, func
from seller_backend.store import Store, companies, jobs, runtime, outbox, audit
from seller_backend.admin_ops import AdminOperations

class AdminOperationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'admin.db'),Fernet.generate_key())
        self.store.initialize()
        self.store.provision('operator','ops',admin=True)
        self.store.provision('alice','company-a')
        self.store.provision('bob','company-b')
        self.admin=AdminOperations(self.store)

    def tearDown(self):self.store.engine.dispose();self.tmp.cleanup()

    def job(self,subject,status='failed',kind='listing_patch',created=None):
        identifier=self.store.enqueue(subject,kind,{'buyer':'buyer@example.test','token':'sk-secret','sku':'sensitive-sku'},'job-'+str(len(self.store.jobs(subject))))
        values={'status':status,'result':json.dumps({'token':'response-secret','address':'private address'})}
        if created is not None:values['created']=created
        with self.store.engine.begin() as db:db.execute(update(jobs).where(jobs.c.id==identifier).values(**values))
        return identifier

    def test_nonadmin_and_unknown_identity_rejected_everywhere(self):
        for subject in ['alice','unknown']:
            for method in ['summary','pause_company_automation','list_attention_jobs']:
                with self.subTest(subject=subject,method=method),self.assertRaises(PermissionError):
                    getattr(self.admin,method)(subject,'company-a')
        with self.store.engine.connect() as db:
            self.assertTrue(db.scalar(select(companies.c.enabled).where(companies.c.id=='company-a')))

    def test_explicit_company_required_and_validated(self):
        for company in [None,'',{},'x'*101,'bad\ncompany']:
            with self.subTest(company=company),self.assertRaises(ValueError):self.admin.summary('operator',company)
        with self.assertRaises(LookupError):self.admin.summary('operator','missing')

    def test_summary_global_operator_target_is_scoped_and_sanitized(self):
        self.store.connect('alice','seller','NA','private-seller-id','refresh-secret')
        self.job('alice','failed');self.job('alice','needs_reconciliation');self.job('bob','failed')
        class NoDecrypt:
            def decrypt(self,value):raise AssertionError('summary must not decrypt credentials')
        self.store.cipher=NoDecrypt()
        result=self.admin.summary('operator','company-a')
        self.assertEqual(result['company'],'company-a')
        self.assertEqual(result['job_counts']['failed'],1)
        self.assertEqual(result['job_counts']['needs_reconciliation'],1)
        self.assertEqual(result['attention_job_count'],2)
        self.assertEqual(result['connections'],[{'provider':'seller','region':'NA','active':True,'count':1}])
        output=json.dumps(result)
        for secret in ['refresh-secret','private-seller-id','buyer@example.test','response-secret','private address','sensitive-sku','operator']:
            self.assertNotIn(secret,output)
        self.assertFalse(result['retry_available'])

    def test_pause_target_only_and_atomic_actor_target_audit(self):
        before=self.admin.summary('operator','company-a')
        result=self.admin.pause_company_automation('operator','company-a')
        self.assertTrue(result['changed']);self.assertFalse(result['automation_enabled'])
        self.assertTrue(self.admin.summary('operator','company-b')['automation_enabled'])
        with self.store.engine.connect() as db:
            rows=db.execute(select(audit).where(audit.c.id.in_([result['operation_id']+':actor',result['operation_id']+':target']))).mappings().all()
        self.assertEqual({r['company'] for r in rows},{'ops','company-a'})
        self.assertEqual({r['subject'] for r in rows},{'operator'})
        self.assertEqual({r['action'] for r in rows},{'admin.pause.actor','admin.automation.paused'})
        self.assertTrue(before['automation_enabled'])

    def test_pause_is_idempotent_but_every_request_audited(self):
        first=self.admin.pause_company_automation('operator','company-a')
        with self.store.engine.connect() as db:version=db.scalar(select(companies.c.policy_version).where(companies.c.id=='company-a'))
        second=self.admin.pause_company_automation('operator','company-a')
        self.assertNotEqual(first['operation_id'],second['operation_id']);self.assertFalse(second['changed'])
        with self.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(companies.c.policy_version).where(companies.c.id=='company-a')),version)
            self.assertEqual(db.scalar(select(func.count()).select_from(audit).where(audit.c.action.like('admin.%'))),4)

    def test_audit_failure_rolls_back_pause(self):
        from sqlalchemy.exc import IntegrityError
        with self.store.engine.begin() as db:
            db.execute(insert(audit).values(id='collision:actor',company='ops',subject='operator',action='test',created=0))
        with patch('seller_backend.admin_ops.secrets.token_hex',return_value='collision'):
            with self.assertRaises(IntegrityError):self.admin.pause_company_automation('operator','company-a')
        self.assertTrue(self.admin.summary('operator','company-a')['automation_enabled'])

    def test_pause_blocks_existing_autonomous_job_at_claim(self):
        job_id=self.store.enqueue('alice','listing_patch',{'region':'NA'},'autonomous',True)
        self.admin.pause_company_automation('operator','company-a')
        self.assertIsNone(self.store.claim(job_id))
        self.assertEqual(self.store.get_job('alice',job_id)['status'],'blocked')

    def test_attention_list_only_target_and_attention_statuses(self):
        expected={self.job('alice',s) for s in ['failed','blocked','needs_reconciliation']}
        self.job('alice','succeeded');self.job('alice','queued');self.job('bob','failed')
        result=self.admin.list_attention_jobs('operator','company-a')
        self.assertEqual({r['job_id'] for r in result['jobs']},expected)
        self.assertTrue(all(r['retry_available'] is False for r in result['jobs']))
        output=json.dumps(result)
        for secret in ['response-secret','buyer@example.test','sensitive-sku','private address','subject','payload','dedup']:
            self.assertNotIn(secret,output)

    def test_attention_pagination_is_stable_for_equal_timestamps(self):
        expected={self.job('alice','failed',created=100) for _ in range(5)}
        observed=[];cursor=None
        for _ in range(3):
            result=self.admin.list_attention_jobs('operator','company-a',limit=2,before=cursor)
            observed.extend(r['job_id'] for r in result['jobs']);cursor=result['next_before']
        self.assertIsNone(cursor);self.assertEqual(len(observed),5);self.assertEqual(set(observed),expected)
        self.assertEqual(observed,sorted(observed,reverse=True))

    def test_attention_limits_and_foreign_cursor_fail_closed(self):
        foreign=self.job('bob','failed')
        for limit in [0,101,True,'10']:
            with self.subTest(limit=limit),self.assertRaises(ValueError):self.admin.list_attention_jobs('operator','company-a',limit=limit)
        for cursor in [foreign,'missing']:
            with self.subTest(cursor=cursor),self.assertRaises(LookupError):self.admin.list_attention_jobs('operator','company-a',before=cursor)

    def test_unknown_database_labels_not_returned(self):
        self.job('alice','failed',kind='token-secret-in-kind')
        self.job('alice','secret-status')
        self.assertNotIn('token-secret',json.dumps(self.admin.list_attention_jobs('operator','company-a')))
        result=self.admin.summary('operator','company-a')
        self.assertNotIn('secret-status',json.dumps(result));self.assertEqual(result['job_counts']['other'],1)

    def test_uncertain_marker_erasure_never_enables_admin_retry(self):
        identifier=self.store.enqueue('alice','listing_patch',{'region':'NA'},'uncertain')
        job=self.store.claim(identifier)
        self.store.finish(job,'needs_reconciliation',{'code':'amazon_write_transport'})
        with self.store.engine.connect() as db:
            self.assertFalse(db.scalar(select(runtime.c.write_started).where(runtime.c.job_id==identifier)))
            old_outbox=db.scalar(select(func.count()).select_from(outbox))
        result=self.admin.list_attention_jobs('operator','company-a')
        self.assertEqual(result['jobs'][0]['status'],'needs_reconciliation')
        self.assertFalse(result['jobs'][0]['retry_available'])
        self.assertFalse(hasattr(self.admin,'retry_job'))
        with self.store.engine.connect() as db:self.assertEqual(db.scalar(select(func.count()).select_from(outbox)),old_outbox)

    def test_company_discovery_requires_admin_and_bounded_cursor(self):
        for subject in ['alice','unknown']:
            with self.subTest(subject=subject),self.assertRaises(PermissionError):
                self.admin.list_companies(subject)
        for limit in [0,101,True,'10']:
            with self.subTest(limit=limit),self.assertRaises(ValueError):
                self.admin.list_companies('operator',limit=limit)
        for cursor in ['',{},'bad\ncompany','x'*101]:
            with self.subTest(cursor=cursor),self.assertRaises(ValueError):
                self.admin.list_companies('operator',before=cursor)

    def test_company_discovery_paginates_only_sanitized_rows(self):
        self.store.connect('alice','seller','NA','private-seller','refresh-secret')
        self.admin.pause_company_automation('operator','company-a')
        cursor=None;rows=[]
        for _ in range(3):
            result=self.admin.list_companies('operator',limit=1,before=cursor)
            self.assertEqual(set(result),{'companies','next_before'})
            self.assertTrue(all(set(row)=={'id','enabled'} for row in result['companies']))
            rows.extend(result['companies']);cursor=result['next_before']
        self.assertIsNone(cursor)
        self.assertEqual([r['id'] for r in rows],['ops','company-b','company-a'])
        self.assertFalse(rows[-1]['enabled'])
        output=json.dumps(rows)
        for value in ['alice','operator','private-seller','refresh-secret','subject','secret']:
            self.assertNotIn(value,output)

    def test_summary_counts_all_standing_rule_families_without_evidence(self):
        from seller_backend.ads_rules import ads_rules
        from seller_backend.listing_rules import listing_content_rules
        with self.store.engine.begin() as db:
            for index,(company,enabled) in enumerate([('company-a',True),('company-a',False),('company-b',True)]):
                db.execute(insert(ads_rules).values(id='ads-'+str(index),company=company,subject='private-subject',
                    region='NA',profile_id=str(index),currency='USD',body='private-body',version='v',enabled=enabled,
                    next_at=0,evidence='private-evidence',report_state='private-report'))
                db.execute(insert(listing_content_rules).values(id='content-'+str(index),company=company,subject='private-subject',
                    region='NA',marketplace_id='MARKET',sku='private-sku-'+str(index),attribute='item_name',
                    language_tag='en_US',body='private-body',version='v',enabled=enabled,next_at=0))
        self.job('alice',kind='ads_rule')
        result=self.admin.summary('operator','company-a')
        self.assertEqual(result['ads_rule_counts'],{'total':2,'enabled':1})
        self.assertEqual(result['listing_content_rule_counts'],{'total':2,'enabled':1})
        self.assertEqual(self.admin.list_attention_jobs('operator','company-a')['jobs'][0]['kind'],'ads_rule')
        self.assertNotIn('private-',json.dumps(result))
