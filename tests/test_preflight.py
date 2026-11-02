import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.preflight import check, main


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'runtime.json'
        self.config = {'PUBLIC_BASE_URL': 'https://seller.example', 'OIDC_CLIENT_ID': 'client'}
        self.env = {'RUNTIME_ENV_FILE': str(self.path), 'GCP_PROJECT_ID': 'project',
                    'GCP_REGION': 'region', 'GCP_SERVICE_ACCOUNT': 'runtime@example',
                    'GCP_SQL_INSTANCE': 'project:region:db', 'BACKEND_IMAGE': 'image@sha256:abc'}
        for name in ['DATABASE_SECRET', 'SP_ID_SECRET', 'SP_KEY_SECRET', 'TOKEN_KEYS_SECRET', 'OIDC_KEY_SECRET']:
            self.env[name] = 'binding'
            self.env[name + '_VERSION'] = '1'

    def run_check(self, target='public'):
        self.path.write_text(json.dumps(self.config))
        return check(self.env, target)

    def blocked_fields(self, result):
        return {field for row in result['checks'] if row['status'] == 'BLOCKED' for field in row['fields']}

    def test_complete_public_is_only_offline_pass(self):
        with patch('socket.create_connection', side_effect=AssertionError('network forbidden')):
            result = self.run_check()
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(result['scope'], 'offline_configuration_only')
        self.assertEqual(sum(row['status'] == 'NOT_CHECKED' for row in result['checks']), 3)

    def test_missing_secret_bindings_and_versions_are_actionable(self):
        self.env.pop('DATABASE_SECRET')
        self.env['TOKEN_KEYS_SECRET_VERSION'] = 'latest'
        self.assertEqual(self.blocked_fields(self.run_check()), {'DATABASE_SECRET', 'TOKEN_KEYS_SECRET_VERSION'})

    def test_worker_external_auth_and_alignment(self):
        self.config.update(MCP_AUTH_MODE='external', OAUTH_ISSUER='https://identity.example',
                           OAUTH_JWKS_URL='https://identity.example/keys', OAUTH_AUDIENCE='resource')
        for key, value in {'WORKER_BASE_URL': 'https://worker.example', 'TASK_SERVICE_ACCOUNT': 'caller@example',
                           'TASK_QUEUE': 'queue', 'GCP_PROJECT_ID': 'project', 'GCP_REGION': 'region'}.items():
            self.config[key] = value
            self.env[key] = value
        self.env.pop('OIDC_KEY_SECRET')
        self.assertEqual(self.run_check('worker')['status'], 'PASS')
        self.config['TASK_QUEUE'] = 'mismatch'
        self.config.pop('OAUTH_AUDIENCE')
        self.assertEqual(self.blocked_fields(self.run_check('worker')), {'TASK_QUEUE', 'OAUTH_AUDIENCE'})

    def test_public_deployer_requires_hosted_auth(self):
        self.config.update(MCP_AUTH_MODE='external', OAUTH_ISSUER='https://id.example',
                           OAUTH_JWKS_URL='https://id.example/keys', OAUTH_AUDIENCE='resource')
        self.assertIn('MCP_AUTH_MODE', self.blocked_fields(self.run_check()))

    def test_ads_binding_pair_is_required_when_partially_configured(self):
        self.env.update(ADS_ID_SECRET='ads', ADS_ID_SECRET_VERSION='1')
        self.assertEqual(self.blocked_fields(self.run_check()), {'ADS_KEY_SECRET', 'ADS_KEY_SECRET_VERSION'})

    def test_kms_does_not_require_fernet_secret(self):
        self.config.update(TOKEN_VAULT_MODE='kms', TOKEN_KMS_KEY_NAME='resource', TOKEN_KMS_CONTEXT='stable')
        self.env.pop('TOKEN_KEYS_SECRET')
        self.assertEqual(self.run_check()['status'], 'PASS')
        self.env['TOKEN_VAULT_MODE'] = 'fernet'
        self.assertIn('TOKEN_VAULT_MODE', self.blocked_fields(self.run_check()))

    def test_malformed_and_secret_inputs_never_echo_values_or_unknown_keys(self):
        marker = 'DO-NOT-PRINT-secret\nBLOCKED forged-result'
        self.config.update({marker: marker, 'DATABASE_URL': marker, 'PUBLIC_BASE_URL': 'https://[' + marker})
        self.env['DATABASE_SECRET'] = marker
        self.run_check()
        for args in [[], ['--json']]:
            output = io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                self.assertEqual(main(args, self.env), 2)
            self.assertNotIn(marker, output.getvalue())
            self.assertNotIn('forged-result', output.getvalue())
            self.assertIn('DATABASE_URL', output.getvalue())
        self.path.write_text('{"' + marker)
        self.assertNotIn(marker, json.dumps(check(self.env)))
        self.path.write_text(json.dumps({marker: [marker]}))
        self.assertNotIn(marker, json.dumps(check(self.env)))

    def test_invalid_url_ports_and_credentials_are_blocked_without_exception(self):
        for value in ['https://seller.example:invalid', 'https://user:secret@seller.example',
                      'http://seller.example', 'https://seller.example/path']:
            self.config['PUBLIC_BASE_URL'] = value
            self.assertIn('PUBLIC_BASE_URL', self.blocked_fields(self.run_check()))

    def test_missing_file_and_cli_exit_codes(self):
        self.assertIn('RUNTIME_ENV_FILE', self.blocked_fields(check(self.env)))
        self.run_check()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['--json'], self.env), 0)
        self.config['SP_PUBLIC_ENABLED'] = 'true'
        self.assertIn('SP_APPLICATION_ID', self.blocked_fields(self.run_check()))

    def test_signup_flag_requires_explicit_boolean_string(self):
        self.config['PUBLIC_SIGNUP_ENABLED'] = 'yes'
        self.assertIn('PUBLIC_SIGNUP_ENABLED', self.blocked_fields(self.run_check()))
        self.config['PUBLIC_SIGNUP_ENABLED'] = 'false'
        self.assertEqual(self.run_check()['status'], 'PASS')


if __name__ == '__main__':
    unittest.main()
