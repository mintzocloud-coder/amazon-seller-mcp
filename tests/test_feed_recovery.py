import copy
import json
import tempfile
import time
import unittest
from pathlib import Path

from cryptography.fernet import Fernet

from seller_backend.errors import Blocked, Retryable, UncertainWrite
from seller_backend.bulk_ops import FeedResult, ItemOutcome
from seller_backend.feed_workflow import run_feed, _bounded_report
from seller_backend.store import Store


URL = 'https://feeds.s3.amazonaws.com/doc?X-Amz-Signature=sig'


class Gateway:
    transport = None

    def __init__(self, store):
        self.store = store
        self.calls = []
        self.submit_error = None

    async def ensure_market(self, *args):
        pass

    def path(self, subject, payload):
        return '/listings/2021-08-01/items/SELLER/' + payload['sku']

    async def request(self, subject, provider, region, method, path, **kwargs):
        if kwargs.get('before_send'):
            kwargs['before_send']()
        self.calls.append((method, path))
        if method == 'PATCH':
            return {'status': 'VALID', 'issues': []}
        if method == 'POST' and path.endswith('/documents'):
            return {'feedDocumentId': 'new-doc', 'url': URL}
        if method == 'POST':
            if self.submit_error:
                raise self.submit_error
            return {'feedId': 'feed-1'}
        if '/documents/' in path:
            return {'feedDocumentId': 'report-1', 'url': URL}
        return {'feedId': 'feed-1', 'feedType': 'JSON_LISTINGS_FEED', 'marketplaceIds': ['US'],
                'processingStatus': 'DONE', 'resultFeedDocumentId': 'report-1'}

    async def get_listing(self, subject, payload):
        return {'attributes': {'item_name': [{'value': 'New'}]}}


class Storage:
    uploads = []
    data = b''

    def __init__(self, **kwargs):
        pass

    async def upload(self, url, content):
        self.uploads.append(url)

    async def download(self, url, **kwargs):
        return self.data


class FeedRecoveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        from unittest.mock import patch
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'feed.db'), Fernet.generate_key())
        self.store.initialize(); self.store.provision('alice', 'company')
        self.store.connect('alice', 'seller', 'NA', 'SELLER', 'refresh')
        self.gateway = Gateway(self.store)
        self.message = {'messageId': 1, 'sku': 'SKU', 'operationType': 'PATCH', 'productType': 'PRODUCT',
                        'patches': [{'op': 'replace', 'path': '/attributes/item_name', 'value': [{'value': 'New'}]}]}
        ident = self.store.enqueue('alice', 'bulk_feed', {'region': 'NA', 'marketplace_id': 'US', 'messages': [self.message]}, 'test')
        self.job = self.store.claim(ident)
        Storage.uploads = []; Storage.data = b''
        self.patch = patch('seller_backend.feed_workflow.BoundedFeedStorage', Storage)
        self.patch.start()

    def tearDown(self):
        self.patch.stop(); self.store.engine.dispose(); self.tmp.cleanup()

    async def run_flow(self):
        return await run_feed(self.store, self.gateway, self.job, lambda: self.store.guard(self.job, mark_write=True))

    async def test_expired_url_or_document_is_replaced_before_submission(self):
        for uploaded in (False, True):
            with self.subTest(uploaded=uploaded):
                self.gateway.calls.clear()
                self.store.checkpoint(self.job, {'document_id': 'old-doc', 'url': URL, 'uploaded': uploaded,
                    'document_created_at': time.time() - 200000, 'upload_url_expires_at': time.time() - 100,
                    'document_expires_at': time.time() - 100})
                status, result, delay, phase = await self.run_flow()
                self.assertEqual(status, 'submitted')
                self.assertIn(('POST', '/feeds/2021-06-30/documents'), self.gateway.calls)
                state = self.store.saga(self.job)
                self.assertEqual(state['document_id'], 'new-doc')
                self.assertGreater(state['document_expires_at'], time.time())
                self.assertEqual(state['submission_state'], 'accepted')

    async def test_uncertain_submit_intent_survives_and_blocks_replay(self):
        self.gateway.submit_error = UncertainWrite('ambiguous')
        with self.assertRaises(UncertainWrite):
            await self.run_flow()
        self.assertEqual(self.store.saga(self.job)['submission_state'], 'uncertain')
        count = len(self.gateway.calls)
        self.gateway.submit_error = None
        with self.assertRaises(Blocked):
            await self.run_flow()
        self.assertEqual(len(self.gateway.calls), count)

    async def test_known_rejection_clears_submission_intent(self):
        self.gateway.submit_error = Retryable('amazon_throttled')
        with self.assertRaises(Retryable):
            await self.run_flow()
        self.assertEqual(self.store.saga(self.job)['submission_state'], 'not_submitted')
        self.gateway.submit_error = None
        self.assertEqual((await self.run_flow())[0], 'submitted')

    async def test_bounded_report_evidence_is_retained_and_returned(self):
        await self.run_flow()
        self.store.finish(self.job, 'submitted', {}, phase='reconcile')
        self.job = self.store.claim(self.job['id'])
        issue = {'messageId': 1, 'sku': 'SKU', 'severity': 'ERROR', 'code': 'BAD_VALUE', 'message': 'Correct value ' + 'x' * 10000}
        Storage.data = json.dumps({'header': {'sellerId': 'SELLER', 'feedId': 'feed-1', 'version': '2.0'},
            'issues': [copy.deepcopy(issue) for _ in range(100)],
            'summary': {'errors': 100, 'warnings': 0, 'messagesProcessed': 1, 'messagesAccepted': 0, 'messagesInvalid': 1}}).encode()
        status, result, delay, phase = await self.run_flow()
        self.assertEqual(status, 'failed')
        self.assertEqual(result['retry_message_ids'], [1])
        self.assertEqual(result['outcomes'][0]['next_action'], 'correct_before_retry')
        self.assertEqual(result['outcomes'][0]['issues'][0]['code'], 'BAD_VALUE')
        state = self.store.saga(self.job)
        self.assertLess(len(json.dumps(state).encode()), 16000)
        self.assertEqual(state['report_summary']['messagesInvalid'], 1)
        self.assertTrue(state['report_evidence_truncated'])

    async def test_known_feed_id_never_recreates_expired_document(self):
        await self.run_flow()
        state = self.store.saga(self.job)
        state['document_expires_at'] = 0
        self.store.checkpoint(self.job, state)
        Storage.data = json.dumps({'header': {'sellerId': 'SELLER', 'feedId': 'feed-1', 'version': '2.0'},
            'issues': [], 'summary': {'errors': 0, 'warnings': 0, 'messagesProcessed': 1, 'messagesAccepted': 1, 'messagesInvalid': 0}}).encode()
        self.gateway.calls.clear()
        self.assertEqual((await self.run_flow())[0], 'succeeded')
        self.assertFalse(any(method == 'POST' for method, path in self.gateway.calls))

    def test_unicode_evidence_stays_under_serialized_vault_budget(self):
        issue = {'severity': 'ERROR', 'code': 'BAD', 'message': '\U0001f642' * 1000}
        processed = FeedResult('f', tuple(ItemOutcome(i, '\U0001f642' * 255, 'invalid', 'correct_before_retry', (issue,) * 10)
                                          for i in range(1, 26)), {}, (issue,) * 100)
        saved = _bounded_report(processed)
        self.assertLessEqual(len(json.dumps(saved).encode()), 8500)
        self.assertEqual(len(saved['outcomes']), 25)
        self.assertTrue(saved['report_evidence_truncated'])
