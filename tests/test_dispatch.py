import tempfile
import unittest
import httpx
import json
import base64
from pathlib import Path
from cryptography.fernet import Fernet
from sqlalchemy import select
from seller_backend.store import Store,outbox
from seller_backend.dispatch import Dispatcher,CloudTasksSender


class Sender:
    def __init__(self):self.sent=[];self.fail=False
    async def send(self,row):
        if self.fail:raise RuntimeError('temporarily unavailable')
        self.sent.append(row)


class DispatchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store('sqlite:///'+str(Path(self.tmp.name)/'d.db'),Fernet.generate_key())
        self.store.initialize();self.store.provision('alice','a');self.sender=Sender();self.dispatch=Dispatcher(self.store,self.sender)

    def tearDown(self):self.store.engine.dispose();self.tmp.cleanup()

    async def test_transactional_outbox_delivery_dedup(self):
        job=self.store.enqueue('alice','create_report',{'region':'NA'},'one')
        await self.dispatch.run();await self.dispatch.run()
        self.assertEqual(len(self.sender.sent),1)
        self.assertEqual(self.sender.sent[0]['job_id'],job)

    async def test_sender_failure_remains_retryable(self):
        self.store.enqueue('alice','create_report',{'region':'NA'},'one');self.sender.fail=True
        await self.dispatch.run()
        with self.store.engine.connect() as db:self.assertEqual(db.scalar(select(outbox.c.status)),'retry')

    async def test_cloud_task_request_is_deterministic_and_oidc_scoped(self):
        requests=[]
        def handle(request):
            if request.url.host=='metadata.google.internal':return httpx.Response(200,json={'access_token':'cloud-access'})
            requests.append(request)
            return httpx.Response(409,json={'error':{'status':'ALREADY_EXISTS'}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            sender=CloudTasksSender(client,'project','us-central1','seller-queue','https://worker.example.org','tasks@project.iam.gserviceaccount.com')
            row={'job_id':'a'*32,'generation':2,'due':1}
            await sender.send(row);await sender.send(row)
        a=json.loads(requests[0].content)['task'];b=json.loads(requests[1].content)['task']
        self.assertEqual(a['name'],b['name'])
        self.assertEqual(a['httpRequest']['oidcToken']['audience'],'https://worker.example.org')
        self.assertEqual(json.loads(base64.b64decode(a['httpRequest']['body'])),{'job_id':'a'*32})
        self.assertEqual(requests[0].headers['authorization'],'Bearer cloud-access')
