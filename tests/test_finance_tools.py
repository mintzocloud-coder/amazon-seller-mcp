"""Offline registration and authenticated provenance boundaries."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from seller_backend.errors import Rejected
from seller_backend.finance_tools import register_finance_tools
from seller_backend.report_analytics import RETURNS_REPORT


class FinanceToolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.registered = {}
        self.who = 'alice'
        def subject():
            if self.who is None:
                raise PermissionError('Authentication required')
            return self.who
        def safe_tool():
            def register(fn):
                self.registered[fn.__name__] = fn
                return fn
            return register
        self.report = {'reportId': 'report-1', 'reportType': RETURNS_REPORT,
                       'marketplaceIds': ['ATVPDKIKX0DER'], 'processingStatus': 'DONE',
                       'reportDocumentId': 'doc-1', 'dataStartTime': '2026-01-01',
                       'dataEndTime': '2026-01-02'}
        self.download = {'report_id': 'report-1', 'report_type': RETURNS_REPORT,
                         'report_document_id': 'doc-1', 'encoding': 'utf-8',
                         'content': 'return-date\tquantity\treason\n2026-01-01\t2\tDEFECTIVE\n'}
        self.gateway = SimpleNamespace(request=AsyncMock(return_value={'payload': {'transactions': []}}),
            seller=SimpleNamespace(get_report=AsyncMock(return_value=self.report),
                                   download_report=AsyncMock(return_value=self.download)))
        register_finance_tools(safe_tool, subject, self.gateway)

    async def analyze(self):
        return await self.registered['analyze_seller_report']('NA', 'ATVPDKIKX0DER', 'report-1')

    async def test_registration_and_each_invocation_resolves_authenticated_subject(self):
        self.assertEqual(len(self.registered), 6)
        payload = {'region': 'NA', 'related_identifier_name': 'ORDER_ID',
                   'related_identifier_value': '123-1234567-1234567'}
        for who in ('alice', 'bob'):
            self.who = who
            await self.registered['list_finance_transactions'](payload)
            self.assertEqual(self.gateway.request.call_args.args[0], who)
        self.who = None
        with self.assertRaises(PermissionError):
            await self.analyze()
        self.gateway.seller.get_report.assert_not_awaited()

    async def test_backend_context_content_and_provenance(self):
        result = await self.analyze()
        self.assertEqual(result['quantity_received'], 2)
        self.assertEqual(result['source']['provenance'], 'authenticated_backend_report_download')
        self.assertEqual(self.gateway.seller.get_report.call_args.args[0], 'alice')
        self.assertEqual(self.gateway.seller.download_report.call_args.args[0], 'alice')
        self.assertIsNone(result['refund_amount'])
        self.assertNotIn('content', result)

    async def test_unready_combined_or_unsupported_report_never_downloaded(self):
        for change in ({'processingStatus': 'IN_PROGRESS'}, {'marketplaceIds': ['ATVPDKIKX0DER', 'OTHER']},
                       {'reportType': 'OTHER'}):
            self.gateway.seller.get_report.return_value = {**self.report, **change}
            with self.assertRaises(Rejected):
                await self.analyze()
        self.gateway.seller.download_report.assert_not_awaited()

    async def test_document_change_and_nontext_rejected(self):
        for change in ({'report_document_id': 'other'}, {'report_type': 'OTHER'},
                       {'report_id': 'other'}, {'encoding': 'base64'}):
            self.gateway.seller.download_report.return_value = {**self.download, **change}
            with self.assertRaises(Rejected):
                await self.analyze()

    async def test_non_utf8_content_uses_single_byte_fallback(self):
        import base64
        raw = ('return-date\tquantity\treason\tproduct-name\n'
               '2026-01-01\t2\tDEFECTIVE\tcaf\xe9\n').encode('latin-1')
        self.gateway.seller.download_report.return_value = {
            **self.download, 'encoding': 'base64',
            'content': base64.b64encode(raw).decode('ascii')}
        result = await self.analyze()
        self.assertEqual(result['quantity_received'], 2)
        self.assertIn('report_content_decoded_with_single_byte_fallback', result['warnings'])

    async def test_settlement_multi_marketplace_contained_not_exact(self):
        from seller_backend.report_analytics import SETTLEMENT_REPORT_V2
        from tests.test_report_analytics import settlement_text
        self.gateway.seller.get_report.return_value = {
            'reportId': 'report-1', 'reportType': SETTLEMENT_REPORT_V2,
            'marketplaceIds': ['ATVPDKIKX0DER', 'A2EUQ1WTGCTBG2', 'A1AM78C64UM0Y8',
                               'A2ZV50J4W1RKNI', 'A1MQXOICRS2Z7M', 'A16F3NS8AD5QYS',
                               'AHRY1CZE9ZY4H', 'A3H6HPSLHAK3XG'],
            'processingStatus': 'DONE', 'reportDocumentId': 'doc-1',
            'dataStartTime': '2026-01-01', 'dataEndTime': '2026-01-02'}
        self.gateway.seller.download_report.return_value = {
            'report_id': 'report-1', 'report_type': SETTLEMENT_REPORT_V2,
            'report_document_id': 'doc-1', 'encoding': 'utf-8', 'content': settlement_text()}
        result = await self.analyze()
        self.assertEqual(result['filtered_rows'], 3)
        self.assertEqual(result['totals_by_currency'], [{'currency': 'USD', 'amount': '31.00', 'rows': 3}])
        self.gateway.seller.get_report.return_value = {
            **self.gateway.seller.get_report.return_value,
            'marketplaceIds': ['A2EUQ1WTGCTBG2']}
        with self.assertRaises(Rejected):
            await self.analyze()

    async def test_sales_section_by_asin_reaches_asin_parser(self):
        import json
        from tests.test_report_analytics import asin_payload
        self.gateway.seller.get_report.return_value = {
            'reportId': 'report-1', 'reportType': 'GET_SALES_AND_TRAFFIC_REPORT',
            'marketplaceIds': ['ATVPDKIKX0DER'], 'processingStatus': 'DONE',
            'reportDocumentId': 'doc-1', 'dataStartTime': '2026-01-01', 'dataEndTime': '2026-01-02'}
        self.gateway.seller.download_report.return_value = {
            'report_id': 'report-1', 'report_type': 'GET_SALES_AND_TRAFFIC_REPORT',
            'report_document_id': 'doc-1', 'encoding': 'utf-8',
            'content': json.dumps(asin_payload())}
        result = await self.registered['analyze_seller_report']('NA', 'ATVPDKIKX0DER', 'report-1', 'by_asin')
        self.assertEqual(result['asin_rows'], 3)
        self.assertEqual(result['asin_granularity'], 'PARENT')
        with self.assertRaises(ValueError):
            await self.registered['analyze_seller_report']('NA', 'ATVPDKIKX0DER', 'report-1', 'weekly')

    async def test_sales_section_default_returns_by_date_rows_not_asin_rows(self):
        import json
        from tests.test_report_analytics import asin_payload
        self.gateway.seller.get_report.return_value = {
            'reportId': 'report-1', 'reportType': 'GET_SALES_AND_TRAFFIC_REPORT',
            'marketplaceIds': ['ATVPDKIKX0DER'], 'processingStatus': 'DONE',
            'reportDocumentId': 'doc-1', 'dataStartTime': '2026-01-01', 'dataEndTime': '2026-01-02'}
        self.gateway.seller.download_report.return_value = {
            'report_id': 'report-1', 'report_type': 'GET_SALES_AND_TRAFFIC_REPORT',
            'report_document_id': 'doc-1', 'encoding': 'utf-8',
            'content': json.dumps(asin_payload())}
        result = await self.analyze()
        self.assertIn('daily', result)
        self.assertNotIn('asin_rows', result)

    async def test_analyze_tool_schema_exposes_section_enum_and_guidance(self):
        import functools
        from mcp.server.fastmcp import FastMCP
        fn = self.registered['analyze_seller_report']

        @functools.wraps(fn)
        async def wrapped(*args, **kwargs):
            return await fn(*args, **kwargs)

        mcp = FastMCP('probe', stateless_http=True, json_response=True)
        mcp.tool()(wrapped)
        tools = await mcp.list_tools()
        schema = [t for t in tools if t.name == 'analyze_seller_report'][0].inputSchema
        section = schema['properties']['section']
        self.assertEqual(section['enum'], ['by_date', 'by_asin'])
        self.assertEqual(section['default'], 'by_date')
        self.assertIn('by_asin', section['description'])
        self.assertIn('Detail Page', section['description'])
        self.assertNotIn('section', schema['required'])
