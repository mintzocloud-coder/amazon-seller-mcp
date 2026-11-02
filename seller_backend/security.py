"""Token encryption and ASGI/logging guards. Never log plaintext or provider bodies.

Vaults implement the byte interface used by Store. Google KMS is optional and uses
Application Default Credentials; tests inject a local authenticated KMS boundary.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
from collections import deque
from collections.abc import Mapping, Sequence
from typing import Protocol
from urllib.parse import unquote

from cryptography.fernet import Fernet, MultiFernet
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class VaultError(ValueError):
    """Safe, constant-message failure; do not attach/log upstream exceptions."""


class TokenVault(Protocol):
    def encrypt(self, plaintext: bytes) -> bytes: ...
    def decrypt(self, ciphertext: bytes) -> bytes: ...


class _BoundedVault:
    def __init__(self, max_plaintext_bytes=16384, max_ciphertext_bytes=65536):
        if not 1 <= max_plaintext_bytes <= 1048576 or not 128 <= max_ciphertext_bytes <= 4194304:
            raise ValueError('Invalid vault size limits')
        self.max_plaintext_bytes=max_plaintext_bytes
        self.max_ciphertext_bytes=max_ciphertext_bytes

    def _plaintext(self, value):
        if not isinstance(value,bytes) or not value or len(value)>self.max_plaintext_bytes:
            raise VaultError('Token plaintext rejected')
        return value

    def _ciphertext(self, value):
        if not isinstance(value,bytes) or not value or len(value)>self.max_ciphertext_bytes:
            raise VaultError('Token ciphertext rejected')
        return value


class RotatingFernetVault(_BoundedVault):
    """First key encrypts; all configured keys decrypt. Old Fernet rows stay valid."""
    def __init__(self, keys: Sequence[bytes], **limits):
        super().__init__(**limits)
        if isinstance(keys,(bytes,str)) or not 1 <= len(keys) <= 16:
            raise ValueError('One to sixteen token encryption keys required')
        try:self._cipher=MultiFernet([Fernet(key) for key in keys])
        except Exception:raise ValueError('Invalid token encryption key configuration') from None

    def encrypt(self, plaintext: bytes) -> bytes:
        return self._ciphertext(self._cipher.encrypt(self._plaintext(plaintext)))

    def decrypt(self, ciphertext: bytes) -> bytes:
        self._ciphertext(ciphertext)
        try:return self._plaintext(self._cipher.decrypt(ciphertext))
        except Exception:raise VaultError('Token decryption failed') from None

    def rotate(self, ciphertext: bytes) -> bytes:
        self.decrypt(ciphertext)  # Enforce both ciphertext and plaintext limits.
        try:return self._ciphertext(self._cipher.rotate(ciphertext))
        except Exception:raise VaultError('Token rotation failed') from None


class KMSClient(Protocol):
    def encrypt(self, *, key_name: str, plaintext: bytes, aad: bytes) -> bytes: ...
    def decrypt(self, *, key_name: str, ciphertext: bytes, aad: bytes) -> bytes: ...


_KEY=re.compile(r'projects/[^/\s]+/locations/[^/\s]+/keyRings/[^/\s]+/cryptoKeys/[^/\s]+\Z')

def _b64(value):return base64.urlsafe_b64encode(value).decode('ascii')
def _unb64(value):
    if not isinstance(value,str):raise ValueError('Invalid envelope')
    return base64.b64decode(value.encode('ascii'),altchars=b'-_',validate=True)


class EnvelopeTokenVault(_BoundedVault):
    """Per-token random AES-256-GCM DEK, wrapped by KMS with authenticated context.

    Context must be stable for the lifetime of retained ciphertext/backups. Key
    resource names are authenticated and allowlisted before any KMS call. This
    byte-only contract binds a vault context; row-specific tenant AAD would need
    a separate Store interface and migration.
    """
    def __init__(self, kms: KMSClient, key_name: str, *, context: bytes,
                 decrypt_key_names: Sequence[str]=(), **limits):
        super().__init__(**limits)
        names=[key_name,*decrypt_key_names]
        if len(names)>16 or any(not isinstance(n,str) or len(n)>1024 or not _KEY.fullmatch(n) for n in names):
            raise ValueError('Invalid KMS key resource configuration')
        if not isinstance(context,bytes) or not 1 <= len(context) <= 1024:
            raise ValueError('A stable nonempty token context is required')
        self._kms=kms;self._key_name=key_name;self._allowed=frozenset(names);self._context=context

    def _aad(self,key):return b'amazon-seller/token-envelope/v1\0'+key.encode()+b'\0'+self._context

    def encrypt(self, plaintext: bytes) -> bytes:
        self._plaintext(plaintext)
        try:
            key=AESGCM.generate_key(bit_length=256);nonce=os.urandom(12);aad=self._aad(self._key_name)
            wrapped=self._kms.encrypt(key_name=self._key_name,plaintext=key,aad=aad)
            if not isinstance(wrapped,bytes) or not 1 <= len(wrapped) <= 16384:raise ValueError('Invalid wrapped key')
            body=AESGCM(key).encrypt(nonce,plaintext,aad)
            envelope={'v':1,'key':self._key_name,'dek':_b64(wrapped),'nonce':_b64(nonce),'body':_b64(body)}
            return self._ciphertext(b'kms1:'+base64.urlsafe_b64encode(json.dumps(envelope,separators=(',',':')).encode()))
        except Exception:raise VaultError('Token encryption failed') from None

    def decrypt(self, ciphertext: bytes) -> bytes:
        self._ciphertext(ciphertext)
        try:
            if not ciphertext.startswith(b'kms1:'):raise ValueError('Invalid envelope')
            envelope=json.loads(_unb64(ciphertext[5:].decode('ascii')))
            if not isinstance(envelope,dict) or set(envelope)!={'v','key','dek','nonce','body'} or type(envelope['v']) is not int or envelope['v']!=1:
                raise ValueError('Invalid envelope')
            name=envelope['key']
            if not isinstance(name,str) or name not in self._allowed:raise ValueError('Key not permitted')
            wrapped,nonce,body=(_unb64(envelope[k]) for k in ['dek','nonce','body'])
            if not 1 <= len(wrapped) <= 16384 or len(nonce)!=12 or not 17 <= len(body) <= self.max_plaintext_bytes+16:
                raise ValueError('Invalid envelope bounds')
            aad=self._aad(name);key=self._kms.decrypt(key_name=name,ciphertext=wrapped,aad=aad)
            if not isinstance(key,bytes) or len(key)!=32:raise ValueError('Invalid data key')
            return self._plaintext(AESGCM(key).decrypt(nonce,body,aad))
        except Exception:raise VaultError('Token decryption failed') from None

    def rotate(self, ciphertext: bytes) -> bytes:return self.encrypt(self.decrypt(ciphertext))


class GoogleKMSClient:
    """Synchronous google-cloud-kms adapter with request/response CRC32C checks.

    Call from a worker thread when used on an async request path. ADC workload
    identity is required; no downloaded service-account key is accepted here.
    """
    def __init__(self,client=None):
        try:
            import google_crc32c
            from google.cloud import kms_v1
        except ImportError:raise ValueError('KMS mode requires google-cloud-kms and google-crc32c') from None
        self._crc=google_crc32c.value;self._client=client or kms_v1.KeyManagementServiceClient()

    def encrypt(self,*,key_name,plaintext,aad):
        response=self._client.encrypt(request={'name':key_name,'plaintext':plaintext,'additional_authenticated_data':aad,
            'plaintext_crc32c':self._crc(plaintext),'additional_authenticated_data_crc32c':self._crc(aad)},retry=None,timeout=15)
        if not response.verified_plaintext_crc32c or not response.verified_additional_authenticated_data_crc32c or response.ciphertext_crc32c!=self._crc(response.ciphertext):
            raise VaultError('KMS integrity check failed')
        return bytes(response.ciphertext)

    def decrypt(self,*,key_name,ciphertext,aad):
        response=self._client.decrypt(request={'name':key_name,'ciphertext':ciphertext,'additional_authenticated_data':aad,
            'ciphertext_crc32c':self._crc(ciphertext),'additional_authenticated_data_crc32c':self._crc(aad)},retry=None,timeout=15)
        if response.plaintext_crc32c!=self._crc(response.plaintext):raise VaultError('KMS integrity check failed')
        return bytes(response.plaintext)


def token_vault_from_environment(environ=None) -> TokenVault:
    env=os.environ if environ is None else environ
    mode=env.get('TOKEN_VAULT_MODE','fernet')
    try:
        if mode=='fernet':
            keys=json.loads(env['TOKEN_ENCRYPTION_KEYS']) if 'TOKEN_ENCRYPTION_KEYS' in env else [env['TOKEN_ENCRYPTION_KEY']]
            if not isinstance(keys,list) or any(not isinstance(k,str) for k in keys):raise ValueError()
            return RotatingFernetVault([k.encode('ascii') for k in keys])
        if mode=='kms':
            key=env['TOKEN_KMS_KEY_NAME'];context=env['TOKEN_KMS_CONTEXT'].encode('utf-8')
            old=json.loads(env.get('TOKEN_KMS_DECRYPT_KEYS','[]'))
            if not isinstance(old,list):raise ValueError()
            return EnvelopeTokenVault(GoogleKMSClient(),key,context=context,decrypt_key_names=old)
    except (KeyError,TypeError,UnicodeError,ValueError):raise ValueError('Invalid token vault configuration') from None
    raise ValueError('Invalid token vault mode')


_REDACTED='[REDACTED]'
_SENSITIVE={'authorization','proxyauthorization','cookie','setcookie','token','accesstoken','refreshtoken',
    'idtoken','clientsecret','secret','password','code','spapioauthcode','state','apikey','xamzaccesstoken',
    'assertion','clientassertion','codeverifier','subjecttoken','privatekey','databaseurl','tokenencryptionkey','tokenencryptionkeys'}
def _sensitive(key):
    if isinstance(key,bytes):key=key.decode('ascii',errors='replace')
    return re.sub(r'[^a-z0-9]','',str(key).lower()) in _SENSITIVE
# Handles JSON, Python mapping repr, form bodies, and URL query fields. Encoded
# query names are decoded for classification, values are never decoded or logged.
_PAIR=re.compile(r'''(?P<prefix>["']?(?P<key>[A-Za-z0-9_.%+\-]+)["']?\s*[:=]\s*)(?P<value>"[^"\r\n]*"|'[^'\r\n]*'|[^&\s,;}\]\r\n]+)''')
_QUERY=re.compile(r'([?&])([^=&\s]+)=([^&\s\"\']*)')
_BEARER=re.compile(r'\b(Bearer|Basic)\s+[^\s,;"\'}]+',re.IGNORECASE)
_HEADERS=re.compile(r'\b(Authorization|Proxy-Authorization|Cookie|Set-Cookie)\s*:\s*[^\r\n]+',re.IGNORECASE)

def redact(value, *, known_secrets=(), _depth=0):
    """Preserve useful structured fields; redact secret keys and OAuth query values.

    Generic strings cannot reliably reveal every arbitrary secret. Do not log
    request bodies/provider responses; register known opaque secrets when needed.
    """
    if _depth>12:return '[TRUNCATED]'
    if isinstance(value,Mapping):return {str(k):_REDACTED if _sensitive(k) else redact(v,known_secrets=known_secrets,_depth=_depth+1) for k,v in list(value.items())[:256]}
    if isinstance(value,(list,tuple)):
        if len(value)==2 and isinstance(value[0],(str,bytes)) and _sensitive(value[0]):
            return [redact(value[0]),_REDACTED]
        return [redact(v,known_secrets=known_secrets,_depth=_depth+1) for v in value[:256]]
    if isinstance(value,bytes):value=value.decode('utf-8',errors='replace')
    if isinstance(value,str):
        text=value[:32768]
        for secret in known_secrets:
            if isinstance(secret,str) and secret:text=text.replace(secret,_REDACTED)
        text=_QUERY.sub(lambda m:m[1]+m[2]+'='+_REDACTED if _sensitive(unquote(m[2])) else m.group(),text)
        text=_PAIR.sub(lambda m:m['prefix']+_REDACTED if _sensitive(unquote(m['key'])) else m.group(),text)
        text=_BEARER.sub(lambda m:m[1]+' '+_REDACTED,text)
        return _HEADERS.sub(lambda m:m[1]+': '+_REDACTED,text)
    if value is None or isinstance(value,(int,float,bool)):return value
    return '[OBJECT]'  # Avoid custom repr()/str() exposing credentials.


class SecretRedactionFilter(logging.Filter):
    def __init__(self,known_secrets=()):super().__init__();self.known_secrets=tuple(known_secrets)
    def filter(self,record):
        try:message=record.getMessage()
        except Exception:message='Unformattable log message'
        record.msg=redact(message,known_secrets=self.known_secrets);record.args=()
        # Tracebacks and exception strings may contain an opaque token without a
        # recognizable key. Replace them entirely, including cached exc_text.
        if record.exc_info or record.exc_text:
            record.msg+=' [exception details suppressed]';record.exc_info=None;record.exc_text=None
        record.stack_info=None
        if hasattr(record,'message'):record.message=record.msg
        standard=logging.makeLogRecord({}).__dict__
        for key in list(record.__dict__):
            if key not in standard and key not in {'message','asctime'}:
                record.__dict__[key]=redact(record.__dict__[key],known_secrets=self.known_secrets)
        return True


class SafeJSONFormatter(logging.Formatter):
    """Cloud Logging-compatible structured JSON, filtered again at final emission."""
    def format(self,record):
        SecretRedactionFilter().filter(record)
        output={'severity':record.levelname,'message':record.getMessage(),'logger':record.name}
        standard=logging.makeLogRecord({}).__dict__
        for key,value in record.__dict__.items():
            if key not in standard and key not in {'message','asctime','severity','logger'}:
                output[key]=redact(value)
        return json.dumps(output,separators=(',',':'),ensure_ascii=True,allow_nan=False)


def install_safe_logging(*,known_secrets=()):
    """Run after FastMCP/logger setup. Attach to handlers, not only root logger.

    New handlers must receive this filter too. Quiet dependency payload logs;
    Cloud Run platform request logs need separate sink exclusions.
    """
    redactor=SecretRedactionFilter(known_secrets)
    handlers=set(logging.getLogger().handlers)
    for logger in logging.Logger.manager.loggerDict.values():
        if isinstance(logger,logging.Logger):handlers.update(logger.handlers)
    for handler in handlers:
        for old in list(handler.filters):
            if isinstance(old,SecretRedactionFilter):handler.removeFilter(old)
        handler.addFilter(redactor)
    for name in ['httpx','httpcore','mcp','sqlalchemy.engine','sqlalchemy.pool']:
        logging.getLogger(name).setLevel(logging.WARNING)
        for child in logging.Logger.manager.loggerDict:
            if child.startswith(name+'.'):logging.getLogger(child).setLevel(logging.WARNING)


_SECURITY_HEADERS={b'cache-control':b'no-store',b'referrer-policy':b'no-referrer',
    b'x-content-type-options':b'nosniff',b'x-frame-options':b'DENY',
    b'content-security-policy':b"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"}

class SecurityMiddleware:
    """Outer ASGI HTTP guard: bounded chunk queue before app, headers, safe exceptions.

    Response bodies stream unchanged. Does not log request URLs, headers or bodies.
    A request-read timeout belongs at ingress/server; disconnects never reach app.
    """
    def __init__(self,app,*,max_body_bytes=8388608):
        if not isinstance(max_body_bytes,int) or not 1 <= max_body_bytes <= 33554432:raise ValueError('Invalid body limit')
        self.app=app;self.max_body_bytes=max_body_bytes

    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        async def reject(status,code):
            body=json.dumps({'error':code},separators=(',',':')).encode()
            await send({'type':'http.response.start','status':status,'headers':list(_SECURITY_HEADERS.items())+[(b'content-type',b'application/json'),(b'content-length',str(len(body)).encode())]})
            await send({'type':'http.response.body','body':body})
        lengths=[v for k,v in scope.get('headers',[]) if k.lower()==b'content-length']
        if lengths:
            if len(lengths)!=1 or not lengths[0].isdigit():return await reject(400,'invalid_content_length')
            if len(lengths[0])>10 or int(lengths[0])>self.max_body_bytes:return await reject(413,'request_too_large')
        chunks=deque();total=0;events=0
        while True:
            message=await receive()
            if message['type']=='http.disconnect':return
            if message['type']!='http.request':return await reject(400,'invalid_request')
            events+=1;chunk=message.get('body',b'')
            total+=len(chunk)
            if total>self.max_body_bytes or events>1024:return await reject(413,'request_too_large')
            # Retain original immutable ASGI chunks, then release each as replayed.
            # No aggregate bytearray plus bytes copy survives into application parsing.
            if chunk or not message.get('more_body',False):chunks.append(message)
            if not message.get('more_body',False):break
        if lengths and total!=int(lengths[0]):return await reject(400,'invalid_content_length')
        message=None;chunk=None;started=False
        async def replay():
            if chunks:return chunks.popleft()
            return await receive()
        async def protected_send(message):
            nonlocal started
            if message['type']=='http.response.start':
                started=True;message=dict(message)
                app_headers=message.get('headers',[])
                headers=[(k,v) for k,v in app_headers if k.lower() not in _SECURITY_HEADERS]
                # An app-set Content-Security-Policy is preserved (the OAuth
                # consent page widens form-action to its registered redirect
                # origin so the browser follows the post-consent redirect);
                # otherwise the default policy applies. Two CSP headers would
                # intersect, so the default must not be appended alongside one.
                app_csp=[v for k,v in app_headers if k.lower()==b'content-security-policy']
                if scope.get('scheme')=='https':headers.append((b'strict-transport-security',b'max-age=31536000'))
                message['headers']=headers+[(k,v) for k,v in _SECURITY_HEADERS.items() if k.lower()!=b'content-security-policy']+[(b'content-security-policy',app_csp[0] if app_csp else _SECURITY_HEADERS[b'content-security-policy'])]
            await send(message)
        try:await self.app(scope,replay,protected_send)
        except Exception:
            logging.getLogger(__name__).error('request_failed')
            if started:raise RuntimeError('Response stream failed') from None
            await reject(500,'internal_error')
