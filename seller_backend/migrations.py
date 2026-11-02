"""Versioned, additive schema upgrades; no destructive automatic migrations."""
import time
from sqlalchemy import Table,Column,Integer,Float,MetaData,select,insert,update,text

version_meta=MetaData()
versions=Table('schema_versions',version_meta,Column('version',Integer,primary_key=True),Column('applied_at',Float,nullable=False))


def upgrade(engine):
    from .store import meta,jobs
    new={'job_runtime','task_outbox','price_rules','job_events','ads_profile_bindings','operation_state','window_events'}
    with engine.begin() as db:
        if engine.dialect.name=='postgresql': db.execute(text('SELECT pg_advisory_xact_lock(731920103)'))
        version_meta.create_all(db)
        applied=set(db.scalars(select(versions.c.version)))
        if 1 not in applied:
            meta.create_all(db,tables=[t for t in meta.sorted_tables if t.name not in new])
            db.execute(insert(versions).values(version=1,applied_at=time.time()))
        if 2 not in applied:
            meta.create_all(db,tables=[t for t in meta.sorted_tables if t.name in new])
            # Legacy queued jobs did not retain their authenticated actor; never guess it.
            db.execute(update(jobs).where(jobs.c.status.in_(['queued','running','submitted'])).values(status='blocked'))
            db.execute(insert(versions).values(version=2,applied_at=time.time()))
        if 3 not in applied:
            from .store import price_rules
            price_rules.create(db,checkfirst=True)
            db.execute(insert(versions).values(version=3,applied_at=time.time()))
        if 4 not in applied:
            from .store import job_events
            job_events.create(db,checkfirst=True)
            db.execute(insert(versions).values(version=4,applied_at=time.time()))
        if 5 not in applied:
            from .oauth_server import oauth_metadata
            oauth_metadata.create_all(db)
            db.execute(insert(versions).values(version=5,applied_at=time.time()))
        if 6 not in applied:
            from .store import ads_bindings,operation_state,window_events
            for table in [ads_bindings,operation_state,window_events]:table.create(db,checkfirst=True)
            db.execute(insert(versions).values(version=6,applied_at=time.time()))
        if 7 not in applied:
            from .oauth_server import oauth_flows,oauth_families
            for table in [oauth_flows,oauth_families]:
                for index in table.indexes:index.create(db,checkfirst=True)
            db.execute(insert(versions).values(version=7,applied_at=time.time()))
        if 8 not in applied:
            from .ads_rules import ads_rule_meta
            from .listing_rules import listing_metadata
            ads_rule_meta.create_all(db)
            listing_metadata.create_all(db)
            db.execute(insert(versions).values(version=8,applied_at=time.time()))
        if 9 not in applied:
            from .budget_rules import budget_rule_meta
            from .retention import retention_metadata
            budget_rule_meta.create_all(db)
            retention_metadata.create_all(db)
            from .onboarding import onboarding_metadata
            onboarding_metadata.create_all(db)
            db.execute(insert(versions).values(version=9,applied_at=time.time()))
        if 10 not in applied:
            # Multi-seller support (31 Oct 2026): seller→marketplace mapping
            # table; marketplace cache becomes per-seller; the one-seller-per
            # region unique and the (company,region) verified-seller PK are
            # replaced. Existing rows satisfy every new constraint (one
            # active seller per region in production today), so nothing is
            # lost. Constraint drops are PostgreSQL-only; fresh SQLite
            # databases are created from the current table definitions.
            from .store import seller_marketplaces
            seller_marketplaces.create(db,checkfirst=True)
            if engine.dialect.name=='postgresql':
                db.execute(text("ALTER TABLE marketplace_cache ADD COLUMN IF NOT EXISTS seller_id VARCHAR(255)"))
                db.execute(text("""UPDATE marketplace_cache SET seller_id=(
                    SELECT external_id FROM connections WHERE connections.company=marketplace_cache.company
                    AND connections.provider='seller' AND connections.region=marketplace_cache.region
                    AND connections.active ORDER BY external_id LIMIT 1)
                    WHERE seller_id IS NULL"""))
                db.execute(text("ALTER TABLE marketplace_cache ALTER COLUMN seller_id SET NOT NULL"))
                db.execute(text("ALTER TABLE marketplace_cache DROP CONSTRAINT IF EXISTS marketplace_cache_company_region_key"))
                db.execute(text("""DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint
                    WHERE conname='marketplace_cache_company_region_seller_key') THEN
                    ALTER TABLE marketplace_cache ADD CONSTRAINT marketplace_cache_company_region_seller_key
                    UNIQUE(company,region,seller_id); END IF; END $$"""))
                # Only the old one-seller-per-region unique is dropped.
                # NO (company,provider,external_id) unique is added: Ads
                # connections share one company-scoped external_id across
                # regions (NA ads + EU ads rows collide under it). The
                # surviving (provider,region,external_id) unique already
                # prevents a duplicated row for the same seller in a region,
                # and connect() upserts by (company,provider,region,external_id).
                db.execute(text("ALTER TABLE connections DROP CONSTRAINT IF EXISTS connections_company_provider_region_key"))
                db.execute(text("""DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid
                    WHERE c.contype='p' AND t.relname='verified_company_sellers' AND (SELECT string_agg(a.attname,',' ORDER BY k.ord)
                    FROM pg_attribute a JOIN unnest(c.conkey) WITH ORDINALITY AS k(attnum,ord)
                    ON a.attnum=k.attnum AND a.attrelid=t.oid)='company,region,seller_id') THEN
                    ALTER TABLE verified_company_sellers DROP CONSTRAINT IF EXISTS verified_company_sellers_pkey;
                    ALTER TABLE verified_company_sellers ADD PRIMARY KEY(company,region,seller_id);
                    END IF; END $$"""))
            db.execute(insert(versions).values(version=10,applied_at=time.time()))
        if 11 not in applied:
            # Worker heartbeat (31 Oct 2026): the scheduler tick records a
            # timestamp so automation_status can report real worker liveness
            # instead of a hardcoded string. Fresh databases already carry
            # the table from v1; checkfirst covers existing databases.
            from .store import worker_heartbeat
            worker_heartbeat.create(db,checkfirst=True)
            db.execute(insert(versions).values(version=11,applied_at=time.time()))
