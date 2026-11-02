"""Operator onboarding approval must not provision identities or connect tokens."""
import unittest
from cryptography.fernet import Fernet
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from sqlalchemy import func,select
from seller_backend.store import Store,identities,connections,audit
from seller_backend.onboarding import onboarding_metadata,verified_sellers


class OnboardingToolsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store=Store('sqlite:///:memory:',Fernet.generate_key())
        self.addCleanup(self.store.engine.dispose);self.store.initialize()
        onboarding_metadata.create_all(self.store.engine)
        self.store.provision('operator','operator-company',True)
        self.store.provision('alice','company-a');self.store.provision('bob','company-b')
        self.actor='alice';self.subject_calls=0;self.functions={};self.mcp=FastMCP('onboarding-test')
        def safe_tool():
            def decorate(fn):
                self.functions[fn.__name__]=fn
                return self.mcp.tool()(fn)
            return decorate
        def subject():
            self.subject_calls+=1;self.store.identity(self.actor)
            return self.actor
        from seller_backend.onboarding_tools import register_onboarding_tools
        register_onboarding_tools(safe_tool,subject,self.store)

    def count_bindings(self):
        with self.store.engine.connect() as db:return db.scalar(select(func.count()).select_from(verified_sellers))

    def identities(self):
        with self.store.engine.connect() as db:return [dict(row) for row in db.execute(select(identities).order_by(identities.c.subject)).mappings()]

    async def test_discovery_requires_explicit_verification_and_no_caller_actor_or_credential(self):
        tools=await self.mcp.list_tools();self.assertEqual(len(tools),1)
        tool=tools[0];self.assertEqual(tool.name,'admin_approve_seller')
        self.assertEqual(set(tool.inputSchema['required']),{'company','region','seller_id','ownership_verified'})
        self.assertEqual(set(tool.inputSchema['properties']),{'company','region','seller_id','ownership_verified'})
        self.assertEqual(tool.inputSchema['properties']['ownership_verified']['type'],'boolean')
        self.assertNotIn('default',tool.inputSchema['properties']['ownership_verified'])

    async def test_nonoperator_and_unknown_identity_cannot_approve(self):
        before=self.identities()
        for actor in ['alice','bob','unknown']:
            self.actor=actor
            with self.subTest(actor=actor),self.assertRaises(PermissionError):
                self.functions['admin_approve_seller']('company-a','NA','seller-a',True)
        self.assertEqual(self.count_bindings(),0);self.assertEqual(self.identities(),before)

    async def test_authenticated_subject_resolves_before_false_flag_validation(self):
        self.actor='unknown'
        with self.assertRaises(PermissionError):
            self.functions['admin_approve_seller']('company-a','NA','seller-a',False)
        self.assertEqual(self.subject_calls,1);self.assertEqual(self.count_bindings(),0)

    async def test_operator_must_supply_exact_true_and_false_does_not_write(self):
        self.actor='operator';before=self.identities()
        for flag in [False,None,1,'true',{},[]]:
            with self.subTest(flag=flag),self.assertRaises(ValueError):
                self.functions['admin_approve_seller']('company-a','NA','seller-a',flag)
        self.assertEqual(self.count_bindings(),0);self.assertEqual(self.identities(),before)
        with self.store.engine.connect() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(audit)),0)

    async def test_actual_mcp_validation_does_not_coerce_nonboolean_attestation(self):
        self.actor='operator'
        for flag in ['true',1]:
            with self.subTest(flag=flag),self.assertRaises(ToolError):
                await self.mcp.call_tool('admin_approve_seller',{'company':'company-a','region':'NA','seller_id':'seller-a','ownership_verified':flag})
        self.assertEqual(self.count_bindings(),0)

    async def test_valid_operator_approval_is_exact_idempotent_audited_without_membership_or_connection(self):
        self.actor='operator';before=self.identities()
        result=self.functions['admin_approve_seller']('company-a','NA','seller-a',True)
        self.assertEqual(result,{'status':'seller_approved','company':'company-a','region':'NA','seller_id':'seller-a','oauth_connection_required':True})
        self.functions['admin_approve_seller']('company-a','NA','seller-a',True)
        self.assertEqual(self.count_bindings(),1);self.assertEqual(self.identities(),before)
        with self.store.engine.connect() as db:
            row=db.execute(select(verified_sellers)).mappings().one()
            self.assertEqual((row['company'],row['region'],row['seller_id'],row['verified_by']),('company-a','NA','seller-a','operator'))
            self.assertEqual(db.scalar(select(func.count()).select_from(connections)),0)
            self.assertEqual(db.scalar(select(audit.c.action)),'company.seller_verified')
        self.assertFalse(self.store.identity('alice')['admin'])

    async def test_approved_binding_is_immutable_and_one_company_per_region(self):
        self.actor='operator';fn=self.functions['admin_approve_seller']
        fn('company-a','NA','seller-a',True)
        # Multi-seller (31 Oct 2026): a second seller for the same
        # company+region is a new binding, not a replacement refusal.
        fn('company-a','NA','replacement',True)
        self.assertEqual(self.count_bindings(),2)
        with self.assertRaises(ValueError):fn('company-b','NA','seller-a',True)
        self.assertEqual(self.count_bindings(),2)
        with self.assertRaises(LookupError):fn('missing','NA','seller-x',True)

    async def test_registration_itself_does_not_resolve_subject_or_touch_store(self):
        from seller_backend.onboarding_tools import register_onboarding_tools
        functions={}
        def register():
            def decorate(fn):functions[fn.__name__]=fn;return fn
            return decorate
        def forbidden_subject():self.fail('registration must not authenticate or perform a real action')
        register_onboarding_tools(register,forbidden_subject,object())
        self.assertEqual(set(functions),{'admin_approve_seller'})
