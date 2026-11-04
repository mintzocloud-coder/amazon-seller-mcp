import asyncio
import unittest

from mcp.server.fastmcp import FastMCP

from seller_backend.category_tools import CATEGORY_TOOL_NAMES, register_category_tools
from test_category_ops import FakeGateway, FakeSeller, catalog_item, offers_response


def make_tools():
    items = {'B000000001': catalog_item('B000000001', rank=5, brand='Acme')}
    offers = {'B000000001': offers_response(['10.00'], ['S1'])}
    gateway = FakeGateway(FakeSeller(items, offers))
    mcp = FastMCP('Category Tools Test')

    def subject():
        return 'alice'

    def safe_tool():
        def register(fn):
            return mcp.tool()(fn)
        return register

    register_category_tools(mcp, gateway, subject, safe_tool)
    return mcp


class CategoryToolsTests(unittest.TestCase):
    def test_six_tools_registered_with_schemas(self):
        mcp = make_tools()
        tools = asyncio.run(mcp.list_tools())
        names = sorted(t.name for t in tools)
        self.assertEqual(names, sorted(CATEGORY_TOOL_NAMES))
        by_name = {t.name: t for t in tools}
        self.assertIn('marketplace_id', by_name['research_amazon_category'].inputSchema['properties'])
        self.assertIn('category', by_name['research_amazon_category'].inputSchema['required'])
        self.assertIn('keywords', by_name['research_amazon_keywords'].inputSchema['required'])
        for tool in tools:
            # Phase 2 tools say UNAVAILABLE; the Phase 3 import tool says
            # NEVER live — both are the same honesty rule in different words.
            self.assertTrue('UNAVAILABLE' in tool.description or 'NEVER live' in tool.description,
                            tool.name)


if __name__ == '__main__':
    unittest.main()
