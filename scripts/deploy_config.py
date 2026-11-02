"""Fail closed before rollout; JSON is a supported YAML subset for gcloud config."""
import json
import os
import sys
from urllib.parse import urlsplit

SECRET_FIELDS={'DATABASE_URL','SP_CLIENT_ID','SP_CLIENT_SECRET','ADS_CLIENT_ID','ADS_CLIENT_SECRET',
    'OIDC_CLIENT_SECRET','TOKEN_ENCRYPTION_KEY','TOKEN_ENCRYPTION_KEYS','OWNER_SP_REFRESH_TOKEN'}


def validate(environ):
    try:
        with open(environ['RUNTIME_ENV_FILE'],encoding='utf-8') as stream:config=json.load(stream)
    except (KeyError,OSError,ValueError):raise ValueError('Runtime config must be a readable JSON object (valid YAML subset)') from None
    if not isinstance(config,dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in config.items()):
        raise ValueError('Runtime config keys and values must be strings')
    if SECRET_FIELDS.intersection(config):raise ValueError('Inject secrets through Secret Manager, not the runtime config file')
    mode=config.get('TOKEN_VAULT_MODE','fernet')
    if mode not in {'fernet','kms'}:raise ValueError('Invalid token vault mode')
    if environ.get('TOKEN_VAULT_MODE',mode)!=mode:raise ValueError('Shell and runtime token vault modes differ')
    base=urlsplit(config.get('PUBLIC_BASE_URL',''))
    if (base.scheme!='https' or not base.hostname or base.username or base.password or base.query or base.fragment
            or base.path or base.port not in {None,443}):raise ValueError('Runtime PUBLIC_BASE_URL must be a stable HTTPS origin without trailing slash')
    if mode=='kms' and (not config.get('TOKEN_KMS_KEY_NAME') or not config.get('TOKEN_KMS_CONTEXT')):
        raise ValueError('KMS mode requires runtime key resource and stable context')
    if environ.get('DEPLOY_HOSTED_OAUTH')=='true':
        if config.get('MCP_AUTH_MODE','hosted')!='hosted' or not config.get('OIDC_CLIENT_ID'):
            raise ValueError('Hosted deployment requires hosted auth mode and OIDC client ID')
    else:
        for name in ['WORKER_BASE_URL','TASK_SERVICE_ACCOUNT','TASK_QUEUE','GCP_PROJECT_ID','GCP_REGION']:
            if not environ.get(name) or config.get(name)!=environ[name]:raise ValueError('Worker runtime must match deployment field: '+name)
    if config.get('ADS_APPROVED','false')=='true' and not (environ.get('ADS_ID_SECRET') and environ.get('ADS_KEY_SECRET')):
        raise ValueError('Approved Ads runtime requires separate secret bindings')
    return mode


def main():
    try:print(validate(os.environ))
    except ValueError as exc:
        print(str(exc),file=sys.stderr);return 2
    return 0


if __name__=='__main__':sys.exit(main())
