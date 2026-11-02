import tempfile
import unittest
from pathlib import Path
from cryptography.fernet import Fernet
from starlette.testclient import TestClient
from mcp.server.auth.provider import AccessToken
from seller_backend.store import Store
from seller_backend.worker_app import build_worker_app


class Verifier:
    async def verify_token(self,token):
        if token not in {'valid','wrong'}:return None
        return AccessToken(token=token,client_id='cloud',subject='service',scopes=[],claims={
          'email':'tasks@project.iam.gserviceaccount.com' if token=='valid' else 'other@project.iam.gserviceaccount.com','email_verified':True})


class Gateway:
    async def create_report(self,subject,payload,before_send=None):
        if before_send:before_send()
        return {'reportId':'r1'}


class WorkerHTTPTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'h.db'),Fernet.generate_key())
        self.store.initialize();self.store.provision('alice','a');self.store.connect('alice','seller','NA','seller-a','refresh')
        self.client=TestClient(build_worker_app(self.store,Gateway(),Verifier(),'tasks@project.iam.gserviceaccount.com'))

    def tearDown(self):self.client.close();self.store.engine.dispose();self.tmp.cleanup()

    def test_only_expected_service_identity(self):
        self.assertEqual(self.client.post('/tasks/run',json={}).status_code,401)
        self.assertEqual(self.client.post('/tasks/run',headers={'Authorization':'Bearer wrong'},json={}).status_code,403)

    def test_valid_task_uses_persisted_subject(self):
        job=self.store.enqueue('alice','create_report',{'region':'NA'},'r')
        response=self.client.post('/tasks/run',headers={'Authorization':'Bearer valid'},json={'job_id':job})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['status'],'succeeded')
        self.assertEqual(self.client.post('/tasks/run',headers={'Authorization':'Bearer valid'},json={'job_id':job,'subject':'bob'}).status_code,400)
