import copy
import unittest
from types import SimpleNamespace

from seller_backend.errors import Blocked, Rejected, Retryable, UncertainWrite
from seller_backend.family_workflow import run_family


class MemoryStore:
    def __init__(self):
        self.state = {}
        self.events = []
        self.revoked = False

    def saga(self, job):
        return copy.deepcopy(self.state)

    def checkpoint(self, job, state):
        self.state = copy.deepcopy(state)

    def guard(self, job):
        if self.revoked:
            raise Blocked('revoked')

    def evidence(self, job, event, result):
        self.events.append((event, copy.deepcopy(result)))


class FamilyService:
    def __init__(self, store):
        self.store = store
        self.sends = 0
        self.error = None
        self.response = {'requestId': 'receipt-1'}
        self.revoke_before_send = False

    async def execute(self, subject, payload, before_send=None):
        if self.revoke_before_send:
            self.store.revoked = True
        before_send()
        assert self.store.state['submission_state'] == 'submitting'
        self.sends += 1
        if self.error:
            raise self.error
        return self.response


class FamilyWorkflowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.service = FamilyService(self.store)
        self.gateway = SimpleNamespace(families=self.service)
        self.job = {'payload': {'operation': 'POST /resources', 'group': 'example',
                                'region': 'NA', 'body': {}},
                    'runtime': {'subject': 'operator', 'phase': 'execute'}}
        self.marked = 0

    def mark(self):
        self.marked += 1

    async def run_job(self):
        return await run_family(self.store, self.gateway, self.job, self.mark)

    async def test_receipt_is_unverified_and_not_replayed(self):
        status, result, delay, phase = await self.run_job()
        self.assertEqual(status, 'needs_reconciliation')
        self.assertFalse(result['verified'])
        self.assertEqual(result['receipt'], {'requestId': 'receipt-1'})
        self.assertEqual((delay, phase), (0, None))
        self.assertEqual((await self.run_job())[1], result)
        self.assertEqual(self.service.sends, 1)
        self.assertEqual(self.marked, 1)
        self.assertEqual(len(self.store.events), 1)

    async def test_durable_intent_blocks_crash_replay(self):
        self.store.state = {'submission_state': 'submitting'}
        self.assertEqual((await self.run_job())[0], 'needs_reconciliation')
        self.assertEqual(self.service.sends, 0)

    async def test_unknown_transport_failure_never_replays(self):
        self.service.error = RuntimeError('transport disconnected')
        with self.assertRaises(UncertainWrite):
            await self.run_job()
        self.assertEqual(self.store.state['submission_state'], 'uncertain')
        await self.run_job()
        self.assertEqual(self.service.sends, 1)

    async def test_definite_rate_limit_can_retry(self):
        self.service.error = Retryable('rate_limited', 5)
        with self.assertRaises(Retryable):
            await self.run_job()
        self.assertEqual(self.store.state['submission_state'], 'not_submitted')
        self.service.error = None
        await self.run_job()
        self.assertEqual(self.service.sends, 2)

    async def test_policy_revocation_at_send_prevents_mutation(self):
        self.service.revoke_before_send = True
        with self.assertRaises(Blocked):
            await self.run_job()
        self.assertEqual(self.service.sends, 0)
        self.assertEqual(self.marked, 0)

    async def test_reconciliation_without_checkpoint_never_sends(self):
        self.job['runtime']['phase'] = 'reconcile'
        self.assertEqual((await self.run_job())[0], 'needs_reconciliation')
        self.assertEqual(self.service.sends, 0)

    async def test_read_operations_cannot_be_mutation_jobs(self):
        self.job['payload']['operation'] = 'GET /resources'
        with self.assertRaises(Rejected):
            await self.run_job()
        self.assertEqual(self.service.sends, 0)

    async def test_large_receipts_are_bounded(self):
        self.service.response = {'value': 'x' * 20000}
        result = (await self.run_job())[1]
        self.assertTrue(result['receipt']['receipt_omitted'])
        self.assertNotIn('value', result['receipt'])


class FamilyReadbackTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.job = {'id': 'job-1', 'kind': 'family_operation', 'payload': {
            'group': 'example', 'operation': 'POST /resources', 'region': 'EU',
            'profile_id': 'profile-1', 'path_parameters': {'parent': 'parent-1'},
            'query': {'market': 'market-1'}, 'body': {'name': 'wanted'}}}
        self.store = MemoryStore()
        self.store.state = {'submission_state': 'accepted', 'receipt': {'id': 'item-1'}}
        self.store.get_job = lambda subject, jobid: copy.deepcopy(self.job)
        self.calls = []
        self.read_only = True
        self.bindings = {'id': 'response.id'}
        self.gateway = SimpleNamespace(families=self)

    def policy(self, group, operation):
        if operation.startswith('POST'):
            return {'readback': {'operation_key': 'GET /resources/{id}',
                                'path_bindings': self.bindings,
                                'query_bindings': {'market': 'query.market',
                                                   'include': {'literal': ['status']}}}}
        return {'read_only': self.read_only}

    async def execute(self, subject, payload, before_send=None):
        self.assertIsNone(before_send)
        self.calls.append(copy.deepcopy(payload))
        return {'status': 'CURRENT'}

    async def readback(self):
        from seller_backend.family_workflow import readback_family
        return await readback_family(self.store, self.gateway, 'operator', 'job-1')

    async def test_readback_is_scoped_observation_without_job_changes(self):
        original = copy.deepcopy(self.store.state)
        result = await self.readback()
        self.assertFalse(result['verified'])
        self.assertEqual(result['readback'], {'status': 'CURRENT'})
        self.assertEqual(self.calls[0]['path_parameters'], {'id': 'item-1'})
        self.assertEqual(self.calls[0]['query'], {'market': 'market-1', 'include': ['status']})
        self.assertEqual(self.calls[0]['region'], 'EU')
        self.assertEqual(self.calls[0]['profile_id'], 'profile-1')
        self.assertEqual(self.store.state, original)
        self.assertEqual(self.store.events, [])

    async def test_readback_refuses_mutating_target(self):
        self.read_only = False
        with self.assertRaises(Blocked):
            await self.readback()
        self.assertEqual(self.calls, [])

    async def test_missing_receipt_field_blocks_without_dispatch(self):
        self.store.state['receipt'] = {'receipt_omitted': True, 'sha256': 'digest'}
        with self.assertRaisesRegex(Blocked, 'binding_unavailable'):
            await self.readback()
        self.assertEqual(self.calls, [])

    async def test_original_path_body_and_array_bindings(self):
        self.job['payload']['body'] = {'items': [{'id': 'nested'}]}
        self.bindings = {'id': 'body.items.0.id', 'parent': 'path.parent'}
        await self.readback()
        self.assertEqual(self.calls[0]['path_parameters'], {'id': 'nested', 'parent': 'parent-1'})
