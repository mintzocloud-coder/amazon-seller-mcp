"""Self-service enrollment remains downstream of verified OIDC authentication."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.fernet import Fernet
from sqlalchemy import select

from seller_backend.oauth_server import OAuthConfig, oidc_subject
from seller_backend.signup import bootstrap_verified_identity
from seller_backend.store import Store, companies, identities, audit, connections, jobs
from tests import test_oauth_server as oauth_fixture


class SignupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'signup.db'), Fernet.generate_key())
        self.store.initialize()
        self.subject = oidc_subject('https://accounts.google.com', 'first-user')

    def tearDown(self):
        self.store.engine.dispose()
        self.tmp.cleanup()

    def rows(self, table):
        with self.store.engine.connect() as db:
            return list(db.execute(select(table)).mappings())

    def test_disabled_by_default_and_noncanonical_subjects_rejected(self):
        with self.assertRaises(PermissionError):
            bootstrap_verified_identity(self.store, self.subject)
        for subject in ['person@example.com', 'user', 'oidc:fake', None]:
            with self.assertRaises(ValueError):
                bootstrap_verified_identity(self.store, subject, enabled=True)
        self.assertEqual(self.rows(companies), [])

    def test_new_company_nonadmin_and_no_connections_or_jobs(self):
        result = bootstrap_verified_identity(self.store, self.subject, enabled=True)
        self.assertFalse(result['admin'])
        self.assertTrue(result['company'].startswith('company_'))
        self.assertTrue(self.rows(companies)[0]['enabled'])
        self.assertEqual(self.rows(connections), [])
        self.assertEqual(self.rows(jobs), [])
        self.assertEqual(len(self.rows(audit)), 1)
        other = bootstrap_verified_identity(self.store, oidc_subject('https://accounts.google.com', 'second'), enabled=True)
        self.assertNotEqual(result['company'], other['company'])

    def test_existing_identity_never_reassigned_or_demoted(self):
        self.store.provision(self.subject, 'existing-company', admin=True)
        for enabled in (False, True):
            result = bootstrap_verified_identity(self.store, self.subject, enabled=enabled)
            self.assertEqual(result, dict(subject=self.subject, company='existing-company', admin=True))
        self.assertEqual(len(self.rows(companies)), 1)
        self.assertEqual(self.rows(audit), [])

    def test_concurrent_logins_create_exactly_one_company(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: bootstrap_verified_identity(self.store, self.subject, enabled=True), range(16)))
        self.assertTrue(all(row == results[0] for row in results))
        for table in (companies, identities, audit):
            self.assertEqual(len(self.rows(table)), 1)

    def test_audit_failure_rolls_back_company_and_identity(self):
        with patch.object(self.store, 'record', side_effect=RuntimeError('audit unavailable')):
            with self.assertRaises(RuntimeError):
                bootstrap_verified_identity(self.store, self.subject, enabled=True)
        self.assertEqual(self.rows(companies), [])
        self.assertEqual(self.rows(identities), [])

    def test_environment_opt_in_is_explicit(self):
        base = dict(PUBLIC_BASE_URL='https://seller.example', OIDC_CLIENT_ID='id', OIDC_CLIENT_SECRET='secret')
        with patch.dict(os.environ, base, clear=True):
            self.assertFalse(OAuthConfig.environment().public_signup_enabled)
            os.environ['PUBLIC_SIGNUP_ENABLED'] = 'true'
            self.assertTrue(OAuthConfig.environment().public_signup_enabled)
            os.environ['PUBLIC_SIGNUP_ENABLED'] = 'false'
            self.assertFalse(OAuthConfig.environment().public_signup_enabled)
            os.environ['PUBLIC_SIGNUP_ENABLED'] = 'yes'
            with self.assertRaises(ValueError):
                OAuthConfig.environment()


class SignupOAuthTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = oauth_fixture.OAuthTests.asyncSetUp
    asyncTearDown = oauth_fixture.OAuthTests.asyncTearDown
    start = oauth_fixture.OAuthTests.start
    params = oauth_fixture.OAuthTests.params

    async def test_public_signup_only_after_verification(self):
        self.provider.config = replace(self.config, public_signup_enabled=True)
        self.claims = {'sub': 'new-verified-user', 'email': 'existing-admin@example.com', 'company': 'company', 'admin': True}
        state = await self.start()
        response = await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
        self.assertEqual(response.status_code, 200)
        identity = self.store.identity(oidc_subject(self.config.oidc_issuer, 'new-verified-user'))
        self.assertFalse(identity['admin'])
        self.assertNotEqual(identity['company'], 'company')
        self.claims = {'sub': 'invalid-nonce-user', 'nonce': 'wrong'}
        state = await self.start()
        response = await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
        self.assertEqual(response.status_code, 400)
        with self.assertRaises(PermissionError):
            self.store.identity(oidc_subject(self.config.oidc_issuer, 'invalid-nonce-user'))

    async def test_invalid_signature_creates_no_identity_or_company(self):
        from cryptography.hazmat.primitives.asymmetric import rsa
        self.provider.config = replace(self.config, public_signup_enabled=True)
        # Populate the trusted signing-key cache without provisioning a new user.
        state = await self.start()
        await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.claims = {'sub': 'untrusted-user'}
        state = await self.start()
        response = await self.http.get('/oauth/oidc/callback', params={'state': state, 'code': 'code'})
        self.assertEqual(response.status_code, 400)
        with self.store.engine.connect() as db:
            self.assertEqual(len(list(db.execute(select(companies)))), 1)
            self.assertEqual(len(list(db.execute(select(identities)))), 1)

    async def test_hosted_signup_to_setup_status(self):
        import re
        from urllib.parse import parse_qs, urlparse
        import httpx
        from seller_backend.app import Config, build_app
        self.provider.config = replace(self.config, public_signup_enabled=True)
        self.claims = {'sub': 'public-new-user'}
        cfg = Config(base_url=self.config.base_url, issuer=self.config.base_url,
            audience=self.config.resource, jwks_url='', auth_mode='hosted')
        app = build_app(cfg, self.store, auth_provider=self.provider)
        inner = app.app.app
        async with inner.router.lifespan_context(inner):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=cfg.base_url) as client:
                response = await client.get('/authorize', params={
                    'client_id': self.client.client_id, 'response_type': 'code', 'scope': 'seller.manage',
                    'redirect_uri': str(self.client.redirect_uris[0]), 'state': 'signup-state',
                    'code_challenge': oauth_fixture.challenge(self.verifier), 'code_challenge_method': 'S256',
                    'resource': self.config.resource})
                self.assertEqual(response.status_code, 302, response.text)
                login = await client.get(response.headers['location'])
                query = parse_qs(urlparse(login.headers['location']).query)
                self.nonce = query['nonce'][0]
                callback = await client.get('/oauth/oidc/callback', params={'state': query['state'][0], 'code': 'verified-code'})
                self.assertEqual(callback.status_code, 200, callback.text)
                consent = re.search(r'name="consent" value="([^"]+)"', callback.text).group(1)
                accepted = await client.post('/oauth/consent', data={'consent': consent, 'decision': 'allow'}, headers={'Origin': cfg.base_url})
                self.assertEqual(accepted.status_code, 302, accepted.text)
                granted = parse_qs(urlparse(accepted.headers['location']).query)
                token = await client.post('/token', data={'grant_type': 'authorization_code',
                    'client_id': self.client.client_id, 'code': granted['code'][0], 'code_verifier': self.verifier,
                    'redirect_uri': str(self.client.redirect_uris[0]), 'resource': self.config.resource})
                self.assertEqual(token.status_code, 200, token.text)
                headers = {'Authorization': 'Bearer ' + token.json()['access_token'], 'Accept': 'application/json, text/event-stream'}
                status = await client.post('/mcp', headers=headers, json={'jsonrpc': '2.0', 'id': 1,
                    'method': 'tools/call', 'params': {'name': 'account_setup_status', 'arguments': {}}})
                self.assertEqual(status.status_code, 200, status.text)
                self.assertFalse(status.json()['result'].get('isError'), status.text)
                denied = await client.post('/mcp', headers=headers, json={'jsonrpc': '2.0', 'id': 2,
                    'method': 'tools/call', 'params': {'name': 'admin_approve_seller', 'arguments': {
                        'company': 'company', 'region': 'NA', 'seller_id': 'seller-a', 'ownership_verified': True}}})
                self.assertEqual(denied.status_code, 200, denied.text)
                self.assertTrue(denied.json()['result']['isError'], denied.text)
