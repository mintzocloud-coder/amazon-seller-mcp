import time
import unittest
from types import SimpleNamespace
from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
import json
from unittest.mock import patch
from seller_backend.app import Config, JWTVerifier


class AuthTests(unittest.IsolatedAsyncioTestCase):
    async def test_removed_signing_key_rejected_after_jwks_expiry(self):
        old=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        new=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        def jwk(key,kid):
            return {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())),'kid':kid,'use':'sig'}
        cfg=Config('https://seller.example.org','https://auth.example.org','https://seller.example.org/mcp','https://auth.example.org/jwks')
        verifier=JWTVerifier(cfg)
        current={'keys':[jwk(old,'old')]}
        verifier.keys.fetch_data=lambda:current
        claims={'iss':cfg.issuer,'aud':cfg.audience,'sub':'alice','scope':'seller.manage','iat':int(time.time()),'exp':int(time.time())+300}
        token=jwt.encode(claims,old,algorithm='RS256',headers={'kid':'old'})
        self.assertIsNotNone(await verifier.verify_token(token))
        current={'keys':[jwk(new,'new')]}
        verifier.keys.jwk_set_cache.put(None)
        self.assertIsNone(await verifier.verify_token(token))
    async def test_signed_jwt_and_wrong_audience(self):
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        cfg=Config('https://seller.example.org','https://auth.example.org','https://seller.example.org/mcp','https://auth.example.org/jwks')
        verifier=JWTVerifier(cfg)
        verifier.keys=SimpleNamespace(get_signing_key_from_jwt=lambda token:SimpleNamespace(key=key.public_key()))
        claims={'iss':cfg.issuer,'aud':cfg.audience,'sub':'alice','scope':'seller.manage','iat':int(time.time()),'exp':int(time.time())+300}
        token=jwt.encode(claims,key,algorithm='RS256')
        self.assertEqual((await verifier.verify_token(token)).subject,'alice')
        token=jwt.encode({**claims,'aud':'another-app'},key,algorithm='RS256')
        self.assertIsNone(await verifier.verify_token(token))

    async def test_unsigned_and_expired_rejected(self):
        cfg=Config('https://seller.example.org','https://auth.example.org','https://seller.example.org/mcp','https://auth.example.org/jwks')
        verifier=JWTVerifier(cfg)
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        verifier.keys=SimpleNamespace(get_signing_key_from_jwt=lambda token:SimpleNamespace(key=key.public_key()))
        claims={'iss':cfg.issuer,'aud':cfg.audience,'sub':'alice','iat':1,'exp':2}
        self.assertIsNone(await verifier.verify_token(jwt.encode(claims,key,algorithm='RS256')))
        self.assertIsNone(await verifier.verify_token(jwt.encode(claims,key='',algorithm='none')))
