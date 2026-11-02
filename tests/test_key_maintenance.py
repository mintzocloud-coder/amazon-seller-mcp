import io
import logging
import os
import tempfile
import unittest
from pathlib import Path

from cryptography.fernet import Fernet,InvalidToken
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import insert,select,update,delete,create_engine

from seller_backend.store import Store,connections,operation_state
from seller_backend.oauth_server import oauth_flows
from seller_backend.security import RotatingFernetVault,EnvelopeTokenVault


class KeyMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=Fernet.generate_key();self.new=Fernet.generate_key()
        self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'maintenance.db'),self.old)
        self.store.initialize();self.vault=RotatingFernetVault([self.new,self.old])
        self.token=Fernet(self.old).encrypt(b'never-disclose-refresh').decode()
        with self.store.engine.begin() as db:
            db.execute(insert(connections),[dict(id='a',company='one',provider='seller',region='NA',external_id='seller-one',secret=self.token,active=True),dict(id='b',company='two',provider='seller',region='NA',external_id='seller-two',secret=self.token,active=True)])
            db.execute(insert(oauth_flows).values(hash='flow',client_id='client',body='{}',stage='login',expires=9999999999,verifier=self.token))
            db.execute(insert(operation_state).values(job_id='job',secret=self.token))

    def tearDown(self):self.store.engine.dispose();self.tmp.cleanup()
    def maintenance(self):
        from seller_backend import key_maintenance
        return key_maintenance
    def value(self,table,key,column):
        with self.store.engine.connect() as db:return db.scalar(select(column).where(list(table.primary_key)[0]==key))

    def test_rotation_covers_all_encrypted_columns_without_changing_metadata(self):
        m=self.maintenance()
        for target,table,key,column in [('connections',connections,'a',connections.c.secret),('oauth_flows',oauth_flows,'flow',oauth_flows.c.verifier),('operation_state',operation_state,'job',operation_state.c.secret)]:
            result=m.rotate_batch(self.store.engine,self.vault,mode='fernet',target=target)
            self.assertEqual(result.rejected,0);self.assertGreater(result.rotated,0)
            ciphertext=self.value(table,key,column).encode()
            self.assertEqual(Fernet(self.new).decrypt(ciphertext),b'never-disclose-refresh')
            with self.assertRaises(InvalidToken):Fernet(self.old).decrypt(ciphertext)
        with self.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(connections.c.company).where(connections.c.id=='a')),'one')
            self.assertEqual(db.scalar(select(oauth_flows.c.stage)),'login')

    def test_bounded_cursor_rotates_only_selected_page_and_table(self):
        m=self.maintenance()
        first=m.rotate_batch(self.store.engine,self.vault,mode='fernet',target='connections',limit=1)
        self.assertEqual((first.scanned,first.rotated),(1,1));self.assertEqual(first.next_cursor,'a');self.assertFalse(first.exhausted)
        self.assertEqual(self.value(connections,'b',connections.c.secret),self.token)
        self.assertEqual(self.value(oauth_flows,'flow',oauth_flows.c.verifier),self.token)
        second=m.rotate_batch(self.store.engine,self.vault,mode='fernet',target='connections',limit=1,after=first.next_cursor)
        self.assertEqual((second.scanned,second.rotated),(1,1));self.assertEqual(second.next_cursor,'b')
        done=m.rotate_batch(self.store.engine,self.vault,mode='fernet',target='connections',limit=1,after=second.next_cursor)
        self.assertEqual(done.scanned,0);self.assertTrue(done.exhausted);self.assertIsNone(done.next_cursor)

    def test_cas_preserves_concurrent_reconnect(self):
        m=self.maintenance();engine=self.store.engine;replacement=Fernet(self.new).encrypt(b'reconnected').decode()
        class RacingVault(RotatingFernetVault):
            def rotate(inner,old):
                with engine.begin() as db:db.execute(update(connections).where(connections.c.id=='a').values(secret=replacement,external_id='new-id'))
                return super().rotate(old)
        result=m.rotate_batch(engine,RacingVault([self.new,self.old]),mode='fernet',target='connections',limit=1)
        self.assertEqual((result.rotated,result.conflicts),(0,1));self.assertEqual(self.value(connections,'a',connections.c.secret),replacement)

    def test_cas_does_not_resurrect_deleted_or_completed_rows(self):
        m=self.maintenance();engine=self.store.engine
        class CompletedVault(RotatingFernetVault):
            def rotate(inner,old):
                with engine.begin() as db:db.execute(update(oauth_flows).where(oauth_flows.c.hash=='flow').values(verifier=None,stage='consent'))
                return super().rotate(old)
        result=m.rotate_batch(engine,CompletedVault([self.new,self.old]),mode='fernet',target='oauth_flows')
        self.assertEqual(result.conflicts,1);self.assertIsNone(self.value(oauth_flows,'flow',oauth_flows.c.verifier))
        class DeletedVault(RotatingFernetVault):
            def rotate(inner,old):
                with engine.begin() as db:db.execute(delete(operation_state).where(operation_state.c.job_id=='job'))
                return super().rotate(old)
        result=m.rotate_batch(engine,DeletedVault([self.new,self.old]),mode='fernet',target='operation_state')
        self.assertEqual(result.conflicts,1);self.assertIsNone(self.value(operation_state,'job',operation_state.c.secret))

    def test_tampered_oversized_empty_and_null_rows_are_not_overwritten(self):
        m=self.maintenance()
        with self.store.engine.begin() as db:
            db.execute(update(connections).where(connections.c.id=='a').values(secret='gAAAA-tampered'))
            db.execute(update(connections).where(connections.c.id=='b').values(secret='x'*300))
            db.execute(update(oauth_flows).values(verifier=None))
            db.execute(update(operation_state).values(secret=''))
        result=m.rotate_batch(self.store.engine,self.vault,mode='fernet',target='connections',max_ciphertext_bytes=256)
        self.assertEqual((result.scanned,result.rejected,result.rotated),(2,2,0))
        self.assertEqual(self.value(connections,'b',connections.c.secret),'x'*300)
        for target in ['oauth_flows','operation_state']:
            result=m.rotate_batch(self.store.engine,self.vault,mode='fernet',target=target)
            self.assertEqual(result.scanned,0)

    def test_rejects_invalid_limits_targets_cursors_and_crossmode_before_writes(self):
        m=self.maintenance()
        for kwargs in [{'limit':0},{'limit':1001},{'limit':True},{'max_ciphertext_bytes':9999999},{'after':'x'*256},{'target':'identities'},{'mode':'kms'},{'mode':'typo'}]:
            params=dict(mode='fernet',target='connections');params.update(kwargs)
            with self.assertRaises(m.KeyMaintenanceError):m.rotate_batch(self.store.engine,self.vault,**params)
        self.assertEqual(self.value(connections,'a',connections.c.secret),self.token)
        kms=LocalKMS();kms_vault=EnvelopeTokenVault(kms,KEY,context=b'prod')
        result=m.rotate_batch(self.store.engine,kms_vault,mode='kms',target='connections')
        self.assertEqual((result.rejected,result.rotated),(2,0))

    def test_kms_rotation_supports_changed_crypto_key_name(self):
        m=self.maintenance();kms=LocalKMS();old=EnvelopeTokenVault(kms,KEY,context=b'prod')
        new=EnvelopeTokenVault(kms,KEY+'2',context=b'prod',decrypt_key_names=[KEY])
        with self.store.engine.begin() as db:db.execute(update(operation_state).values(secret=old.encrypt(b'operation-url-state').decode()))
        result=m.rotate_batch(self.store.engine,new,mode='kms',target='operation_state')
        self.assertEqual(result.rotated,1);ciphertext=self.value(operation_state,'job',operation_state.c.secret).encode()
        self.assertEqual(new.decrypt(ciphertext),b'operation-url-state')
        from seller_backend.security import VaultError
        with self.assertRaises(VaultError):old.decrypt(ciphertext)

    def test_large_requested_page_is_capped_by_snapshot_memory_budget(self):
        m=self.maintenance()
        with self.store.engine.begin() as db:db.execute(insert(connections).values(id='c',company='three',provider='seller',region='NA',external_id='seller-three',secret=self.token,active=True))
        result=m.rotate_batch(self.store.engine,self.vault,mode='fernet',target='connections',limit=1000,max_ciphertext_bytes=4194304)
        self.assertEqual(result.scanned,2);self.assertFalse(result.exhausted);self.assertEqual(result.next_cursor,'b')
        self.assertEqual(self.value(connections,'c',connections.c.secret),self.token)

    def test_vault_failure_or_oversized_output_is_rejected_without_secret_details(self):
        m=self.maintenance()
        class FailingVault(RotatingFernetVault):
            def rotate(inner,old):raise RuntimeError('never-disclose-provider-body')
        class OversizedVault(RotatingFernetVault):
            def rotate(inner,old):return b'x'*257
        for vault in [FailingVault([self.new,self.old]),OversizedVault([self.new,self.old])]:
            result=m.rotate_batch(self.store.engine,vault,mode='fernet',target='connections',max_ciphertext_bytes=256)
            self.assertEqual((result.rotated,result.rejected),(0,2));self.assertNotIn('never-disclose',str(result))
        self.assertEqual(self.value(connections,'a',connections.c.secret),self.token)

    def test_sql_logging_engine_is_rejected_before_any_secret_query(self):
        m=self.maintenance();echoing=create_engine('sqlite://',echo=True)
        try:
            with self.assertRaises(m.KeyMaintenanceError) as caught:m.rotate_batch(echoing,self.vault,mode='fernet',target='connections')
            self.assertIn('quiet',str(caught.exception))
        finally:echoing.dispose()

    def test_no_secret_data_in_result_logs_or_safe_storage_error(self):
        m=self.maintenance();stream=io.StringIO();handler=logging.StreamHandler(stream);root=logging.getLogger();root.addHandler(handler)
        try:
            result=m.rotate_batch(self.store.engine,self.vault,mode='fernet',target='connections')
            self.assertNotIn(self.token,str(result));self.assertNotIn('never-disclose',str(result));self.assertEqual(stream.getvalue(),'')
            broken=create_engine('sqlite://')
            try:
                with self.assertRaises(m.KeyMaintenanceError) as caught:m.rotate_batch(broken,self.vault,mode='fernet',target='connections')
                self.assertNotIn('SELECT',str(caught.exception));self.assertNotIn('sqlite',str(caught.exception))
            finally:broken.dispose()
        finally:root.removeHandler(handler)

KEY='projects/project/locations/location/keyRings/ring/cryptoKeys/token'
class LocalKMS:
    def __init__(self):self.keys={}
    def encrypt(self,*,key_name,plaintext,aad):
        key=self.keys.setdefault(key_name,AESGCM.generate_key(bit_length=256));nonce=os.urandom(12)
        return nonce+AESGCM(key).encrypt(nonce,plaintext,aad)
    def decrypt(self,*,key_name,ciphertext,aad):return AESGCM(self.keys[key_name]).decrypt(ciphertext[:12],ciphertext[12:],aad)
