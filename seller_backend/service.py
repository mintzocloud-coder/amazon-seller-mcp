import csv
import io
import secrets
from decimal import Decimal, InvalidOperation
from sqlalchemy import select, insert, delete, func
from .store import costs, companies, jobs

MARKETS = {'US':('NA','ATVPDKIKX0DER','USD'),'CA':('NA','A2EUQ1WTGCTBG2','CAD'),
           'MX':('NA','A1AM78C64UM0Y8','MXN'),'UK':('EU','A1F83G8C2ARO7P','GBP'),
           'IN':('EU','A21TJRUUN4KGV','INR'),'DE':('EU','A1PA6795UKMFR9','EUR'),
           'FR':('EU','A13V1IB3VIYZZH','EUR'),'IT':('EU','APJ6JRA9NG5V4','EUR'),
           'ES':('EU','A1RKKUPIHCS9HS','EUR')}


class Service:
    def __init__(self,store): self.store=store

    def set_automation(self,subject,enabled):
        self.store.set_enabled(subject,enabled)
        return {'enabled':enabled}

    def queue(self,subject,kind,payload,key,autonomous=False):
        return self.store.enqueue(subject,kind,payload,key,autonomous)

    def admin_status(self,subject):
        if not self.store.identity(subject)['admin']: raise PermissionError('Admin role required')
        with self.store.engine.connect() as db:
            return {'companies':db.scalar(select(func.count()).select_from(companies)),
                    'jobs':dict(db.execute(select(jobs.c.status,func.count()).group_by(jobs.c.status)).all())}

    def costs(self,subject):
        company=self.store.identity(subject)['company']
        with self.store.engine.connect() as db:
            return [dict(r) for r in db.execute(select(costs.c.marketplace,costs.c.sku,costs.c.currency,costs.c.landed_cost).where(costs.c.company==company)).mappings()]

    def import_costs(self,subject,text):
        company=self.store.identity(subject)['company']
        if len(text)>1000000: raise ValueError('Import too large')
        reader=csv.DictReader(io.StringIO(text.lstrip('\ufeff')))
        required={'marketplace','sku','currency','product','shipping','duty'}
        if not reader.fieldnames or len(reader.fieldnames)!=len(set(reader.fieldnames)) or not required.issubset(reader.fieldnames):
            raise ValueError('Required unique CSV columns: '+','.join(sorted(required)))
        errors=[]; accepted=[]; seen=set()
        for line,row in enumerate(reader,start=2):
            try:
                market=row['marketplace'].strip().upper(); sku=row['sku'].strip(); currency=row['currency'].strip().upper()
                if market not in MARKETS or currency!=MARKETS[market][2] or not sku or len(sku)>255: raise ValueError('Invalid marketplace/SKU/currency')
                key=(market,sku)
                if key in seen: raise ValueError('Duplicate SKU/marketplace')
                seen.add(key)
                values=[Decimal(row[k]) for k in ('product','shipping','duty')]
                if not all(v.is_finite() and v>=0 and v<=Decimal('1000000000') for v in values): raise ValueError('Invalid cost')
                accepted.append(dict(company=company,marketplace=market,sku=sku,currency=currency,landed_cost=str(sum(values))))
            except (ValueError,InvalidOperation,TypeError,AttributeError,KeyError): errors.append({'line':line,'error':'Invalid/duplicate cost row'})
        if errors: return {'imported':False,'errors':errors,'rows':0}
        if not accepted: return {'imported':False,'errors':[{'error':'No data rows'}],'rows':0}
        with self.store.engine.begin() as db:
            for row in accepted:
                db.execute(delete(costs).where(costs.c.company==company,costs.c.marketplace==row['marketplace'],costs.c.sku==row['sku']))
                db.execute(insert(costs).values(id=secrets.token_hex(16),**row))
            self.store.record(db,subject,company,'costs.imported')
        return {'imported':True,'rows':len(accepted),'errors':[]}
