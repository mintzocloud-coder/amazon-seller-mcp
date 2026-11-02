"""Offline transport fixtures: bounded streams, write fences and safe failures."""
import asyncio
import json
import time
import unittest
import httpx
from seller_backend.amazon import Amazon
from seller_backend.errors import Retryable, Rejected, UncertainWrite, Blocked


class ChunkStream(httpx.AsyncByteStream):
    def __init__(self, chunks, *, delay=0, failure=None):
        self.chunks = chunks
        self.delay = delay
        self.failure = failure
        self.closed = False
        self.yielded = 0

    async def __aiter__(self):
        for chunk in self.chunks:
            if self.delay:
                await asyncio.sleep(self.delay)
            self.yielded += 1
            yield chunk
        if self.failure:
            raise self.failure

    async def aclose(self):
        self.closed = True


class TransportSafetyTests(unittest.IsolatedAsyncioTestCase):
    async def call_fixture(self, response, *, method='GET', read_only=False, **options):
        seen = []
        def handler(request):
            seen.append(request)
            if request.url.path == '/auth/o2/token':
                return httpx.Response(200, json={'access_token': 'access-secret', 'expires_in': 3600})
            return response
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
            api = Amazon(client, 'client-id', 'client-secret', **options)
            result = await api.call('seller', 'NA', 'refresh-secret', method, '/fixed', read_only=read_only)
        return result, seen

    async def test_bounded_multichunk_json_and_empty_success(self):
        stream = ChunkStream([b'{"pay', b'load":', b' [1,2]}'])
        result, seen = await self.call_fixture(httpx.Response(200, stream=stream), max_json_bytes=32)
        self.assertEqual(result, {'payload': [1, 2]})
        self.assertEqual(len(seen), 2)
        self.assertTrue(stream.closed)
        result, _ = await self.call_fixture(httpx.Response(204))
        self.assertEqual(result, {})

    async def test_json_limit_stops_without_consuming_rest(self):
        stream = ChunkStream([b'{"payload":', b'"' + b'x' * 50, b'never read'])
        with self.assertRaisesRegex(Retryable, '^amazon_invalid_read_response$'):
            await self.call_fixture(httpx.Response(200, stream=stream), max_json_bytes=32)
        self.assertEqual(stream.yielded, 2)
        self.assertTrue(stream.closed)

    async def test_successful_oversized_write_is_uncertain(self):
        with self.assertRaisesRegex(UncertainWrite, '^amazon_invalid_write_response$'):
            await self.call_fixture(httpx.Response(200, content=b' ' * 33), method='PATCH', max_json_bytes=32)

    async def test_redirects_never_followed_even_when_client_follows(self):
        for method, error in [('GET', Retryable), ('PATCH', UncertainWrite)]:
            seen = []
            def handler(request):
                seen.append(request)
                if request.url.path == '/auth/o2/token':
                    return httpx.Response(200, json={'access_token': 'access', 'expires_in': 3600})
                return httpx.Response(302, headers={'Location': 'https://attacker.example/steal'}, json={'status': 'ACCEPTED', 'secret': 'untrusted-secret'})
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
                with self.assertRaises(error) as ctx:
                    await Amazon(client, 'id', 'secret').call('seller', 'NA', 'refresh', method, '/fixed')
                self.assertNotIn('untrusted-secret', str(ctx.exception))
            self.assertEqual(len(seen), 2)
            self.assertFalse(any(r.url.host == 'attacker.example' for r in seen))

    async def test_strict_finite_json_read_and_write_classification(self):
        for content in [b'{"x":NaN}', b'{"x":Infinity}', b'{"x":-Infinity}', b'{"x":1e309}', b'{"x":-1e309}', b'{bad secret}', b'{"x":1,"x":2}', b'\xff']:
            for method, error in [('GET', Retryable), ('POST', UncertainWrite)]:
                with self.subTest(content=content, method=method), self.assertRaises(error) as ctx:
                    await self.call_fixture(httpx.Response(200, content=content), method=method)
                self.assertNotIn('secret', str(ctx.exception))
        result, _ = await self.call_fixture(httpx.Response(200, content=b'{"x":1.25e100}'))
        self.assertEqual(result['x'], 1.25e100)

    async def test_absolute_slow_stream_deadline_and_closure(self):
        for method, error in [('GET', Retryable), ('PATCH', UncertainWrite)]:
            stream = ChunkStream([b' '] * 100, delay=.005)
            started = time.monotonic()
            with self.assertRaises(error):
                await self.call_fixture(httpx.Response(200, stream=stream), method=method, deadline_seconds=.03)
            self.assertLess(time.monotonic() - started, 1)
            self.assertLess(stream.yielded, 100)
            self.assertTrue(stream.closed)

    async def test_midstream_network_failure_read_vs_write(self):
        for method, error in [('GET', Retryable), ('PUT', UncertainWrite)]:
            stream = ChunkStream([b'{'], failure=httpx.ReadError('provider-secret'))
            with self.assertRaises(error) as ctx:
                await self.call_fixture(httpx.Response(200, stream=stream), method=method)
            self.assertNotIn('provider-secret', str(ctx.exception))
            self.assertTrue(stream.closed)

    async def test_read_only_post_failure_is_retryable(self):
        with self.assertRaises(Retryable):
            await self.call_fixture(httpx.Response(200, content=b'NaN'), method='POST', read_only=True)

    async def test_known_429_safe_retryable_once_for_mutation(self):
        seen = []
        def handler(request):
            seen.append(request)
            return httpx.Response(429, json={'secret': 'never returned'})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaisesRegex(Retryable, '^amazon_throttled$'):
                await Amazon(client, 'id', 'secret').call('seller', 'NA', 'refresh', 'PATCH', '/fixed', restricted_token='restricted')
        self.assertEqual(len(seen), 1)

    async def test_status_rejection_and_server_failure_without_reading_body(self):
        for status, method, error in [(403, 'GET', Rejected), (403, 'PATCH', Rejected), (500, 'GET', Retryable), (503, 'PATCH', UncertainWrite)]:
            stream = ChunkStream([b'body must never be read'], failure=AssertionError('read error body'))
            with self.subTest(status=status, method=method), self.assertRaises(error):
                await self.call_fixture(httpx.Response(status, stream=stream), method=method)
            self.assertEqual(stream.yielded, 0)
            self.assertTrue(stream.closed)

    async def test_hook_runs_once_immediately_after_refresh_before_send(self):
        events = []
        def handler(request):
            if request.url.path == '/auth/o2/token':
                events.append('refresh')
                return httpx.Response(200, json={'access_token': 'access', 'expires_in': 3600})
            events.append('send')
            return httpx.Response(200, json={'ok': True})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            api = Amazon(client, 'id', 'secret')
            await api.call('seller', 'NA', 'refresh', 'PATCH', '/fixed', before_send=lambda: events.append('hook'))
        self.assertEqual(events, ['refresh', 'hook', 'send'])

    async def test_hook_blocked_propagates_without_send(self):
        paths = []
        def handler(request):
            paths.append(request.url.path)
            return httpx.Response(200, json={'access_token': 'access', 'expires_in': 3600})
        def blocked():
            raise Blocked('company_paused')
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaisesRegex(Blocked, '^company_paused$'):
                await Amazon(client, 'id', 'secret').call('seller', 'NA', 'refresh', 'PATCH', '/fixed', before_send=blocked)
        self.assertEqual(paths, ['/auth/o2/token'])

    async def test_preflight_timeout_never_marks_write_uncertain_or_runs_hook(self):
        paths, hooks = [], []
        stream = ChunkStream([b'{"access_token":"access","expires_in":3600}'], delay=.2)
        def handler(request):
            paths.append(request.url.path)
            return httpx.Response(200, stream=stream)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(Retryable):
                await Amazon(client, 'id', 'secret', deadline_seconds=.02).call('seller', 'NA', 'refresh', 'PATCH', '/fixed', before_send=lambda: hooks.append('hook'))
        self.assertEqual(paths, ['/auth/o2/token'])
        self.assertEqual(hooks, [])
        self.assertTrue(stream.closed)

    async def test_invalid_request_body_fails_before_hook_and_business_send(self):
        hooks, paths = [], []
        def handler(request):
            paths.append(request.url.path)
            return httpx.Response(200, json={'access_token': 'access', 'expires_in': 3600})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(ValueError):
                await Amazon(client, 'id', 'secret').call('seller', 'NA', 'refresh', 'PATCH', '/fixed', body={'x': float('nan')}, before_send=lambda: hooks.append('hook'))
        self.assertEqual(paths, ['/auth/o2/token'])
        self.assertEqual(hooks, [])

    async def test_compressed_decoded_body_is_bounded(self):
        import gzip
        body = gzip.compress(json.dumps({'x': 'x' * 500}).encode())
        with self.assertRaises(Retryable):
            await self.call_fixture(httpx.Response(200, content=body, headers={'Content-Encoding': 'gzip'}), max_json_bytes=64)

    async def test_compressed_stream_rejected_before_read_or_decompression(self):
        for method, error in [('GET', Retryable), ('PATCH', UncertainWrite)]:
            stream = ChunkStream([b'never read'], failure=AssertionError('decoded compressed stream'))
            with self.assertRaises(error):
                await self.call_fixture(httpx.Response(200, stream=stream,
                    headers={'Content-Encoding': 'gzip'}), method=method)
            self.assertEqual(stream.yielded, 0)
            self.assertTrue(stream.closed)

    async def test_requests_require_identity_encoding(self):
        _, seen = await self.call_fixture(httpx.Response(200, json={}))
        self.assertTrue(all(request.headers['Accept-Encoding'] == 'identity' for request in seen))


class LwaSafetyTests(unittest.IsolatedAsyncioTestCase):
    async def invoke(self, response, *, exchange=False, **options):
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: response), follow_redirects=True) as client:
            api = Amazon(client, 'id', 'secret', **options)
            if exchange:
                return await api.exchange('seller', 'code-secret', 'https://localhost/callback')
            return await api.access('seller', 'refresh-secret')

    async def test_access_and_exchange_exact_200_and_no_redirect(self):
        for exchange in [False, True]:
            seen = []
            def handler(request):
                seen.append(request)
                return httpx.Response(302, headers={'Location': 'https://attacker.example/token'}, json={'access_token': 'x', 'expires_in': 3600, 'refresh_token': 'r'})
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
                api = Amazon(client, 'id', 'secret')
                with self.assertRaises(Rejected):
                    if exchange:
                        await api.exchange('seller', 'code', 'https://localhost/callback')
                    else:
                        await api.access('seller', 'refresh')
            self.assertEqual(len(seen), 1)
            with self.assertRaises(Rejected):
                await self.invoke(httpx.Response(201, json={'access_token': 'x', 'expires_in': 3600, 'refresh_token': 'r'}), exchange=exchange)

    async def test_lwa_size_deadline_and_finite_bounds(self):
        for exchange in [False, True]:
            for content in [b' ' * 65, b'{"expires_in":NaN}', b'{"expires_in":1e999}', b'not-json-secret']:
                with self.subTest(exchange=exchange, content=content), self.assertRaises(Retryable) as ctx:
                    await self.invoke(httpx.Response(200, content=content), exchange=exchange, max_lwa_bytes=64)
                self.assertNotIn('secret', str(ctx.exception))
            stream = ChunkStream([b'{}'], delay=.2)
            with self.assertRaises(Retryable):
                await self.invoke(httpx.Response(200, stream=stream), exchange=exchange, deadline_seconds=.02)
            self.assertTrue(stream.closed)

    async def test_access_token_and_expiry_types_and_bounds(self):
        cases = [[], {}, {'access_token': 'x', 'expires_in': True}, {'access_token': 'x', 'expires_in': '3600'}, {'access_token': 'x', 'expires_in': 1.5}, {'access_token': 'x', 'expires_in': 0}, {'access_token': 'x', 'expires_in': 86401}, {'access_token': '', 'expires_in': 3600}, {'access_token': 'x\nheader', 'expires_in': 3600}, {'access_token': 'x' * 16385, 'expires_in': 3600}]
        for data in cases:
            with self.subTest(data=data), self.assertRaises(Rejected):
                await self.invoke(httpx.Response(200, json=data))
        self.assertEqual(await self.invoke(httpx.Response(200, json={'access_token': 'x', 'expires_in': 1})), 'x')

    async def test_exchange_requires_valid_refresh(self):
        for token in ['', None, [], 'x\nsecret', 'x' * 16385]:
            with self.assertRaises(Rejected):
                await self.invoke(httpx.Response(200, json={'refresh_token': token}), exchange=True)
        result = await self.invoke(httpx.Response(200, json={'refresh_token': 'refresh', 'access_token': 'access', 'expires_in': 3600}), exchange=True)
        self.assertEqual(result['refresh_token'], 'refresh')

    async def test_cache_capacity_and_provider_partition(self):
        seen = []
        def handler(request):
            seen.append(request)
            return httpx.Response(200, json={'access_token': 'access-' + str(len(seen)), 'expires_in': 3600})
        cache = {}
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            api = Amazon(client, 'id', 'secret', 'ads-id', 'ads-secret', cache=cache)
            first = await api.access('seller', 'same-refresh')
            self.assertEqual(await api.access('seller', 'same-refresh'), first)
            self.assertNotEqual(await api.access('ads', 'same-refresh'), first)
            for index in range(260):
                await api.access('seller', 'refresh-' + str(index))
        self.assertEqual(len(seen), 262)
        self.assertEqual(len(cache), 256)
        self.assertTrue(all('refresh' not in key[1] for key in cache))

    async def test_invalid_lwa_not_cached_and_no_business_request(self):
        paths, cache = [], {}
        def handler(request):
            paths.append(request.url.path)
            return httpx.Response(200, json={'access_token': 'bad\nheader', 'expires_in': 3600})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(Rejected):
                await Amazon(client, 'id', 'secret', cache=cache).call('seller', 'NA', 'refresh', 'PATCH', '/fixed')
        self.assertEqual(cache, {})
        self.assertEqual(paths, ['/auth/o2/token'])

    def test_bounds_cannot_disable_production_caps(self):
        for options in [{'max_json_bytes': 8 * 1024 * 1024 + 1}, {'max_lwa_bytes': 65537}, {'deadline_seconds': 0}, {'deadline_seconds': float('nan')}, {'deadline_seconds': 31}, {'max_json_bytes': True}]:
            with self.assertRaises(ValueError):
                Amazon(None, 'id', 'secret', **options)
