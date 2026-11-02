"""Explicit seller-configured standing pricing policies; no backend LLM."""
import copy
import json
import secrets
import time
from datetime import datetime,timezone
from decimal import Decimal,ROUND_CEILING
from pydantic import BaseModel,ConfigDict,Field,model_validator
from sqlalchemy import select,insert,update
from .store import price_rules,companies,costs
from .service import MARKETS
from .errors import Blocked
from automation import Snapshot,Policy,decide


class PriceRule(BaseModel):
    model_config=ConfigDict(extra='forbid')
    marketplace: str
    sku: str=Field(min_length=1,max_length=255)
    currency: str
    product_type: str=Field(min_length=1,max_length=100)
    minimum_price: Decimal=Field(gt=0,allow_inf_nan=False)
    maximum_price: Decimal=Field(gt=0,allow_inf_nan=False)
    target_price: Decimal=Field(gt=0,allow_inf_nan=False)
    maximum_step: Decimal=Field(default=Decimal('0.05'),ge=0,le=Decimal('0.25'),allow_inf_nan=False)
    fixed_fee: Decimal=Field(ge=0,allow_inf_nan=False)
    fee_rate: Decimal=Field(ge=0,lt=1,allow_inf_nan=False)
    margin_rate: Decimal=Field(ge=0,lt=1,allow_inf_nan=False)
    tax_rate: Decimal=Field(ge=0,lt=1,allow_inf_nan=False)
    enabled: bool=True
    interval_seconds: int=Field(default=3600,ge=300,le=86400)

    @model_validator(mode='after')
    def check(self):
        if self.marketplace not in MARKETS or MARKETS[self.marketplace][2]!=self.currency: raise ValueError('Marketplace/currency mismatch')
        if self.minimum_price>self.maximum_price or not self.minimum_price<=self.target_price<=self.maximum_price: raise ValueError('Invalid price bounds/target')
        if self.fee_rate+self.margin_rate+self.tax_rate>=1: raise ValueError('Combined price fractions must be below 1')
        return self


def plan_price(rule,attributes,landed_cost):
    if not rule.enabled:return {'code':'rule_disabled'}
    if landed_cost is None:return {'code':'missing_cost'}
    region,market,currency=MARKETS[rule.marketplace]
    offers=attributes.get('purchasable_offer',[])
    if not isinstance(offers,list):return {'code':'ambiguous_offer'}
    selected=[o for o in offers if isinstance(o,dict) and o.get('marketplace_id')==market and o.get('currency')==currency and o.get('audience','ALL')=='ALL']
    if len(selected)!=1:return {'code':'ambiguous_offer'}
    offer=selected[0]
    try:
        schedules=offer['our_price']
        if len(schedules)!=1 or len(schedules[0]['schedule'])!=1:raise ValueError()
        schedule=schedules[0]['schedule'][0]
        if set(schedule)!={'value_with_tax'} or offer.get('discounted_price') or offer.get('automated_pricing_merchandising_rule_plan'):raise ValueError()
        current=Decimal(str(schedule['value_with_tax']));cost=Decimal(str(landed_cost))
        if not current.is_finite() or current<=0 or not cost.is_finite() or cost<0:raise ValueError()
    except (KeyError,TypeError,ValueError,ArithmeticError):return {'code':'scheduled_or_discounted_offer'}
    floor=((cost+rule.fixed_fee)/(1-rule.fee_rate-rule.margin_rate-rule.tax_rate)).quantize(Decimal('0.01'),rounding=ROUND_CEILING)
    floor=max(floor,rule.minimum_price)
    ceiling=rule.maximum_price
    # Preserve Amazon's existing allowed bounds as well as seller policy bounds.
    try:
        for name,is_min in [('minimum_seller_allowed_price',True),('maximum_seller_allowed_price',False),('maximum_retail_price',False)]:
            if name in offer:
                schedule_list=offer[name]
                if len(schedule_list)!=1 or len(schedule_list[0]['schedule'])!=1:raise ValueError()
                entry=schedule_list[0]['schedule'][0]
                if set(entry)!={'value_with_tax'}:raise ValueError()
                number=Decimal(str(entry['value_with_tax']))
                if not number.is_finite() or number<0:raise ValueError()
                if is_min:floor=max(floor,number)
                else:ceiling=min(ceiling,number)
    except (KeyError,TypeError,ValueError,ArithmeticError):return {'code':'invalid_existing_price_bounds'}
    if floor>ceiling:return {'code':'no_permitted_price_change'}
    now=datetime.now(timezone.utc)
    result=decide(Snapshot('scoped',rule.marketplace,rule.sku,currency,now,current,cost,Decimal(0)),
      Policy('scoped',rule.marketplace,currency,True,floor,ceiling,rule.maximum_step,Decimal(0),None),now,price=rule.target_price)
    if result.price is None:return {'code':'no_permitted_price_change'}
    value=copy.deepcopy(offers)
    index=next(i for i,o in enumerate(offers) if o is offer)
    value[index]['our_price'][0]['schedule'][0]['value_with_tax']=float(result.price)
    return {'code':'planned','target':str(result.price),'floor':str(floor),
      'patches':[{'op':'replace','path':'/attributes/purchasable_offer','value':value}]}


class Policies:
    def __init__(self,store):self.store=store

    def save(self,subject,rule):
        company=self.store.identity(subject)['company'];version=secrets.token_hex(16)
        with self.store.engine.begin() as db:
            db.execute(select(companies).where(companies.c.id==company).with_for_update())
            old=db.execute(select(price_rules).where(price_rules.c.company==company,price_rules.c.marketplace==rule.marketplace,price_rules.c.sku==rule.sku)).mappings().first()
            ident=old['id'] if old else secrets.token_hex(16)
            values={'subject':subject,'body':rule.model_dump_json(),'version':version,'next_at':0,'enabled':rule.enabled}
            if old:db.execute(update(price_rules).where(price_rules.c.id==ident).values(**values))
            else:db.execute(insert(price_rules).values(id=ident,company=company,marketplace=rule.marketplace,sku=rule.sku,**values))
            db.execute(update(companies).where(companies.c.id==company).values(policy_version=secrets.token_hex(16)))
            self.store.record(db,subject,company,'price_rule.saved')
        return {'id':ident,'version':version,'enabled':rule.enabled}

    def list(self,subject):
        company=self.store.identity(subject)['company']
        with self.store.engine.connect() as db:return [dict(r) for r in db.execute(select(price_rules).where(price_rules.c.company==company)).mappings()]

    def get(self,subject,ident):
        matches=[r for r in self.list(subject) if r['id']==ident]
        if not matches:raise LookupError('Rule unavailable')
        return matches[0],PriceRule.model_validate_json(matches[0]['body'])

    def cost(self,subject,rule):
        company=self.store.identity(subject)['company']
        with self.store.engine.connect() as db:
            row=db.execute(select(costs).where(costs.c.company==company,costs.c.marketplace==rule.marketplace,costs.c.sku==rule.sku,costs.c.currency==rule.currency)).mappings().first()
        return row['landed_cost'] if row else None

    def guard_patch(self,subject,payload,attributes):
        guard=payload.get('_price_rule')
        if not guard:return
        saved,rule=self.get(subject,guard['id'])
        if saved['version']!=guard['version']:raise Blocked('price_rule_changed')
        planned=plan_price(rule,attributes,self.cost(subject,rule))
        if planned.get('patches')!=payload['patches']:raise Blocked('cost_or_price_limits_changed')

    def schedule(self):
        now=time.time();result=[]
        with self.store.engine.connect() as db:
            rows=db.execute(select(price_rules).join(companies,companies.c.id==price_rules.c.company).where(price_rules.c.enabled==True,companies.c.enabled==True,price_rules.c.next_at<=now).limit(100)).mappings().all()
        for row in rows:
            rule=PriceRule.model_validate_json(row['body'])
            payload={'rule_id':row['id'],'version':row['version'],'region':MARKETS[rule.marketplace][0]}
            slot=int(now//rule.interval_seconds)
            try:job=self.store.enqueue(row['subject'],'price_rule',payload,f"rule:{row['id']}:{row['version']}:{slot}",True)
            except (ValueError,PermissionError):continue
            with self.store.engine.begin() as db:
                db.execute(update(price_rules).where(price_rules.c.id==row['id'],price_rules.c.version==row['version']).values(next_at=now+rule.interval_seconds))
            result.append(job)
        return result
