import gzip
import json
import unittest
from dataclasses import replace

import httpx

from seller_backend.bulk_ops import (
    BulkFeeds, BoundedFeedStorage, FeedError, FeedStatus, operation_descriptor, parse_processing_report,
)
from seller_backend.errors import Blocked, UncertainWrite


URL = 'https://feed-bucket.s3.us-east-1.amazonaws.com/doc?X-Amz-Signature=signed'


class BytesStream(httpx.AsyncByteStream):
    def __init__(self, value):
        self.value = value

    async def __aiter__(self):
        for offset in range(0, len(self.value), 7):
            yield self.value[offset:offset + 7]


class Store:
    company = 'company-a'
    active = True

    def identity(self, subject):
        return {'company': self.company}

    def connections(self, subject):
        return [{'provider': 'seller', 'region': 'NA', 'external_id': 'SELLER', 'active': self.active}]


class Gateway:
    def __init__(self):
        self.store = Store()
        self.calls = []
        self.replies = []

    async def ensure_market(self, subject, region, market):
        if market != 'US':
            raise Blocked('marketplace_not_participating')

    async def request(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if kwargs.get('before_send'):
            kwargs['before_send']()
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


async def eligible(subject, region, market, messages):
    return True


def schema(message, market):
    return True


def item(mid=1, sku='SKU'):
    return {'messageId': mid, 'sku': sku, 'operationType': 'PATCH', 'productType': 'PRODUCT',
            'patches': [{'op': 'replace', 'path': '/attributes/item_name',
                         'value': [{'value': 'New', 'marketplace_id': 'US'}]}]}


def report(issues=None, accepted=2, invalid=0):
    issues = issues or []
    return {'header': {'sellerId': 'SELLER', 'version': '2.0', 'feedId': 'feed-1'},
            'issues': issues, 'summary': {'errors': sum(x['severity'] == 'ERROR' for x in issues),
            'warnings': sum(x['severity'] == 'WARNING' for x in issues), 'messagesProcessed': 2,
            'messagesAccepted': accepted, 'messagesInvalid': invalid}}


class BulkTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.gateway = Gateway()
        self.http = []
        self.download = b''

        def handler(request):
            self.http.append(request)
            return httpx.Response(200, stream=BytesStream(self.download if request.method == 'GET' else b''))

        self.storage = BoundedFeedStorage(transport=httpx.MockTransport(handler))
        self.api = BulkFeeds(self.gateway, self.storage, eligibility=eligible, validate_item=schema)

    async def prepare(self):
        return await self.api.prepare('alice', 'NA', 'US', [item(), item(2, 'SKU2')])

    async def test_full_staged_flow_never_claims_listing_success(self):
        prepared = await self.prepare()
        self.gateway.replies = [
            {'feedDocumentId': 'doc-1', 'url': URL}, {'feedId': 'feed-1'},
            {'feedId': 'feed-1', 'feedType': 'JSON_LISTINGS_FEED', 'marketplaceIds': ['US'],
             'processingStatus': 'DONE', 'resultFeedDocumentId': 'result-1'},
            {'feedDocumentId': 'result-1', 'url': URL, 'compressionAlgorithm': 'GZIP'}]
        document = await self.api.create_document('alice', prepared)
        uploaded = await self.api.upload('alice', prepared, document)
        submission = await self.api.submit('alice', prepared, uploaded)
        self.assertEqual(submission.state, 'submission_accepted')
        status = await self.api.get_status('alice', prepared, submission)
        self.download = gzip.compress(json.dumps(report()).encode())
        result = await self.api.get_result('alice', prepared, submission, status)
        self.assertEqual([o.state for o in result.outcomes], ['accepted', 'accepted'])
        self.assertEqual([o.next_action for o in result.outcomes], ['verify_listing', 'verify_listing'])
        self.assertFalse(result.listings_verified)
        self.assertEqual(self.gateway.calls[0][0][3:], ('POST', '/feeds/2021-06-30/documents'))
        self.assertEqual(self.gateway.calls[1][1]['body'], {'feedType': 'JSON_LISTINGS_FEED',
            'marketplaceIds': ['US'], 'inputFeedDocumentId': 'doc-1'})
        self.assertEqual(self.http[0].content, prepared.content)
        self.assertEqual(self.http[0].headers['content-type'], 'application/json; charset=UTF-8')
        for request in self.http:
            self.assertNotIn('x-amz-access-token', request.headers)
            self.assertNotIn('authorization', request.headers)

    async def test_validation_rejects_duplicate_ids_skus_cross_market_and_nonfinite(self):
        bad = [
            [item(), item()], [item(), item(2)], [item(True)],
            [dict(item(), sellerId='other')], [dict(item(), messageId=2147483648)],
            [dict(item(), patches=[{'op': 'replace', 'path': '/attributes/x',
                                  'value': [{'marketplace_id': 'OTHER'}]}])],
            [dict(item(), patches=[{'op': 'replace', 'path': '/attributes/x',
                                  'value': [{'value': float('nan')}]}])],
            [dict(item(), patches=[{'op': 'merge', 'path': '/attributes/x', 'value': []}])],
        ]
        for messages in bad:
            with self.subTest(messages=messages), self.assertRaises((ValueError, FeedError)):
                await self.api.prepare('alice', 'NA', 'US', messages)
        self.assertEqual(self.gateway.calls, [])

    async def test_fail_closed_eligibility_and_schema(self):
        for eligibility, validator in [(None, schema), (eligible, None),
                                       (eligible, lambda *args: False)]:
            api = BulkFeeds(self.gateway, self.storage, eligibility=eligibility, validate_item=validator)
            with self.assertRaises(Blocked):
                await api.prepare('alice', 'NA', 'US', [item()])

    async def test_supported_operation_envelopes_and_limits(self):
        for operation in ('UPDATE', 'PARTIAL_UPDATE'):
            message = {'messageId': 1, 'sku': 'SKU', 'operationType': operation,
                       'productType': 'PRODUCT', 'attributes': {'item_name': [{'value': 'Name'}]}}
            result = await self.api.prepare('alice', 'NA', 'US', [message])
            self.assertEqual(json.loads(result.content)['messages'][0]['operationType'], operation)
        await self.api.prepare('alice', 'NA', 'US', [{'messageId': 1, 'sku': 'SKU', 'operationType': 'DELETE'}])
        for messages in ([], [item()] * 25001,
                         [{'messageId': 1, 'sku': 'SKU', 'operationType': 'DELETE', 'attributes': {}}]):
            with self.assertRaises(FeedError):
                await self.api.prepare('alice', 'NA', 'US', messages)
        with self.assertRaises(FeedError):
            await self.api.prepare('alice', 'CN', 'US', [item()])
        with self.assertRaises(Blocked):
            await self.api.prepare('alice', 'NA', 'OTHER', [item()])

    async def test_mutable_input_does_not_change_prepared_content(self):
        message = item()
        prepared = await self.api.prepare('alice', 'NA', 'US', [message])
        message['patches'][0]['value'][0]['value'] = 'CHANGED'
        self.assertEqual(json.loads(prepared.content)['messages'][0]['patches'][0]['value'][0]['value'], 'New')

    async def test_status_is_bound_to_region_marketplace_and_feed(self):
        prepared = await self.prepare()
        self.gateway.replies = [{'feedDocumentId': 'doc-1', 'url': URL}, {'feedId': 'feed-1'}]
        document = await self.api.create_document('alice', prepared)
        submission = await self.api.submit('alice', prepared, await self.api.upload('alice', prepared, document))
        self.gateway.replies = [{'feedId': 'feed-1', 'feedType': 'JSON_LISTINGS_FEED',
                                 'marketplaceIds': ['OTHER'], 'processingStatus': 'DONE'}]
        with self.assertRaises(FeedError):
            await self.api.get_status('alice', prepared, submission)
        with self.assertRaises(FeedError):
            await self.api.get_result('alice', prepared, submission, FeedStatus('feed-1', 'IN_PROGRESS', None))
        result = await self.api.get_result('alice', prepared, submission, FeedStatus('feed-1', 'FATAL', None))
        self.assertEqual([x.state for x in result.outcomes], ['unknown', 'unknown'])

    def test_operation_descriptor_is_an_exact_allowlist(self):
        self.assertEqual(operation_descriptor('POST', '/feeds/2021-06-30/documents'),
                         {'operation': 'create_feed_document', 'rate': .5, 'burst': 15, 'read_only': False})
        self.assertEqual(operation_descriptor('GET', '/feeds/2021-06-30/documents/x')['rate'], .0222)
        for method, path in [('DELETE', '/feeds/2021-06-30/feeds/x'),
                             ('GET', '/feeds/2021-06-30/feeds/x/y'),
                             ('POST', '/feeds/2021-06-30/feeds/x'),
                             ('GET', '/feeds/2020-01-01/feeds/x')]:
            self.assertIsNone(operation_descriptor(method, path))

    async def test_revalidates_company_connection_digest_and_upload_binding(self):
        prepared = await self.prepare()
        self.gateway.store.company = 'other'
        with self.assertRaises(Blocked):
            await self.api.create_document('alice', prepared)
        self.gateway.store.company = 'company-a'
        self.gateway.store.active = False
        with self.assertRaises(Blocked):
            await self.api.create_document('alice', prepared)
        self.gateway.store.active = True
        with self.assertRaises(FeedError):
            await self.api.create_document('alice', replace(prepared, content=b'{}'))
        self.gateway.replies = [{'feedDocumentId': 'doc-1', 'url': URL}]
        document = await self.api.create_document('alice', prepared)
        with self.assertRaises(FeedError):
            await self.api.submit('alice', prepared, document)

    async def test_uncertain_submission_is_never_retried(self):
        prepared = await self.prepare()
        self.gateway.replies = [{'feedDocumentId': 'doc-1', 'url': URL}, UncertainWrite('ambiguous')]
        document = await self.api.create_document('alice', prepared)
        uploaded = await self.api.upload('alice', prepared, document)
        with self.assertRaises(UncertainWrite):
            await self.api.submit('alice', prepared, uploaded)
        self.assertEqual(len(self.gateway.calls), 2)

    async def test_mutation_hook_and_malformed_acceptance(self):
        prepared = await self.prepare()
        def blocked():
            raise Blocked('paused')
        self.gateway.replies = [{'feedDocumentId': 'doc-1', 'url': URL}]
        with self.assertRaises(Blocked):
            await self.api.create_document('alice', prepared, before_send=blocked)
        self.gateway.replies = [{}]
        with self.assertRaises(UncertainWrite):
            await self.api.create_document('alice', prepared)

    async def test_report_partial_and_inconsistent_outcomes(self):
        prepared = await self.prepare()
        issue = {'messageId': 2, 'sku': 'SKU2', 'severity': 'ERROR', 'code': 'INVALID', 'message': 'Fix value'}
        result = parse_processing_report(json.dumps(report([issue], 1, 1)).encode(), prepared, 'feed-1')
        self.assertEqual([(o.state, o.next_action) for o in result.outcomes],
                         [('accepted', 'verify_listing'), ('invalid', 'correct_before_retry')])
        self.assertEqual(result.retry_manifest, (2,))
        inconsistent = report([issue], 0, 2)
        result = parse_processing_report(json.dumps(inconsistent).encode(), prepared, 'feed-1')
        self.assertEqual(result.outcomes[0].state, 'unknown')
        self.assertEqual(result.outcomes[0].next_action, 'reconcile')
        self.assertEqual(result.retry_manifest, (2,))

    async def test_report_rejects_foreign_or_mismapped_data(self):
        prepared = await self.prepare()
        bad = [report([{'messageId': 99, 'severity': 'ERROR', 'message': 'x'}]),
               report([{'messageId': 1, 'sku': 'SKU2', 'severity': 'ERROR', 'message': 'x'}])]
        wrong = report(); wrong['header']['sellerId'] = 'FOREIGN'; bad.append(wrong)
        wrong = report(); wrong['summary']['messagesAccepted'] = True; bad.append(wrong)
        for payload in bad:
            with self.assertRaises(FeedError):
                parse_processing_report(json.dumps(payload).encode(), prepared, 'feed-1')
        with self.assertRaises(FeedError):
            parse_processing_report(b'{"header":{},"header":{}}', prepared, 'feed-1')

    async def test_fatal_never_infers_accepted(self):
        prepared = await self.prepare()
        result = parse_processing_report(json.dumps(report()).encode(), prepared, 'feed-1', fatal=True)
        self.assertEqual([o.state for o in result.outcomes], ['unknown', 'unknown'])

    async def test_global_error_never_infers_message_acceptance(self):
        prepared = await self.prepare()
        result = parse_processing_report(json.dumps(report([
            {'severity': 'ERROR', 'message': 'Feed format error'}])).encode(), prepared, 'feed-1')
        self.assertEqual([o.state for o in result.outcomes], ['unknown', 'unknown'])
        self.assertEqual(result.retry_manifest, ())


class StorageTests(unittest.IsolatedAsyncioTestCase):
    async def test_actual_stream_content_encoding_and_upload_bounds(self):
        payload = gzip.compress(b'{"ok":true}')
        seen = []
        def handle(request):
            seen.append(request)
            return httpx.Response(200, headers={'Content-Encoding': 'gzip'}, stream=BytesStream(payload))
        storage = BoundedFeedStorage(transport=httpx.MockTransport(handle), max_upload_bytes=3)
        self.assertEqual(await storage.download(URL, compression='GZIP'), b'{"ok":true}')
        self.assertEqual(seen[0].headers['Accept-Encoding'], 'identity')
        with self.assertRaises(FeedError):
            await storage.download(URL)
        with self.assertRaises(FeedError):
            await storage.upload(URL, b'long')
        self.assertEqual(len(seen), 2)

    async def test_dangerous_urls_never_reach_transport(self):
        seen = []
        storage = BoundedFeedStorage(transport=httpx.MockTransport(lambda r: seen.append(r)))
        bad = ['http://feed-bucket.s3.amazonaws.com/x?X-Amz-Signature=x',
               'https://evil.com/x?X-Amz-Signature=x', 'https://127.0.0.1/x',
               'https://s3.amazonaws.com.evil.com/x?X-Amz-Signature=x',
               'https://user:pass@s3.amazonaws.com/x?X-Amz-Signature=x',
               'https://s3.amazonaws.com:444/x?X-Amz-Signature=x',
               'https://s3.amazonaws.com/x', 'https://s3.amazonaws.com/x?X-Amz-Signature=x#fragment']
        for url in bad:
            with self.assertRaises(FeedError):
                await storage.download(url)
        self.assertEqual(seen, [])

    async def test_redirect_limits_gzip_bomb_and_sanitized_errors(self):
        for status, body, compression in [(302, b'', None), (200, b'x' * 33, None),
                                           (200, gzip.compress(b'x' * 1000), 'GZIP'),
                                           (200, b'invalid', 'GZIP')]:
            storage = BoundedFeedStorage(max_wire_bytes=32, max_decoded_bytes=64,
                transport=httpx.MockTransport(lambda r: httpx.Response(status, stream=BytesStream(body))))
            with self.assertRaises(FeedError) as caught:
                await storage.download(URL, compression=compression)
            self.assertNotIn('signed', str(caught.exception))
        storage = BoundedFeedStorage(transport=httpx.MockTransport(
            lambda r: (_ for _ in ()).throw(httpx.ReadTimeout(URL, request=r))))
        with self.assertRaises(FeedError) as caught:
            await storage.download(URL)
        self.assertNotIn('signed', str(caught.exception))


if __name__ == '__main__':
    unittest.main()
