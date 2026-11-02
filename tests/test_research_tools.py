import functools
import inspect
import json
import unittest

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from seller_backend.errors import Retryable, Rejected, Blocked, UncertainWrite
from seller_backend.research_tools import RESEARCH_TOOL_NAMES, register_research_tools
from test_research_ops import (
    MARKET, FakeAds, FakeGateway, FakeSeller, catalog_item, fee_response, offers_response)


def make_harness(subject_value='alice'):
    """Mirror seller_backend.app.build_app's safe_tool() pattern on a test FastMCP."""
    mcp = FastMCP('Research Tools Test')
    calls = {'subject': []}

    def subject():
        calls['subject'].append(True)
        if subject_value is None:
            raise PermissionError('Authenticated subject required')
        return subject_value

    def safe_tool():
        def register(fn):
            if callable(getattr(fn, '__call__', None)) and inspect.iscoroutinefunction(fn):
                @functools.wraps(fn)
                async def wrapped(*args, **kwargs):
                    try:
                        return await fn(*args, **kwargs)
                    except Exception as exc:
                        raise safe_error(exc) from None
            else:
                @functools.wraps(fn)
                def wrapped(*args, **kwargs):
                    try:
                        return fn(*args, **kwargs)
                    except Exception as exc:
                        raise safe_error(exc) from None
            return mcp.tool()(wrapped)
        return register

    def safe_error(exc):
        if isinstance(exc, Retryable):
            return ToolError('Temporarily unavailable; retry after ' + str(round(exc.delay, 2)) + ' seconds.')
        if isinstance(exc, PermissionError):
            return ToolError('Access denied for this account.')
        if isinstance(exc, LookupError):
            return ToolError('Requested account resource is unavailable.')
        if isinstance(exc, UncertainWrite):
            return ToolError('Remote write outcome is uncertain; check job history before retrying.')
        if isinstance(exc, (Rejected, Blocked)):
            return ToolError('Operation blocked by provider access or account policy; check connection and job status.')
        if isinstance(exc, ValueError):
            return ToolError('Request validation failed; check the supplied fields and account configuration.')
        return ToolError('Operation failed safely; consult the administrator and job history.')

    return mcp, subject, safe_tool, calls


def make_gateway():
    items = {'B0AAAAAAAA': catalog_item('B0AAAAAAAA')}
    offers = {'B0AAAAAAAA': offers_response(['19.99', '24.50'])}
    fees = {'B0AAAAAAAA': fee_response('5.50')}
    seller = FakeSeller(items, offers, fees)
    return FakeGateway(seller, FakeAds())


def tool_text(result):
    """Unwrap FastMCP call_tool content blocks into parsed JSON."""
    if isinstance(result, list):
        return json.loads(result[0].text)
    if hasattr(result, 'content'):
        return json.loads(result.content[0].text)
    return json.loads(result)


class RegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_exactly_five_tools_registered(self):
        mcp, subject, safe_tool, _ = make_harness()
        before = {t.name for t in await mcp.list_tools()}
        register_research_tools(mcp, make_gateway(), subject, safe_tool)
        after = {t.name for t in await mcp.list_tools()}
        self.assertEqual(after - before, set(RESEARCH_TOOL_NAMES))
        self.assertEqual(len(RESEARCH_TOOL_NAMES), 5)

    async def test_tool_arguments_typed_and_no_snapshot(self):
        mcp, subject, safe_tool, _ = make_harness()
        register_research_tools(mcp, make_gateway(), subject, safe_tool)
        schemas = {t.name: t.inputSchema for t in await mcp.list_tools()}
        expected_required = {
            'research_product_opportunity': ['region', 'marketplace_id'],
            'analyze_competitor': ['region', 'marketplace_id', 'asin'],
            'compare_competitor_asins': ['region', 'marketplace_id', 'asins'],
            'calculate_product_profitability': ['region', 'marketplace_id', 'asin', 'currency',
                                                'price', 'landed_cost', 'inbound_cost'],
            'score_product_launch_opportunity': ['region', 'marketplace_id', 'asin'],
        }
        for name, required in expected_required.items():
            schema = schemas[name]
            self.assertEqual(sorted(schema['required']), sorted(required))
            self.assertNotIn('snapshot', schema['properties'])
            for prop in schema['properties'].values():
                self.assertTrue('type' in prop or 'anyOf' in prop, prop)

    async def test_authenticated_subject_used(self):
        mcp, subject, safe_tool, calls = make_harness()
        gateway = make_gateway()
        register_research_tools(mcp, gateway, subject, safe_tool)
        result = tool_text(await mcp.call_tool('analyze_competitor', {
            'region': 'NA', 'marketplace_id': MARKET, 'asin': 'B0AAAAAAAA'}))
        self.assertEqual(result['asin'], 'B0AAAAAAAA')
        self.assertTrue(calls['subject'])
        self.assertEqual(gateway.calls, ['ensure_market'])

    async def test_unauthenticated_subject_denied(self):
        mcp, subject, safe_tool, _ = make_harness(subject_value=None)
        register_research_tools(mcp, make_gateway(), subject, safe_tool)
        with self.assertRaises(ToolError) as ctx:
            await mcp.call_tool('analyze_competitor', {
                'region': 'NA', 'marketplace_id': MARKET, 'asin': 'B0AAAAAAAA'})
        self.assertIn('Access denied', str(ctx.exception))

    async def test_safe_tool_error_mapping(self):
        mcp, subject, safe_tool, _ = make_harness()
        register_research_tools(mcp, make_gateway(), subject, safe_tool)
        with self.assertRaises(ToolError) as ctx:
            await mcp.call_tool('analyze_competitor', {
                'region': 'NA', 'marketplace_id': MARKET, 'asin': 'bad'})
        self.assertIn('Request validation failed', str(ctx.exception))

    async def test_all_five_tools_callable(self):
        mcp, subject, safe_tool, _ = make_harness()
        register_research_tools(mcp, make_gateway(), subject, safe_tool)
        out = tool_text(await mcp.call_tool('research_product_opportunity', {
            'region': 'NA', 'marketplace_id': MARKET, 'keywords': ['widget']}))
        self.assertEqual(out['candidate_count'], 1)
        out = tool_text(await mcp.call_tool('calculate_product_profitability', {
            'region': 'NA', 'marketplace_id': MARKET, 'asin': 'B0AAAAAAAA',
            'currency': 'USD', 'price': '29.99', 'landed_cost': '10.00',
            'inbound_cost': '2.50'}))
        self.assertEqual(out['contribution'], '11.99')
        out = tool_text(await mcp.call_tool('score_product_launch_opportunity', {
            'region': 'NA', 'marketplace_id': MARKET, 'asin': 'B0AAAAAAAA',
            'price': '29.99', 'currency': 'USD', 'cost': '10.00'}))
        self.assertIsNotNone(out['score'])

    async def test_duplicate_compare_rejected_via_tool(self):
        mcp, subject, safe_tool, _ = make_harness()
        register_research_tools(mcp, make_gateway(), subject, safe_tool)
        with self.assertRaises(ToolError):
            await mcp.call_tool('compare_competitor_asins', {
                'region': 'NA', 'marketplace_id': MARKET,
                'asins': ['B0AAAAAAAA', 'B0AAAAAAAA']})

    def test_registration_requires_all_arguments(self):
        mcp, subject, safe_tool, _ = make_harness()
        with self.assertRaises(ValueError):
            register_research_tools(None, make_gateway(), subject, safe_tool)
        with self.assertRaises(ValueError):
            register_research_tools(mcp, None, subject, safe_tool)


if __name__ == '__main__':
    unittest.main()
