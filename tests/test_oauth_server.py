"""OAuth runtime boundaries, using real signed OIDC tokens and SDK endpoints."""
import asyncio
import base64
import hashlib
import json
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric import rsa
from mcp.server.auth.provider import AuthorizationParams, TokenError, AuthorizeError
from mcp.shared.auth import OAuthClientInformationFull
from starlette.applications import Starlette
from sqlalchemy import select, update

from seller_backend.store import Store
from seller_backend.oauth_server import (
    OAuthConfig, OAuthProvider, OAuthBoundary, oauth_metadata, oauth_tokens,
    oidc_subject, oauth_flows, oauth_families,
)


def challenge(value):
    return base64.urlsafe_b64encode(hashlib.sha256(value.encode()).digest()).decode().rstrip('=')


class OAuthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'oauth.db'), Fernet.generate_key())
        self.store.initialize()
        oauth_metadata.create_all(self.store.engine)
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.config = OAuthConfig(base_url='https://seller.example', oidc_client_id='google-client',
            oidc_client_secret='test-secret')
        self.claims = {}
        self.nonce = None
        self.upstream_calls = []
        async def upstream(request):
            self.upstream_calls.append(request)
            if request.url.path == '/oauth2/v3/certs':
                jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
                return httpx.Response(200, json={'keys': [dict(jwk, kid='key1', use='sig', alg='RS256')]})
            if request.url.path == '/token':
                payload = {'iss': self.config.oidc_issuer, 'aud': self.config.oidc_client_id,
                    'sub': 'verified-user', 'iat': int(time.time()), 'exp': int(time.time()) + 300,
                    'nonce': self.nonce, **self.claims}
                return httpx.Response(200, json={'id_token': jwt.encode(payload, self.key, algorithm='RS256', headers={'kid': 'key1'})})
            raise AssertionError(str(request.url))
        self.provider = OAuthProvider(self.store, self.config, transport=httpx.MockTransport(upstream))
        self.client = OAuthClientInformationFull(client_id='chatgpt', redirect_uris=['https://chatgpt.com/oauth/callback'],
            token_endpoint_auth_method='none', scope='seller.manage')
        await self.provider.register_client(self.client)
        self.store.provision(oidc_subject(self.config.oidc_issuer, 'verified-user'), 'company')
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=Starlette(routes=self.provider.routes())),
            base_url=self.config.base_url, follow_redirects=False)
        self.verifier = 'p' * 64

    async def asyncTearDown(self):
        await self.http.aclose()
        self.store.engine.dispose()
        self.tmp.cleanup()

    def params(self, **changes):
        return AuthorizationParams(state='client-state', scopes=['seller.manage'],
            code_challenge=challenge(self.verifier), redirect_uri=self.client.redirect_uris[0],
            redirect_uri_provided_explicitly=True, resource=changes.get('resource', self.config.resource))

    async def start(self):
        login = await self.provider.authorize(self.client, self.params())
        response = await self.http.get(login)
        self.assertEqual(response.status_code, 302)
        query = parse_qs(urlparse(response.headers['location']).query)
        self.nonce = query['nonce'][0]
        self.assertEqual(query['code_challenge_method'], ['S256'])
        return query['state'][0]

    async def code(self):
        state = await self.start()
        response = await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'upstream-code'})
        self.assertEqual(response.status_code, 200, response.text)
        consent = re.search(r'name="consent" value="([^"]+)"', response.text).group(1)
        response = await self.http.post('/oauth/consent', data={'consent': consent, 'decision': 'allow'},
            headers={'Origin': self.config.base_url})
        self.assertEqual(response.status_code, 302, response.text)
        query = parse_qs(urlparse(response.headers['location']).query)
        self.assertEqual(query['state'], ['client-state'])
        return query['code'][0]

    async def tokens(self):
        code = await self.code()
        loaded = await self.provider.load_authorization_code(self.client, code)
        return await self.provider.exchange_authorization_code(self.client, loaded)

    async def test_login_code_and_opaque_token_storage(self):
        tokens = await self.tokens()
        access = await self.provider.load_access_token(tokens.access_token)
        self.assertEqual(access.subject, oidc_subject(self.config.oidc_issuer, 'verified-user'))
        self.assertEqual(access.resource, self.config.resource)
        with self.store.engine.connect() as db:
            rows = str([dict(x) for x in db.execute(select(oauth_tokens)).mappings()])
            flows = str([dict(x) for x in db.execute(select(oauth_flows)).mappings()])
        self.assertNotIn(tokens.access_token, rows)
        self.assertNotIn(tokens.refresh_token, rows)
        self.assertNotIn('upstream-code', flows)
        self.assertNotIn(self.nonce, flows)

    async def test_wrong_resource_and_unregistered_redirect_rejected(self):
        with self.assertRaises(AuthorizeError):
            await self.provider.authorize(self.client, self.params(resource='https://other.example/mcp'))
        params = self.params()
        params.redirect_uri = 'https://evil.example/callback'
        with self.assertRaises(AuthorizeError):
            await self.provider.authorize(self.client, params)

    async def test_callback_browser_binding_and_replay(self):
        state = await self.start()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=Starlette(routes=self.provider.routes())), base_url=self.config.base_url) as stranger:
            denied = await stranger.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
        self.assertEqual(denied.status_code, 400)
        ok = await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
        self.assertEqual(ok.status_code, 200)
        again = await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
        self.assertEqual(again.status_code, 400)

    async def test_bad_identity_claims_and_unprovisioned_subject_fail_closed(self):
        for claims in [{'iss': 'https://evil.example'}, {'aud': 'other-client'}, {'nonce': 'wrong'},
                       {'sub': 'unprovisioned'}, {'exp': int(time.time()) - 60}, {'azp': 'other-client'}]:
            self.claims = claims
            state = await self.start()
            response = await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
            self.assertEqual(response.status_code, 400, str(claims))
            self.assertNotIn('test-secret', response.text)

    async def test_code_single_use_and_replay_revokes_family(self):
        code = await self.code()
        loaded = await self.provider.load_authorization_code(self.client, code)
        tokens = await self.provider.exchange_authorization_code(self.client, loaded)
        with self.assertRaises(TokenError):
            await self.provider.exchange_authorization_code(self.client, loaded)
        self.assertIsNone(await self.provider.load_access_token(tokens.access_token))

    async def test_refresh_rotation_replay_and_revocation(self):
        first = await self.tokens()
        refresh = await self.provider.load_refresh_token(self.client, first.refresh_token)
        second = await self.provider.exchange_refresh_token(self.client, refresh, ['seller.manage'])
        self.assertNotEqual(first.refresh_token, second.refresh_token)
        self.assertIsNone(await self.provider.load_access_token(first.access_token))
        self.assertIsNotNone(await self.provider.load_access_token(second.access_token))
        self.assertIsNone(await self.provider.load_refresh_token(self.client, first.refresh_token))
        self.assertIsNone(await self.provider.load_access_token(second.access_token))
        third = await self.tokens()
        await self.provider.revoke_token(await self.provider.load_access_token(third.access_token))
        self.assertIsNone(await self.provider.load_refresh_token(self.client, third.refresh_token))

    async def test_expiry_and_scope_escalation(self):
        tokens = await self.tokens()
        refresh = await self.provider.load_refresh_token(self.client, tokens.refresh_token)
        with self.assertRaises(TokenError):
            await self.provider.exchange_refresh_token(self.client, refresh, ['admin'])
        with self.store.engine.begin() as db:
            db.execute(update(oauth_tokens).values(expires=int(time.time()) - 1))
        self.assertIsNone(await self.provider.load_access_token(tokens.access_token))
        self.assertIsNone(await self.provider.load_refresh_token(self.client, tokens.refresh_token))

    async def test_registration_https_and_no_confidential_secret_storage(self):
        from mcp.server.auth.provider import RegistrationError
        for redirect in ['http://localhost/callback', 'https://evil.example/cb#fragment', 'https://u:p@evil.example/cb']:
            candidate = self.client.model_copy(update={'client_id': 'bad', 'redirect_uris': [redirect]})
            with self.assertRaises(RegistrationError):
                await self.provider.register_client(candidate)
        with self.assertRaises(RegistrationError):
            await self.provider.register_client(self.client.model_copy(update={'client_secret': 'no-plaintext'}))

    async def test_consent_csrf_denial_and_single_use(self):
        state = await self.start()
        page = await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
        consent = re.search(r'name="consent" value="([^"]+)"', page.text).group(1)
        data = {'consent': consent, 'decision': 'allow'}
        denied = await self.http.post('/oauth/consent', data=data, headers={'Origin': 'https://evil.example'})
        self.assertEqual(denied.status_code, 400)
        data['decision'] = 'deny'
        response = await self.http.post('/oauth/consent', data=data, headers={'Origin': self.config.base_url})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(parse_qs(urlparse(response.headers['location']).query)['error'], ['access_denied'])
        again = await self.http.post('/oauth/consent', data=data, headers={'Origin': self.config.base_url})
        self.assertEqual(again.status_code, 400)
        with self.store.engine.connect() as db:
            self.assertEqual(list(db.execute(select(oauth_tokens))), [])

    async def test_cross_client_rejection_and_wrong_signature(self):
        code = await self.code()
        other = self.client.model_copy(update={'client_id': 'other'})
        self.assertIsNone(await self.provider.load_authorization_code(other, code))
        loaded = await self.provider.load_authorization_code(self.client, code)
        tokens = await self.provider.exchange_authorization_code(self.client, loaded)
        self.assertIsNone(await self.provider.load_refresh_token(other, tokens.refresh_token))
        self.assertIsNotNone(await self.provider.load_access_token(tokens.access_token))
        # A cached trusted key must reject a token bearing another key's signature.
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        state = await self.start()
        bad = await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
        self.assertEqual(bad.status_code, 400)

    async def test_expired_flow_and_code_and_upstream_pkce(self):
        state = await self.start()
        with self.store.engine.begin() as db:
            db.execute(update(oauth_flows).values(expires=time.time() - 1))
        expired = await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
        self.assertEqual(expired.status_code, 400)
        code = await self.code()
        request = next(r for r in self.upstream_calls if r.url.path == '/token')
        upstream = parse_qs(request.content.decode())
        self.assertEqual(upstream['client_id'], [self.config.oidc_client_id])
        self.assertEqual(upstream['redirect_uri'], [self.config.callback])
        self.assertTrue(43 <= len(upstream['code_verifier'][0]) <= 128)
        with self.store.engine.begin() as db:
            db.execute(update(oauth_tokens).where(oauth_tokens.c.kind == 'code').values(expires=time.time() - 1))
        self.assertIsNone(await self.provider.load_authorization_code(self.client, code))

    async def test_authorization_admission_is_durable_and_client_bounded(self):
        for _ in range(10):
            await self.provider.authorize(self.client, self.params())
        replica = OAuthProvider(self.store, self.config)
        with self.assertRaises(AuthorizeError) as denied:
            await replica.authorize(self.client, self.params())
        self.assertEqual(denied.exception.error, 'temporarily_unavailable')
        with self.store.engine.connect() as db:
            self.assertEqual(len(list(db.execute(select(oauth_flows)))), 10)

    async def test_global_authorization_budget_is_shared_across_clients(self):
        from seller_backend.quota import reserve as original
        with patch('seller_backend.quota.reserve', side_effect=lambda engine, buckets: original(engine, buckets, now=1000)):
            for index in range(6):
                client = self.client.model_copy(update={'client_id': 'client-' + str(index)})
                self.provider.seed_client(client)
                for _ in range(10):
                    await self.provider.authorize(client, self.params())
            extra = self.client.model_copy(update={'client_id': 'seventh'})
            self.provider.seed_client(extra)
            with self.assertRaises(AuthorizeError):
                await self.provider.authorize(extra, self.params())
        with self.store.engine.connect() as db:
            self.assertEqual(len(list(db.execute(select(oauth_flows)))), 60)

    async def test_bounded_cleanup_preserves_live_family_replay_evidence(self):
        first = await self.tokens()
        refresh = await self.provider.load_refresh_token(self.client, first.refresh_token)
        second = await self.provider.exchange_refresh_token(self.client, refresh, ['seller.manage'])
        with self.store.engine.begin() as db:
            db.execute(update(oauth_flows).values(expires=time.time() - 1))
            # Expired code/access evidence must not be purged while the family is live.
            db.execute(update(oauth_tokens).where(oauth_tokens.c.kind == 'code').values(expires=time.time() - 1))
        removed = self.provider.cleanup_expired(limit=1)
        self.assertEqual(removed, {'flows': 1, 'tokens': 0, 'families': 0})
        self.assertIsNone(await self.provider.load_refresh_token(self.client, first.refresh_token))
        self.assertIsNone(await self.provider.load_access_token(second.access_token))
        with self.store.engine.begin() as db:
            db.execute(update(oauth_families).values(expires=time.time() - 1))
        removed = self.provider.cleanup_expired(limit=1)
        self.assertEqual(removed['tokens'], 1)
        self.assertEqual(removed['families'], 0)
        for _ in range(10):
            self.provider.cleanup_expired(limit=1)
        with self.store.engine.connect() as db:
            self.assertEqual(list(db.execute(select(oauth_tokens))), [])
            self.assertEqual(list(db.execute(select(oauth_families))), [])

    async def test_sdk_http_pkce_and_token_resource(self):
        from mcp.server.fastmcp import FastMCP
        mcp = FastMCP('OAuth test', auth_server_provider=self.provider, auth=self.provider.auth_settings(),
            stateless_http=True)
        for route in self.provider.routes():
            mcp.custom_route(route.path, methods=list(route.methods))(route.endpoint)
        app = OAuthBoundary(mcp.streamable_http_app(), self.config)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=self.config.base_url) as client:
            code = await self.code()
            data = {'grant_type': 'authorization_code', 'client_id': 'chatgpt', 'code': code,
                'redirect_uri': str(self.client.redirect_uris[0]), 'code_verifier': 'bad', 'resource': self.config.resource}
            bad = await client.post('/token', data=data)
            self.assertEqual(bad.status_code, 400)
            data['code_verifier'] = self.verifier
            data['resource'] = 'https://elsewhere.example/mcp'
            self.assertEqual((await client.post('/token', data=data)).status_code, 400)
            data['resource'] = self.config.resource
            good = await client.post('/token', data=data)
            self.assertEqual(good.status_code, 200, good.text)
            metadata = await client.get('/.well-known/oauth-authorization-server')
            self.assertEqual(metadata.status_code, 200)
            self.assertEqual(metadata.json()['code_challenge_methods_supported'], ['S256'])
            self.assertNotIn('registration_endpoint', metadata.json())
            self.assertIsNotNone(await self.provider.load_access_token(good.json()['access_token']))
            revoked = await client.post('/revoke', data={'client_id': 'chatgpt', 'token': good.json()['refresh_token']})
            self.assertEqual(revoked.status_code, 200, revoked.text)
            self.assertIsNone(await self.provider.load_access_token(good.json()['access_token']))
