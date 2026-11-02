"""Offline rollout configuration checks. Never resolves secrets or contacts services.

Exit 0 means local configuration checks passed, not production acceptance.
Use the same shell environment and RUNTIME_ENV_FILE as deploy/cloud-run.sh or
 deploy/automation.sh. Output contains only fixed messages and known field names.
"""
import argparse
import json
import os
import re
from urllib.parse import urlsplit


SECRET_FIELDS = frozenset({
    'DATABASE_URL', 'SP_CLIENT_ID', 'SP_CLIENT_SECRET', 'ADS_CLIENT_ID',
    'ADS_CLIENT_SECRET', 'OIDC_CLIENT_SECRET', 'TOKEN_ENCRYPTION_KEY',
    'TOKEN_ENCRYPTION_KEYS', 'OWNER_SP_REFRESH_TOKEN',
})


def _https(value, origin=False):
    try:
        url = urlsplit(value)
        return bool(url.scheme == 'https' and url.hostname and not url.username
                    and not url.password and not url.fragment and not url.query
                    and (not origin or (not url.path and url.port in (None, 443))))
    except (ValueError, TypeError):
        return False


def check(environ, target='public'):
    """Return safe structured findings; supplied values are never returned."""
    if target not in {'public', 'worker'}:
        raise ValueError('Unsupported deployment target')
    findings = []

    def record(name, bad, message):
        findings.append({'check': name, 'status': 'BLOCKED' if bad else 'PASS',
                         'fields': sorted(set(bad)), 'message': message})

    config = {}
    try:
        with open(environ.get('RUNTIME_ENV_FILE', ''), encoding='utf-8') as stream:
            config = json.load(stream)
        if not isinstance(config, dict) or any(not isinstance(k, str) or not isinstance(v, str)
                                              for k, v in config.items()):
            raise ValueError()
    except (OSError, ValueError, TypeError):
        record('runtime_file', ['RUNTIME_ENV_FILE'], 'Provide a readable JSON object with string keys and values.')
        config = {}
    else:
        record('runtime_file', [], 'Runtime configuration is readable.')
    record('secret_placement', SECRET_FIELDS.intersection(config),
           'Runtime JSON must not contain literal secret fields; use Secret Manager bindings.')
    flags = ['PUBLIC_SIGNUP_ENABLED', 'SP_PUBLIC_ENABLED', 'SP_DRAFT', 'ADS_APPROVED']
    record('feature_flags', [key for key in flags if key in config and config[key] not in {'true', 'false'}],
           'Feature flags require explicit lowercase true or false values.')
    required = ['GCP_PROJECT_ID', 'GCP_REGION', 'GCP_SERVICE_ACCOUNT', 'GCP_SQL_INSTANCE', 'BACKEND_IMAGE']
    if target == 'worker':
        required += ['WORKER_BASE_URL', 'TASK_SERVICE_ACCOUNT', 'TASK_QUEUE']
    record('deployment_fields', [key for key in required if not environ.get(key, '').strip()],
           'Required deployment shell fields must be populated.')
    urls = ['PUBLIC_BASE_URL']
    if target == 'worker':
        urls.append('WORKER_BASE_URL')
    record('service_urls', [key for key in urls if not _https(config.get(key, ''), origin=True)],
           'Service URLs must be stable HTTPS origins without credentials, path, query or fragment.')
    mode = config.get('MCP_AUTH_MODE', 'hosted')
    auth_bad = []
    if mode not in {'hosted', 'external'} or (target == 'public' and mode != 'hosted'):
        auth_bad.append('MCP_AUTH_MODE')
    if mode == 'external':
        auth_bad += [key for key in ['OAUTH_ISSUER', 'OAUTH_JWKS_URL'] if not _https(config.get(key, ''))]
        if not config.get('OAUTH_AUDIENCE', '').strip():
            auth_bad.append('OAUTH_AUDIENCE')
    elif target == 'public':
        if not config.get('OIDC_CLIENT_ID', '').strip():
            auth_bad.append('OIDC_CLIENT_ID')
        auth_bad += [key for key in ['OIDC_ISSUER', 'OIDC_AUTHORIZATION_URL', 'OIDC_TOKEN_URL', 'OIDC_JWKS_URL']
                     if config.get(key) and not _https(config[key])]
    record('authentication', auth_bad, 'Authentication fields must match Config and the selected deployment entry point.')
    worker_fields = ['WORKER_BASE_URL', 'TASK_SERVICE_ACCOUNT', 'TASK_QUEUE', 'GCP_PROJECT_ID', 'GCP_REGION']
    record('worker_alignment', [key for key in worker_fields if target == 'worker'
                               and (not config.get(key) or config[key] != environ.get(key))],
           'Worker runtime fields must match deployment shell fields.')
    vault = config.get('TOKEN_VAULT_MODE', 'fernet')
    vault_bad = []
    if vault not in {'fernet', 'kms'} or environ.get('TOKEN_VAULT_MODE', vault) != vault:
        vault_bad.append('TOKEN_VAULT_MODE')
    if vault == 'kms':
        vault_bad += [key for key in ['TOKEN_KMS_KEY_NAME', 'TOKEN_KMS_CONTEXT'] if not config.get(key, '').strip()]
    record('token_vault', vault_bad, 'Select a consistent vault mode; KMS requires a key resource and stable context.')
    bindings = ['DATABASE_SECRET', 'SP_ID_SECRET', 'SP_KEY_SECRET']
    if vault == 'fernet':
        bindings.append('TOKEN_KEYS_SECRET')
    if target == 'public':
        bindings.append('OIDC_KEY_SECRET')
    if config.get('ADS_APPROVED') == 'true' or environ.get('ADS_ID_SECRET') or environ.get('ADS_KEY_SECRET'):
        bindings += ['ADS_ID_SECRET', 'ADS_KEY_SECRET']
    bad = []
    for key in bindings:
        if not re.fullmatch(r'[a-zA-Z0-9_-]+', environ.get(key, '')):
            bad.append(key)
        if not re.fullmatch(r'[1-9][0-9]*', environ.get(key + '_VERSION', '')):
            bad.append(key + '_VERSION')
    record('secret_references', bad, 'Provide valid Secret Manager names and pinned positive numeric versions, including the database binding.')
    record('seller_onboarding', ['SP_APPLICATION_ID'] if config.get('SP_PUBLIC_ENABLED') == 'true'
           and not config.get('SP_APPLICATION_ID', '').strip() else [],
           'Public seller onboarding requires an SP application ID.')
    for name, message in [
        ('database_acceptance', 'Database secret contents, connectivity, migrations and PostgreSQL acceptance were not checked.'),
        ('cloud_access', 'Secret existence, IAM, Cloud SQL, image availability, task queues and KMS permissions were not checked.'),
        ('live_acceptance', 'OAuth, Amazon approval, seller consent, callback logging, MCP and worker behavior require separate live acceptance.'),
    ]:
        findings.append({'check': name, 'status': 'NOT_CHECKED', 'fields': [], 'message': message})
    return {'scope': 'offline_configuration_only', 'target': target,
            'status': 'BLOCKED' if any(row['status'] == 'BLOCKED' for row in findings) else 'PASS',
            'checks': findings}


def main(argv=None, environ=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', choices=['public', 'worker'], default='public')
    parser.add_argument('--json', action='store_true', dest='as_json')
    args = parser.parse_args(argv)
    result = check(os.environ if environ is None else environ, args.target)
    if args.as_json:
        print(json.dumps(result, indent=2))
    else:
        print('Offline configuration: ' + result['status'] + ' (not production acceptance)')
        for row in result['checks']:
            fields = ': ' + ', '.join(row['fields']) if row['fields'] else ''
            print(row['status'] + ' ' + row['check'] + fields + ' — ' + row['message'])
    return 2 if result['status'] == 'BLOCKED' else 0


if __name__ == '__main__':
    raise SystemExit(main())
