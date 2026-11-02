"""Create plugin only after an authenticated live MCP discovery succeeds."""
import asyncio
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile, ZIP_DEFLATED
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main():
    endpoint=os.environ['MCP_URL']
    parsed=urlsplit(endpoint)
    if parsed.scheme!='https' or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('A real HTTPS MCP endpoint without credentials/query is required')
    token=os.environ['MCP_VERIFY_ACCESS_TOKEN']
    client_id=os.environ['MCP_OAUTH_CLIENT_ID']
    if not client_id.strip(): raise ValueError('Registered OAuth client ID required')
    async with httpx.AsyncClient(headers={'Authorization':'Bearer '+token},timeout=30,follow_redirects=False,trust_env=False) as client:
        async with streamable_http_client(endpoint,http_client=client) as (reader,writer,_):
            async with ClientSession(reader,writer) as session:
                await session.initialize()
                discovered=await session.list_tools()
                required={'list_connections','list_marketplaces','get_listing','set_automation','admin_status'}
                from seller_backend.contract_catalog import groups
                required.update(groups())
                if not required.issubset({t.name for t in discovered.tools}): raise ValueError('Expected backend tools missing')
    root=Path(__file__).resolve().parents[1]
    config={'$schema':'https://agent-plugins.org/schemas/1.0.0/mcp.schema.json','mcpServers':{'amazon-seller':{
        'type':'streamable-http','url':endpoint,'extensions':{'com.openai':{'auth':{'type':'oauth',
            'client':{'mode':'provided','clientId':client_id,'tokenEndpointAuthMethod':'none'},
            'baseScopes':['seller.manage'],'defaultScopes':['seller.manage']}}}}}}
    manifest=json.loads((root/'plugin/plugin.json').read_text())
    if len(manifest['extensions']['com.openai']['interface']['shortDescription'])>30:raise ValueError('Plugin short description exceeds limit')
    output=root/'dist';output.mkdir(exist_ok=True)
    with ZipFile(output/'Amazon_Seller_Plugin.zip','w',ZIP_DEFLATED) as archive:
        archive.writestr('amazon-seller/plugin.json',json.dumps(manifest,indent=2))
        archive.writestr('amazon-seller/mcp.json',json.dumps(config,indent=2))
    print('Verified MCP discovery. Plugin package created without credentials.')


if __name__=='__main__': asyncio.run(main())
