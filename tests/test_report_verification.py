"""Report-only inspection cannot mutate or falsely reconcile legacy jobs."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from cryptography.fernet import Fernet
from sqlalchemy import delete, event, insert, select, update

from seller_backend.report_verification import CREATE, GROUP, inspect_report_job
from seller_backend.store import (Store, audit, connections, identities, job_events,
                                  jobs, operation_state, outbox, runtime, seller_marketplaces)


class ReportVerificationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'reports.db'), Fernet.generate_key())
        self.addCleanup(self.store.engine.dispose)
        self.store.initialize()
        self.store.provision('alice', 'a')
        self.store.provision('colleague', 'a')
        self.store.provision('bob', 'b')
        self.store.connect('alice', 'seller', 'NA', 'SELLERA', 'test-refresh')
        self.store.connect('bob', 'seller', 'NA', 'SELLERB', 'test-refresh-b')
        with self.store.engine.begin() as db:
            db.execute(insert(seller_marketplaces), [
                dict(company='a', region='NA', marketplace_id='US', seller_id='SELLERA'),
                dict(company='a', region='NA', marketplace_id='CA', seller_id='SELLERA')])
        self.payload = {'group': GROUP, 'operation': CREATE, 'region': 'NA',
                        'body': {'reportType': 'GET_TEST_REPORT', 'marketplaceIds': ['US', 'CA']}}
        self.state = {'submission_state': 'accepted', 'receipt': {'reportId': 'report-1'}}
        self.job_id = self.make_job()
        self.report = {'reportId': 'report-1', 'reportType': 'GET_TEST_REPORT',
                       'marketplaceIds': ['CA', 'US'], 'processingStatus': 'DONE',
                       'reportDocumentId': 'amzn1.spdoc.document-1',
                       'createdTime': '2026-11-01T00:00:00Z',
                       'url': 'https://secret.invalid/document?token=do-not-return',
                       'unexpected': {'private': 'must-not-leak'}}
        self.calls = []
        self.error = None
        self.during_read = None

    def make_job(self, kind='family_operation', payload=None, subject='alice', state=None):
        ident = self.store.enqueue(subject, kind, payload or self.payload,
                                   'request-' + str(len(self.store.jobs(subject))))
        self.save_state(ident, self.state if state is None else state)
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == ident).values(status='needs_reconciliation'))
        return ident

    def save_state(self, ident, state):
        secret = self.store.cipher.encrypt(json.dumps(state).encode()).decode()
        with self.store.engine.begin() as db:
            db.execute(delete(operation_state).where(operation_state.c.job_id == ident))
            db.execute(insert(operation_state).values(job_id=ident, secret=secret))

    async def request(self, actor, provider, region, method, path, **kwargs):
        self.assertEqual((provider, region, method), ('seller', 'NA', 'GET'))
        self.assertEqual(path, '/reports/2021-06-30/reports/report-1')
        self.assertEqual(set(kwargs), {'seller_id'})
        self.calls.append((actor, kwargs['seller_id']))
        if self.during_read:
            self.during_read()
        if self.error:
            raise self.error
        return copy.deepcopy(self.report)

    async def inspect(self, subject='alice', ident=None):
        return await inspect_report_job(self.store, self, subject, ident or self.job_id)

    def snapshot(self):
        with self.store.engine.connect() as db:
            return {t.name: [dict(x) for x in db.execute(select(t)).mappings()]
                    for t in (jobs, runtime, operation_state, outbox, job_events, audit,
                              identities, connections, seller_marketplaces)}

    async def test_done_is_current_seller_observation_not_historical_job_success(self):
        before = self.snapshot()
        result = await self.inspect('colleague')
        self.assertEqual(result['verification_state'], 'completed_observed')
        self.assertTrue(result['provider_generation_complete'])
        self.assertFalse(result['job_completion_verified'])
        self.assertFalse(result['contents_verified'])
        self.assertFalse(result['job_status_changed'])
        self.assertEqual(result['job_status'], 'needs_reconciliation')
        self.assertEqual(result['historical_seller_binding'], 'unavailable_in_legacy_checkpoint')
        self.assertEqual(result['observed_seller_id'], 'SELLERA')
        self.assertEqual(self.calls, [('alice', 'SELLERA')])
        self.assertEqual(before, self.snapshot())
        self.assertNotIn('must-not-leak', json.dumps(result))
        self.assertNotIn('https:', json.dumps(result))

    async def test_only_selects_in_new_code_and_no_state_change_for_all_statuses(self):
        for status, expected in [('IN_QUEUE', 'pending_observed'), ('IN_PROGRESS', 'pending_observed'),
                                 ('FATAL', 'failed_observed'), ('CANCELLED', 'cancelled_observed'),
                                 ('DONE', 'completed_observed')]:
            with self.subTest(status=status):
                self.report['processingStatus'] = status
                before = self.snapshot()
                statements = []
                def capture(conn, cursor, statement, parameters, context, executemany):
                    statements.append(statement.lstrip().split(None, 1)[0].upper())
                event.listen(self.store.engine, 'before_cursor_execute', capture)
                try:
                    result = await self.inspect()
                finally:
                    event.remove(self.store.engine, 'before_cursor_execute', capture)
                self.assertEqual(set(statements), {'SELECT'})
                self.assertEqual(result['verification_state'], expected)
                self.assertEqual(result['provider_generation_complete'], status == 'DONE')
                self.assertFalse(result['job_completion_verified'])
                self.assertEqual(before, self.snapshot())

    async def test_nonreports_and_listing_jobs_never_reach_provider(self):
        for kind, group, operation in [('listing_patch', GROUP, CREATE),
                                       ('create_report', GROUP, CREATE),
                                       ('family_operation', 'seller_api_listings_items', CREATE),
                                       ('family_operation', GROUP, 'DELETE /reports/2021-06-30/reports/{reportId}'),
                                       ('family_operation', GROUP, 'POST /reports/2020-01-01/reports')]:
            payload = {**self.payload, 'group': group, 'operation': operation}
            ident = self.make_job(kind, payload)
            before = self.snapshot()
            result = await self.inspect(ident=ident)
            self.assertEqual(result['code'], 'not_a_report_request_job')
            self.assertEqual(before, self.snapshot())
        self.assertEqual(self.calls, [])

    async def test_company_scope_and_unknown_ids_fail_without_disclosure(self):
        for subject, ident, error in [('bob', self.job_id, LookupError),
                                      ('unknown', self.job_id, PermissionError),
                                      ('alice', '0' * 32, LookupError),
                                      ('alice', '../report-1', ValueError)]:
            with self.subTest(subject=subject), self.assertRaises(error):
                await inspect_report_job(self.store, self, subject, ident)
        self.assertEqual(self.calls, [])

    async def test_bad_checkpoint_never_guesses_report_id(self):
        for state in [{}, [], {'submission_state': 'uncertain', 'receipt': {'reportId': 'report-1'}},
                      {'submission_state': 'accepted', 'receipt': {'receipt_omitted': True}},
                      {'submission_state': 'accepted', 'receipt': {'reportId': '../other'}},
                      {'submission_state': 'accepted', 'receipt': {'reportId': ['report-1']}}]:
            self.save_state(self.job_id, state)
            self.assertEqual((await self.inspect())['verification_state'], 'unverifiable')
        with self.store.engine.begin() as db:
            db.execute(update(operation_state).values(secret='not-a-ciphertext'))
        self.assertEqual((await self.inspect())['code'], 'durable_report_evidence_unavailable')
        self.assertEqual(self.calls, [])

    async def test_malformed_original_payload_fails_before_provider_read(self):
        for payload in ['not-json', '[]', json.dumps({**self.payload, 'region': 'UNKNOWN'}),
                        json.dumps({**self.payload, 'body': []}),
                        json.dumps({**self.payload, 'body': {**self.payload['body'], 'reportType': None}}),
                        json.dumps({**self.payload, 'body': {**self.payload['body'], 'dataStartTime': '2026-11-01'}})]:
            with self.store.engine.begin() as db:
                db.execute(update(jobs).where(jobs.c.id == self.job_id).values(payload=payload))
            self.assertEqual((await self.inspect())['code'], 'durable_report_evidence_invalid')
        self.assertEqual(self.calls, [])

    async def test_active_or_nonquarantined_jobs_never_reach_provider(self):
        for fields in [{'status': 'queued'}, {'status': 'succeeded'}, {'lease': 'lease'},
                       {'lease_until': 0}]:
            with self.store.engine.begin() as db:
                db.execute(update(jobs).where(jobs.c.id == self.job_id)
                           .values(status='needs_reconciliation', lease=None, lease_until=None))
                db.execute(update(jobs).where(jobs.c.id == self.job_id).values(**fields))
            self.assertEqual((await self.inspect())['code'], 'report_job_not_quarantined_or_has_lease')
        self.assertEqual(self.calls, [])

    async def test_missing_or_moved_runtime_actor_fails_closed(self):
        with self.store.engine.begin() as db:
            db.execute(update(runtime).where(runtime.c.job_id == self.job_id).values(subject='bob'))
        self.assertEqual((await self.inspect())['code'], 'persisted_actor_unavailable')
        with self.store.engine.begin() as db:
            db.execute(delete(runtime).where(runtime.c.job_id == self.job_id))
        self.assertEqual((await self.inspect())['code'], 'persisted_actor_unavailable')
        self.assertEqual(self.calls, [])

    async def test_missing_conflicting_or_inactive_seller_binding_fails_closed(self):
        with self.store.engine.begin() as db:
            db.execute(update(seller_marketplaces).where(seller_marketplaces.c.marketplace_id == 'CA')
                       .values(seller_id='OTHER'))
        self.assertEqual((await self.inspect())['code'], 'current_seller_binding_unavailable')
        with self.store.engine.begin() as db:
            db.execute(delete(seller_marketplaces).where(seller_marketplaces.c.marketplace_id == 'CA'))
        self.assertEqual((await self.inspect())['code'], 'current_seller_binding_unavailable')
        with self.store.engine.begin() as db:
            db.execute(insert(seller_marketplaces).values(company='a', region='NA', marketplace_id='CA', seller_id='SELLERA'))
            db.execute(update(connections).where(connections.c.company == 'a').values(active=False))
        self.assertEqual((await self.inspect())['code'], 'current_seller_connection_unavailable')
        self.assertEqual(self.calls, [])

    async def test_replacement_seller_cannot_verify_historical_job_even_with_same_report_id(self):
        self.store.connect('alice', 'seller', 'NA', 'REPLACEMENT', 'replacement-test-refresh')
        with self.store.engine.begin() as db:
            db.execute(update(seller_marketplaces).where(seller_marketplaces.c.company == 'a').values(seller_id='REPLACEMENT'))
        result = await self.inspect()
        self.assertTrue(result['provider_generation_complete'])
        self.assertFalse(result['job_completion_verified'])
        self.assertEqual(result['observed_seller_id'], 'REPLACEMENT')
        self.assertEqual(self.calls, [('alice', 'REPLACEMENT')])

    async def test_mismatched_or_missing_metadata_never_indicates_completion(self):
        original = copy.deepcopy(self.report)
        for key, value in [('reportId', 'different'), ('reportType', 'OTHER'),
                           ('marketplaceIds', ['US']), ('marketplaceIds', ['US', 'CA', 'MX']),
                           ('marketplaceIds', None), ('processingStatus', 'UNKNOWN'),
                           ('processingStatus', []), ('reportDocumentId', None),
                           ('reportDocumentId', 'https://bearer.invalid')]:
            self.report = {**original, key: value}
            result = await self.inspect()
            self.assertEqual(result['verification_state'], 'unverifiable')
            self.assertFalse(result['provider_generation_complete'])
        self.report = None
        self.assertEqual((await self.inspect())['verification_state'], 'unverifiable')

    async def test_explicit_request_dates_require_matching_instants(self):
        payload = copy.deepcopy(self.payload)
        payload['body']['dataStartTime'] = '2026-11-01T01:00:00+01:00'
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == self.job_id).values(payload=json.dumps(payload)))
        self.assertEqual((await self.inspect())['verification_state'], 'unverifiable')
        self.report['dataStartTime'] = '2026-11-01T00:00:00Z'
        self.assertTrue((await self.inspect())['provider_generation_complete'])
        self.report['dataStartTime'] = '2026-11-02T00:00:00Z'
        self.assertFalse((await self.inspect())['provider_generation_complete'])

    async def test_provider_failure_sanitized_without_changes_or_resubmission(self):
        self.error = RuntimeError('private token and URL must not leak')
        before = self.snapshot()
        result = await self.inspect()
        self.assertEqual(result['code'], 'provider_report_read_unavailable')
        self.assertNotIn('private token', json.dumps(result))
        self.assertEqual(before, self.snapshot())
        self.assertEqual(len(self.calls), 1)

    async def test_actor_revocation_during_read_invalidates_observation(self):
        def revoke():
            with self.store.engine.begin() as db:
                db.execute(update(identities).where(identities.c.subject == 'alice').values(company='b'))
        self.during_read = revoke
        result = await self.inspect('colleague')
        self.assertFalse(result['provider_generation_complete'])
        self.assertEqual(result['code'], 'report_evidence_changed_during_read')

    async def test_caller_moved_during_read_does_not_disclose_result(self):
        def revoke():
            with self.store.engine.begin() as db:
                db.execute(update(identities).where(identities.c.subject == 'colleague').values(company='b'))
        self.during_read = revoke
        with self.assertRaises(LookupError):
            await self.inspect('colleague')

    async def test_durable_receipt_change_during_read_invalidates_observation(self):
        self.during_read = lambda: self.save_state(self.job_id, {**self.state, 'receipt': {'reportId': 'other'}})
        self.assertEqual((await self.inspect())['code'], 'report_evidence_changed_during_read')

    async def test_seller_map_change_during_read_invalidates_observation(self):
        def replace():
            with self.store.engine.begin() as db:
                db.execute(update(seller_marketplaces).where(seller_marketplaces.c.company == 'a')
                           .values(seller_id='REPLACEMENT'))
        self.during_read = replace
        self.assertEqual((await self.inspect())['code'], 'report_evidence_changed_during_read')

    async def test_connection_revoked_during_read_invalidates_observation(self):
        def revoke():
            with self.store.engine.begin() as db:
                db.execute(update(connections).where(connections.c.company == 'a').values(active=False))
        self.during_read = revoke
        self.assertEqual((await self.inspect())['code'], 'report_evidence_changed_during_read')

    async def test_job_status_response_is_fresh_after_concurrent_change_or_provider_failure(self):
        def finish():
            with self.store.engine.begin() as db:
                db.execute(update(jobs).where(jobs.c.id == self.job_id).values(status='blocked'))
        self.during_read = finish
        result = await self.inspect()
        self.assertEqual(result['job_status'], 'blocked')
        self.assertEqual(result['code'], 'report_evidence_changed_during_read')
        with self.store.engine.begin() as db:
            db.execute(update(jobs).where(jobs.c.id == self.job_id).values(status='needs_reconciliation'))
        self.error = RuntimeError('provider unavailable')
        result = await self.inspect()
        self.assertEqual(result['job_status'], 'blocked')
        self.assertEqual(result['code'], 'provider_report_read_unavailable')

    async def test_real_gateway_pins_seller_and_only_fetches_report_metadata(self):
        import httpx
        from seller_backend.app import Config
        from seller_backend.gateway import Gateway
        # A second regional account makes an implicit default unsafe.
        self.store.connect('alice', 'seller', 'NA', 'ANOTHER', 'must-not-use-refresh')
        requests = []
        def transport(request):
            requests.append(request)
            if request.url.path == '/auth/o2/token':
                self.assertEqual(request.method, 'POST')
                self.assertIn('refresh_token=test-refresh', request.content.decode())
                self.assertNotIn('must-not-use', request.content.decode())
                return httpx.Response(200, json={'access_token': 'selected-seller-access', 'expires_in': 3600})
            self.assertEqual(request.method, 'GET')
            self.assertEqual(request.url.host, 'sellingpartnerapi-na.amazon.com')
            self.assertEqual(request.url.path, '/reports/2021-06-30/reports/report-1')
            self.assertEqual(request.headers['x-amz-access-token'], 'selected-seller-access')
            return httpx.Response(200, json=self.report)
        config = Config('http://localhost', 'https://issuer.invalid', 'http://localhost/mcp',
                        'https://issuer.invalid/jwks', seller_id='test-client', seller_secret='test-secret')
        gateway = Gateway(self.store, config, httpx.MockTransport(transport))
        before = self.snapshot()
        result = await inspect_report_job(self.store, gateway, 'alice', self.job_id)
        self.assertTrue(result['provider_generation_complete'])
        self.assertEqual(before, self.snapshot())
        business = [(r.method, r.url.path) for r in requests if r.url.path != '/auth/o2/token']
        self.assertEqual(business, [('GET', '/reports/2021-06-30/reports/report-1')])

    async def test_mcp_discovery_exposes_only_job_id_and_read_only_boundary(self):
        from mcp.server.fastmcp import FastMCP
        from seller_backend.report_verification import register_report_verification_tool
        mcp = FastMCP('Report verification tests')
        register_report_verification_tool(lambda **kw: mcp.tool(**kw), lambda: 'alice', self.store, self)
        tools = await mcp.list_tools()
        self.assertEqual([x.name for x in tools], ['verify_report_job'])
        self.assertEqual(set(tools[0].inputSchema['properties']), {'job_id'})
        self.assertEqual(tools[0].inputSchema['required'], ['job_id'])
        self.assertIn('never submits/cancels', tools[0].description)
        self.assertTrue(tools[0].annotations.readOnlyHint)
        self.assertFalse(tools[0].annotations.destructiveHint)
        before = self.snapshot()
        result = await mcp.call_tool('verify_report_job', {'job_id': self.job_id})
        self.assertIn('completed_observed', str(result))
        self.assertEqual(before, self.snapshot())
