import json
import tempfile
import unittest
from pathlib import Path
from scripts.deploy_config import validate


class DeploymentConfigTests(unittest.TestCase):
    def check(self,config,**overrides):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'runtime.json';path.write_text(json.dumps(config))
            return validate({'RUNTIME_ENV_FILE':str(path),'DEPLOY_HOSTED_OAUTH':'true',**overrides})

    def test_runtime_mode_is_authoritative_and_mismatch_fails(self):
        config={'PUBLIC_BASE_URL':'https://seller.example','OIDC_CLIENT_ID':'google-client'}
        self.assertEqual(self.check(config),'fernet')
        with self.assertRaises(ValueError):self.check(config,TOKEN_VAULT_MODE='kms')

    def test_missing_oidc_and_literal_secrets_fail_before_rollout(self):
        with self.assertRaises(ValueError):self.check({'PUBLIC_BASE_URL':'https://seller.example'})
        with self.assertRaises(ValueError):self.check({'PUBLIC_BASE_URL':'https://seller.example','OIDC_CLIENT_ID':'id','TOKEN_ENCRYPTION_KEYS':'[]'})

    def test_worker_runtime_caller_must_match_invoking_deployment(self):
        config={'PUBLIC_BASE_URL':'https://seller.example','WORKER_BASE_URL':'https://worker.example',
            'TASK_SERVICE_ACCOUNT':'caller@example.iam.gserviceaccount.com','TASK_QUEUE':'queue','GCP_PROJECT_ID':'project','GCP_REGION':'region'}
        fields={k:v for k,v in config.items() if k!='PUBLIC_BASE_URL'}
        self.assertEqual(self.check(config,DEPLOY_HOSTED_OAUTH='false',**fields),'fernet')
        fields['TASK_QUEUE']='different'
        with self.assertRaises(ValueError):self.check(config,DEPLOY_HOSTED_OAUTH='false',**fields)

    def test_kms_requires_key_context(self):
        config={'PUBLIC_BASE_URL':'https://seller.example','OIDC_CLIENT_ID':'google-client','TOKEN_VAULT_MODE':'kms'}
        with self.assertRaises(ValueError):self.check(config)
        config.update(TOKEN_KMS_KEY_NAME='resource',TOKEN_KMS_CONTEXT='stable')
        self.assertEqual(self.check(config),'kms')

    def test_approved_ads_requires_separate_bindings(self):
        config={'PUBLIC_BASE_URL':'https://seller.example','OIDC_CLIENT_ID':'google-client','ADS_APPROVED':'true'}
        with self.assertRaises(ValueError):self.check(config)
        self.assertEqual(self.check(config,ADS_ID_SECRET='id',ADS_KEY_SECRET='secret'),'fernet')
