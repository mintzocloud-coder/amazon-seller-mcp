"""Operator-only provisioning; secrets come from env, not CLI arguments or chat."""
import argparse
import os
from .store import Store


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['init-db','provision','provision-oidc','register-client','connect-owner','rotate-tokens','approve-seller'])
    parser.add_argument('--subject');parser.add_argument('--company');parser.add_argument('--admin',action='store_true')
    parser.add_argument('--region',choices=['NA','EU','FE']);parser.add_argument('--seller-id')
    parser.add_argument('--issuer',default='https://accounts.google.com')
    parser.add_argument('--target',choices=['connections','oauth_flows','operation_state'])
    parser.add_argument('--limit',type=int,default=100);parser.add_argument('--after')
    args=parser.parse_args()
    store=Store.from_environment()
    try:
        if args.command=='init-db': store.initialize()
        elif args.command=='rotate-tokens':
            if not args.target:parser.error('target required for token rotation')
            import json
            from dataclasses import asdict
            from .key_maintenance import rotate_batch
            result=rotate_batch(store.engine,store.cipher,mode=os.getenv('TOKEN_VAULT_MODE','fernet'),target=args.target,limit=args.limit,after=args.after)
            print(json.dumps(asdict(result),sort_keys=True))
        elif args.command=='provision': store.provision(args.subject,args.company,args.admin)
        elif args.command=='provision-oidc':
            from .oauth_server import oidc_subject
            store.provision(oidc_subject(args.issuer,args.subject),args.company,args.admin)
        elif args.command=='approve-seller':
            if not all((args.subject,args.company,args.region,args.seller_id)):
                parser.error('operator subject, company, region and seller-id required')
            from .onboarding import CompanyOnboarding
            CompanyOnboarding(store).approve_seller(args.subject,args.company,args.region,args.seller_id)
        elif args.command=='register-client':
            import json
            from .oauth_server import OAuthProvider,OAuthConfig
            from mcp.shared.auth import OAuthClientInformationFull
            client=OAuthClientInformationFull(client_id=os.environ['MCP_OAUTH_CLIENT_ID'],redirect_uris=json.loads(os.environ['MCP_OAUTH_REDIRECT_URIS']),
                token_endpoint_auth_method='none',scope='seller.manage')
            OAuthProvider(store,OAuthConfig.environment()).seed_client(client)
        else:
            if not args.subject or not args.region or not args.seller_id: parser.error('subject, region and seller-id required')
            if not store.identity(args.subject)['admin']: raise PermissionError('Owner provisioning requires admin')
            store.connect(args.subject,'seller',args.region,args.seller_id,os.environ['OWNER_SP_REFRESH_TOKEN'])
        print('Operation completed. No credentials displayed.')
    finally: store.engine.dispose()


if __name__=='__main__': main()
