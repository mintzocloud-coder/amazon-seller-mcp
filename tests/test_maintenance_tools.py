import tempfile
import unittest
from pathlib import Path

from cryptography.fernet import Fernet
from mcp.server.fastmcp import FastMCP
from sqlalchemy import select, func

from seller_backend.maintenance_tools import register_maintenance_tools
from seller_backend.retention import retention_metadata
from seller_backend.store import Store, audit


class MaintenanceToolsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store('sqlite:///' + str(Path(self.tmp.name) / 'maintenance.db'), Fernet.generate_key())
        self.addCleanup(self.store.engine.dispose)
        self.store.initialize()
        retention_metadata.create_all(self.store.engine)
        self.store.provision('operator', 'ops', admin=True)
        self.store.provision('alice', 'a')
        self.actor = 'alice'
        self.mcp = FastMCP('test-maintenance')
        self.functions = {}
        def register():
            def decorate(fn):
                self.functions[fn.__name__] = fn
                return self.mcp.tool()(fn)
            return decorate
        register_maintenance_tools(register, lambda: self.actor, self.store, object())

    async def test_discovery_has_explicit_scope_and_no_caller_actor(self):
        tools = {tool.name: tool for tool in await self.mcp.list_tools()}
        self.assertEqual(set(tools), {'admin_reconcile_job', 'admin_retention'})
        for tool in tools.values():
            self.assertIn('company', tool.inputSchema['required'])
            self.assertNotIn('subject', tool.inputSchema['properties'])
        self.assertTrue(tools['admin_retention'].inputSchema['properties']['dry_run']['default'])

    async def test_nonoperators_cannot_invoke_maintenance(self):
        with self.assertRaises(PermissionError):
            self.functions['admin_retention']('a', dry_run=False)
        with self.assertRaises(PermissionError):
            await self.functions['admin_reconcile_job']('a', 'nonexistent')

    async def test_operator_retention_scoped_and_audited(self):
        self.actor = 'operator'
        answer = self.functions['admin_retention']('a')
        self.assertTrue(answer['dry_run'])
        with self.store.engine.connect() as db:
            self.assertGreater(db.scalar(select(func.count()).select_from(audit)), 0)
        with self.assertRaises(LookupError):
            self.functions['admin_retention']('unknown')
        with self.assertRaises(ValueError):
            self.functions['admin_retention']('')
