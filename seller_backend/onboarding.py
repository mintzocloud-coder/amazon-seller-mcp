"""Operator-verified regional seller ownership; never inferred from OAuth login.

This registry authorizes a seller account to join an existing company. It does
not create identities, grant global administrator rights, or prove ownership
from a callback parameter. Operators must obtain that proof independently.
"""
import time
import asyncio
import json
import re
from urllib.parse import quote
from .amazon import SELLER
from sqlalchemy import Column, Float, MetaData, String, Table, UniqueConstraint, insert, select
from .admin_ops import AdminOperations, _identifier
from .store import companies

onboarding_metadata = MetaData()
verified_sellers = Table('verified_company_sellers', onboarding_metadata,
    Column('company', String(100), primary_key=True),
    Column('region', String(10), primary_key=True),
    Column('seller_id', String(255), primary_key=True),
    Column('verified_by', String(255), nullable=False),
    Column('verified_at', Float, nullable=False),
    UniqueConstraint('region', 'seller_id'))


# Fixed region membership from Amazon's official Marketplace IDs reference.
# https://developer-docs.amazon.com/sp-api/docs/marketplace-ids (2026-10-26)
_REGION_MARKETS={
    'NA':frozenset({'A2EUQ1WTGCTBG2','ATVPDKIKX0DER','A1AM78C64UM0Y8','A2Q3Y263D00KWC'}),
    'EU':frozenset({'A28R8C7NBKEWEA','A1RKKUPIHCS9HS','A1F83G8C2ARO7P','A13V1IB3VIYZZH',
        'AMEN7PMS3EDWL','A1805IZSGTT6HS','A1PA6795UKMFR9','APJ6JRA9NG5V4','A2NODRKZP88ZB9',
        'AE08WJ6YKNBMC','A1C3SOZRARQ6R3','ARBP9OOSHTCHU','A33AVAJ2PDY3EV','A17E79C6D8DWNP',
        'A2VIGQ35RCS4UG','A21TJRUUN4KGV'}),
    'FE':frozenset({'A19VAU5U5O7RUS','A39IBJ37TRP1C6','A1VC38T7YXB528'}),
}


def _unique_json_pairs(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Invalid proof response')
        result[key]=value
    return result


async def _proof_get(api,region,access,path,params=None):
    # Onboarding uses a stricter proof contract than general API reads: exact-200,
    # a small response bound and a fixed region/resource. Never follow redirects
    # or accept compressed proof bodies that could expand before the size check.
    content=bytearray()
    async with api.client.stream('GET',SELLER[region]+path,
            headers={'x-amz-access-token':access,'Accept':'application/json','Accept-Encoding':'identity'},
            params=params,follow_redirects=False,timeout=15) as response:
        if response.status_code!=200:raise ValueError('Provider proof unavailable')
        if response.headers.get('content-encoding','identity').strip().lower() not in {'','identity'}:
            raise ValueError('Compressed proof response rejected')
        async for chunk in response.aiter_bytes():
            if len(content)+len(chunk)>131072:raise ValueError('Proof response exceeds limit')
            content.extend(chunk)
    data=json.loads(content.decode('utf-8'),object_pairs_hook=_unique_json_pairs)
    if not isinstance(data,dict) or data.get('errors'):raise ValueError('Invalid proof response')
    return data


class CompanyOnboarding:
    def __init__(self, store):
        self.store = store

    @staticmethod
    def _validate(company, region, seller_id):
        _identifier(company, 100, 'company')
        _identifier(seller_id, 255, 'seller ID')
        if region not in {'NA', 'EU', 'FE'}:
            raise ValueError('Invalid seller region')

    def approve_seller(self, operator, company, region, seller_id):
        """Trusted operator only, after independent ownership verification.

        One row per (company, region, seller_id): a company may hold several
        verified sellers per region (multi-seller support). Each binding is
        immutable; a seller still belongs to at most one company per region.
        """
        self._validate(company, region, seller_id)
        with self.store.engine.begin() as db:
            AdminOperations._actor(db, operator)
            if not db.scalar(select(companies.c.id).where(companies.c.id == company).with_for_update()):
                raise LookupError('Company unavailable')
            row = db.execute(select(verified_sellers).where(
                verified_sellers.c.company == company,
                verified_sellers.c.region == region,
                verified_sellers.c.seller_id == seller_id)).mappings().first()
            if row:
                return
            elsewhere = db.scalar(select(verified_sellers.c.company).where(
                verified_sellers.c.region == region,
                verified_sellers.c.seller_id == seller_id))
            if elsewhere:
                raise ValueError('Seller already verified for another company')
            db.execute(insert(verified_sellers).values(company=company, region=region,
                seller_id=seller_id, verified_by=operator, verified_at=time.time()))
            self.store.record(db, operator, company, 'company.seller_verified')

    def require_seller(self, subject, region, seller_id):
        """Fail closed before OAuth exchange/storage for unverified linkage."""
        company = self.store.identity(subject)['company']
        self._validate(company, region, seller_id)
        with self.store.engine.connect() as db:
            row = db.scalar(select(verified_sellers.c.seller_id).where(
                verified_sellers.c.company == company,
                verified_sellers.c.region == region,
                verified_sellers.c.seller_id == seller_id))
        if row is None:
            raise PermissionError('Seller company ownership has not been verified')


    async def verify_seller_token(self,subject,region,seller_id,refresh,api):
        """Verify fresh token authorization for the operator-approved seller ID.

        Call inside the fresh Amazon client's context after code exchange and
        BEFORE Store.connect. No stored token/cache/marketplace identity is used
        and nothing is persisted here. Seller marketplace participations alone
        do not identify the seller: a read of the exact sellerId resource is also
        mandatory. An empty valid listings result is sufficient; 403/404, missing
        app roles, malformed data, throttles/timeouts and redirects fail closed.

        Official operations/models:
        https://developer-docs.amazon.com/sp-api/reference/searchlistingsitems
        https://developer-docs.amazon.com/sp-api/reference/getmarketplaceparticipations
        This is an authorization probe, not a signed seller-ID assertion. Validate
        real wrong-token/seller negative behavior before enabling public consent.
        Returns the proven participating regional marketplace ids, so the
        caller can persist the seller→marketplace mapping for multi-seller
        token selection.
        """
        try:
            self.require_seller(subject,region,seller_id)
            if (not isinstance(seller_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,255}',seller_id)
                    or not isinstance(refresh,str) or not refresh or len(refresh.encode('utf-8'))>16384
                    or any(ord(c)<32 or ord(c)==127 for c in refresh)):
                raise ValueError('Invalid proof input')
            async with asyncio.timeout(45):
                access=await api.access('seller',refresh)
                if not isinstance(access,str) or not 1<=len(access)<=16384:raise ValueError('Invalid proof token')
                data=await _proof_get(api,region,access,'/sellers/v1/marketplaceParticipations')
                rows=data.get('payload')
                if not isinstance(rows,list) or not 1<=len(rows)<=50:raise ValueError('Invalid marketplace proof')
                active=set()
                for row in rows:
                    if not isinstance(row,dict):raise ValueError('Invalid marketplace proof')
                    market=row.get('marketplace');participation=row.get('participation')
                    if (not isinstance(market,dict) or not isinstance(participation,dict)
                            or not isinstance(market.get('id'),str)
                            or type(participation.get('isParticipating')) is not bool):
                        raise ValueError('Invalid marketplace proof')
                    if participation['isParticipating'] and market['id'] in _REGION_MARKETS[region]:
                        active.add(market['id'])
                if not active:raise ValueError('No regional marketplace proof')
                marketplace=sorted(active)[0]
                result=await _proof_get(api,region,access,'/listings/2021-08-01/items/'+quote(seller_id,safe=''),
                    params={'marketplaceIds':marketplace,'pageSize':1,'includedData':'summaries'})
                total=result.get('numberOfResults');items=result.get('items')
                if (type(total) is not int or total<0 or not isinstance(items,list) or len(items)>1
                        or (total==0 and items) or (total>0 and len(items)!=1)):
                    raise ValueError('Invalid seller authorization proof')
                for item in items:
                    if not isinstance(item,dict) or not isinstance(item.get('sku'),str) or not 1<=len(item['sku'])<=255:
                        raise ValueError('Invalid seller authorization proof')
                    if 'summaries' in item:
                        summaries=item['summaries']
                        if (not isinstance(summaries,list) or len(summaries)>50
                                or any(not isinstance(summary,dict) or summary.get('marketplaceId')!=marketplace for summary in summaries)):
                            raise ValueError('Invalid seller authorization proof')
            # Membership may have been revoked while network requests were in
            # flight. Parent must still connect immediately after this returns.
            self.require_seller(subject,region,seller_id)
            return sorted(active)
        except Exception:
            raise PermissionError('Seller token authorization could not be verified') from None
