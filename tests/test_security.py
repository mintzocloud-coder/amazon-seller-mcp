import asyncio
import io
import json
import logging
import os
import unittest
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# These tests catch incorrect key precedence, unauthenticated ciphertext, secret logging,
# and a streaming request bypassing the configured maximum before an app can write.
class SecurityTests(unittest.TestCase):
    def security(self):
        from seller_backend import security
        return security

    def test_rotation_reads_old_and_only_writes_new_key(self):
        s=self.security(); old,new=Fernet.generate_key(),Fernet.generate_key()
        vault=s.RotatingFernetVault([new,old]); previous=Fernet(old).encrypt(b'refresh')
        self.assertEqual(vault.decrypt(previous),b'refresh')
        for ciphertext in [vault.encrypt(b'refresh'),vault.rotate(previous)]:
            self.assertEqual(Fernet(new).decrypt(ciphertext),b'refresh')
            with self.assertRaises(InvalidToken):Fernet(old).decrypt(ciphertext)

    def test_fernet_tampering_and_bounds(self):
        s=self.security(); vault=s.RotatingFernetVault([Fernet.generate_key()],max_plaintext_bytes=4,max_ciphertext_bytes=256)
        self.assertEqual(vault.decrypt(vault.encrypt(b'abcd')),b'abcd')
        for method,value in [(vault.encrypt,b'abcde'),(vault.decrypt,b'x'*257),(vault.decrypt,b'invalid')]:
            with self.assertRaises(s.VaultError):method(value)
        valid=vault.encrypt(b'abc'); damaged=valid[:-6]+b'AAAAAA'
        with self.assertRaises(s.VaultError):vault.decrypt(damaged)

    def test_envelope_authenticates_context_metadata_and_ciphertext(self):
        s=self.security(); kms=LocalKMS(); vault=s.EnvelopeTokenVault(kms,KEY,context=b'production/token-v1')
        token=vault.encrypt(b'refresh-secret')
        self.assertEqual(vault.decrypt(token),b'refresh-secret')
        self.assertNotIn(b'refresh-secret',token)
        self.assertEqual(token.decode('ascii').encode(),token)
        with self.assertRaises(s.VaultError):s.EnvelopeTokenVault(kms,KEY,context=b'other').decrypt(token)
        from base64 import urlsafe_b64decode,urlsafe_b64encode
        envelope=json.loads(urlsafe_b64decode(token.split(b':',1)[1])); envelope['body']=envelope['body'][:-4]+'AAAA'
        tampered=b'kms1:'+urlsafe_b64encode(json.dumps(envelope).encode())
        with self.assertRaises(s.VaultError):vault.decrypt(tampered)
        envelope['key']=KEY+'-attacker'
        with self.assertRaises(s.VaultError):vault.decrypt(b'kms1:'+urlsafe_b64encode(json.dumps(envelope).encode()))

    def test_envelope_rotation_allowlist_and_bounds(self):
        s=self.security(); kms=LocalKMS(); old=s.EnvelopeTokenVault(kms,KEY,context=b'prod')
        new=s.EnvelopeTokenVault(kms,KEY+'2',context=b'prod',decrypt_key_names=[KEY],max_plaintext_bytes=4,max_ciphertext_bytes=4096)
        token=old.encrypt(b'abcd')
        self.assertEqual(new.decrypt(token),b'abcd')
        self.assertEqual(new.decrypt(new.rotate(token)),b'abcd')
        with self.assertRaises(s.VaultError):old.decrypt(new.encrypt(b'abcd'))
        for method,value in [(new.encrypt,b'abcde'),(new.decrypt,b'x'*4097),(new.decrypt,b'kms1:bad')]:
            with self.assertRaises(s.VaultError):method(value)
        with self.assertRaises(ValueError):s.EnvelopeTokenVault(kms,KEY,context=b'')

    def test_environment_factory_requires_explicit_valid_configuration(self):
        s=self.security(); key=Fernet.generate_key().decode()
        vault=s.token_vault_from_environment({'TOKEN_ENCRYPTION_KEYS':json.dumps([key])})
        self.assertEqual(vault.decrypt(vault.encrypt(b'x')),b'x')
        self.assertEqual(s.token_vault_from_environment({'TOKEN_ENCRYPTION_KEY':key}).decrypt(vault.encrypt(b'x')),b'x')
        for env in [{},{'TOKEN_VAULT_MODE':'typo'},{'TOKEN_ENCRYPTION_KEYS':'[]'},{'TOKEN_ENCRYPTION_KEYS':'not-json'}]:
            with self.assertRaises(ValueError):s.token_vault_from_environment(env)

    def test_redaction_covers_structured_fields_urls_headers_and_exception(self):
        s=self.security(); stream=io.StringIO(); handler=logging.StreamHandler(stream)
        handler.setFormatter(logging.Formatter('%(message)s %(payload)s'))
        handler.addFilter(s.SecretRedactionFilter())
        logger=logging.Logger('security-test');logger.addHandler(handler)
        try:raise RuntimeError('unknown-opaque-secret')
        except RuntimeError:
            logger.exception('request %s Authorization: Bearer opaque-bearer refresh_token=opaque-refresh',
                'https://example.invalid/oauth/seller/callback?spapi_oauth_code=opaque-code&state=opaque-state&safe=yes',
                extra={'payload':{'client_secret':'opaque-client','nested':[{'access_token':'opaque-access'}],'headers':{'Cookie':'opaque-cookie'},'safe':123}})
        output=stream.getvalue()
        for secret in ['opaque-bearer','opaque-refresh','opaque-code','opaque-state','opaque-client','opaque-access','opaque-cookie','unknown-opaque-secret']:
            self.assertNotIn(secret,output)
        self.assertIn('safe',output);self.assertIn('123',output);self.assertIn('REDACTED',output)

    def test_redaction_covers_json_encoded_query_and_known_raw_secrets(self):
        s=self.security(); value=s.redact({'message':'{"refresh_token": "arbitrary-value"} https://x/?%63ode=encoded-code&ok=yes','raw':'known-token'},known_secrets=['known-token'])
        self.assertNotIn('arbitrary-value',str(value));self.assertNotIn('encoded-code',str(value));self.assertNotIn('known-token',str(value));self.assertIn('ok=yes',str(value))

    def test_structured_header_pairs_and_json_formatter_are_safe(self):
        s=self.security()
        headers=s.redact([(b'authorization',b'opaque-pair'),('x-amz-access-token','opaque-amazon')])
        self.assertNotIn('opaque-pair',str(headers));self.assertNotIn('opaque-amazon',str(headers))
        record=logging.makeLogRecord({'msg':'event','levelno':logging.ERROR,'levelname':'ERROR','payload':{'code':'hidden-code','safe':42}})
        output=json.loads(s.SafeJSONFormatter().format(record))
        self.assertEqual(output['severity'],'ERROR');self.assertEqual(output['payload']['safe'],42)
        self.assertNotIn('hidden-code',str(output))

    def test_logging_installation_suppresses_dependency_payloads(self):
        s=self.security(); handler=logging.StreamHandler(io.StringIO());root=logging.getLogger();root.addHandler(handler)
        previous={n:logging.getLogger(n).level for n in ['mcp','httpx','httpcore']}
        try:
            s.install_safe_logging()
            self.assertTrue(any(isinstance(f,s.SecretRedactionFilter) for f in handler.filters))
            self.assertFalse(logging.getLogger('mcp.server').isEnabledFor(logging.DEBUG))
            self.assertFalse(logging.getLogger('httpx').isEnabledFor(logging.INFO))
        finally:
            root.removeHandler(handler)
            for name,level in previous.items():logging.getLogger(name).setLevel(level)

    def test_middleware_bounds_chunked_body_before_calling_app(self):
        s=self.security(); called=[]
        async def app(scope,receive,send):called.append(True)
        messages=asyncio.run(invoke(s.SecurityMiddleware(app,max_body_bytes=4),[b'abc',b'de']))
        self.assertEqual(messages[0]['status'],413);self.assertEqual(called,[])
        self.assertIn((b'cache-control',b'no-store'),messages[0]['headers'])

    def test_middleware_rejects_bad_or_large_content_length(self):
        s=self.security()
        async def app(scope,receive,send):self.fail('oversize request reached app')
        for length,status in [(b'5',413),(b'-1',400),(b'bad',400)]:
            messages=asyncio.run(invoke(s.SecurityMiddleware(app,max_body_bytes=4),[],headers=[(b'content-length',length)]))
            self.assertEqual(messages[0]['status'],status)

    def test_middleware_replays_body_and_preserves_streaming_response(self):
        s=self.security(); seen=[]
        async def app(scope,receive,send):
            body=bytearray()
            while True:
                message=await receive();body.extend(message['body'])
                if not message.get('more_body'):break
            seen.append(bytes(body))
            await send({'type':'http.response.start','status':200,'headers':[(b'cache-control',b'public')]})
            await send({'type':'http.response.body','body':b'one','more_body':True})
            await send({'type':'http.response.body','body':b'two'})
        messages=asyncio.run(invoke(s.SecurityMiddleware(app,max_body_bytes=4),[b'ab',b'cd']))
        self.assertEqual(seen,[b'abcd']);self.assertEqual(messages[1]['body'],b'one');self.assertEqual(messages[2]['body'],b'two')
        headers=dict(messages[0]['headers']);self.assertEqual(headers[b'cache-control'],b'no-store');self.assertEqual(headers[b'referrer-policy'],b'no-referrer')

    def test_middleware_replays_original_chunks_without_combined_buffer(self):
        s=self.security();chunks=[b'first-chunk',b'second-chunk'];seen=[]
        async def app(scope,receive,send):
            while True:
                message=await receive();seen.append(message['body'])
                if not message.get('more_body'):break
            await send({'type':'http.response.start','status':204,'headers':[]})
            await send({'type':'http.response.body','body':b''})
        asyncio.run(invoke(s.SecurityMiddleware(app),chunks))
        self.assertEqual(len(seen),2)
        self.assertIs(seen[0],chunks[0]);self.assertIs(seen[1],chunks[1])

    def test_middleware_bounds_fragment_count_and_default_body(self):
        s=self.security()
        async def app(scope,receive,send):self.fail('rejected request reached app')
        messages=asyncio.run(invoke(s.SecurityMiddleware(app),[b'']*1025))
        self.assertEqual(messages[0]['status'],413)
        messages=asyncio.run(invoke(s.SecurityMiddleware(app),[],headers=[(b'content-length',b'9000000')]))
        self.assertEqual(messages[0]['status'],413)

    def test_middleware_retains_safe_oauth_form_and_style_policy(self):
        s=self.security()
        async def app(scope,receive,send):
            await send({'type':'http.response.start','status':200,'headers':[(b'content-security-policy',b"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")]})
            await send({'type':'http.response.body','body':b''})
        messages=asyncio.run(invoke(s.SecurityMiddleware(app),[]))
        policy=dict(messages[0]['headers'])[b'content-security-policy']
        self.assertIn(b"form-action 'self'",policy)
        self.assertIn(b"style-src 'unsafe-inline'",policy)
        self.assertIn(b"frame-ancestors 'none'",policy)

    def test_middleware_exception_never_returns_exception_message(self):
        s=self.security()
        async def app(scope,receive,send):raise RuntimeError('secret-exception')
        with self.assertLogs('seller_backend.security',level='ERROR'):
            messages=asyncio.run(invoke(s.SecurityMiddleware(app),[]))
        self.assertEqual(messages[0]['status'],500);self.assertNotIn('secret-exception',str(messages))

KEY='projects/project/locations/location/keyRings/ring/cryptoKeys/token'
class LocalKMS:
    """In-process authenticated wrapper: real AES-GCM; no Google service implied."""
    def __init__(self):self.keys={}
    def encrypt(self,*,key_name,plaintext,aad):
        key=self.keys.setdefault(key_name,AESGCM.generate_key(bit_length=256));nonce=os.urandom(12)
        return nonce+AESGCM(key).encrypt(nonce,plaintext,aad)
    def decrypt(self,*,key_name,ciphertext,aad):return AESGCM(self.keys[key_name]).decrypt(ciphertext[:12],ciphertext[12:],aad)

async def invoke(app,chunks,headers=()):
    pending=[{'type':'http.request','body':c,'more_body':i<len(chunks)-1} for i,c in enumerate(chunks)] or [{'type':'http.request','body':b'','more_body':False}]
    async def receive():return pending.pop(0) if pending else {'type':'http.disconnect'}
    messages=[]
    async def send(message):messages.append(message)
    await app({'type':'http','method':'POST','scheme':'https','path':'/mcp','headers':headers},receive,send)
    return messages
