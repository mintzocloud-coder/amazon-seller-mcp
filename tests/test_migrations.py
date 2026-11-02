import tempfile
import unittest
from pathlib import Path
from sqlalchemy import create_engine,select,insert
from cryptography.fernet import Fernet
from seller_backend.store import Store,meta,jobs
from seller_backend.migrations import versions


class MigrationTests(unittest.TestCase):
    def test_legacy_schema_upgrades_without_guessing_job_owner(self):
        with tempfile.TemporaryDirectory() as d:
            url='sqlite:///'+str(Path(d)/'legacy.db');engine=create_engine(url)
            legacy=[t for t in meta.sorted_tables if t.name not in {'job_runtime','task_outbox','price_rules','job_events'}]
            meta.create_all(engine,tables=legacy)
            with engine.begin() as db:db.execute(insert(jobs).values(id='old',company='a',kind='sync',payload='{}',dedup='one',autonomous=False,policy_version='v',status='queued',created=1))
            engine.dispose();store=Store(url,Fernet.generate_key())
            store.initialize();store.initialize()
            with store.engine.connect() as db:
                self.assertEqual(db.scalar(select(jobs.c.status).where(jobs.c.id=='old')),'blocked')
                self.assertGreaterEqual(len(list(db.scalars(select(versions.c.version)))),3)
            store.engine.dispose()

    def test_v6_database_gets_expiry_indexes_additively(self):
        from sqlalchemy import delete, inspect
        from seller_backend.oauth_server import oauth_flows,oauth_families
        with tempfile.TemporaryDirectory() as d:
            store=Store('sqlite:///'+str(Path(d)/'upgrade.db'),Fernet.generate_key())
            store.initialize()
            with store.engine.begin() as db:
                for table in [oauth_flows,oauth_families]:
                    for index in table.indexes:index.drop(db)
                db.execute(delete(versions).where(versions.c.version==7))
            store.initialize()
            inspector=inspect(store.engine)
            for table in [oauth_flows,oauth_families]:
                present={i['name'] for i in inspector.get_indexes(table.name)}
                self.assertTrue({i.name for i in table.indexes}.issubset(present))
            store.engine.dispose()
