"""Authenticated finance tools and analytics of backend-downloaded reports only."""
from typing import Annotated, Literal

from pydantic import Field

from .finance_ops import FinanceOperations
from .report_analytics import analyze_report, REPORT_TYPES, SETTLEMENT_REPORTS
from .errors import Rejected
import base64


def register_finance_tools(safe_tool, subject, gateway):
    finance = FinanceOperations(gateway)

    @safe_tool()
    async def list_finance_transactions(payload: dict) -> dict:
        """Read one page of seller transactions; original currencies remain separate. Payload requires region ('NA', 'EU' or 'FE') and posted_after (ISO 8601, at most 180 days before posted_before); or a related_identifier_name ('FINANCIAL_EVENT_GROUP_ID' or 'ORDER_ID') with its related_identifier_value instead of dates. Optional: posted_before, marketplace_id, transaction_status, next_token. There is no max_results_per_page parameter: the provider returns a fixed page; page with next_token."""
        return await finance.list_transactions(subject(), payload)

    @safe_tool()
    async def list_financial_event_groups(payload: dict) -> dict:
        """Read one page of legacy financial event groups for this seller. Payload requires region ('NA', 'EU' or 'FE') and started_after (ISO 8601); started_before is optional and the range is at most 180 days."""
        return await finance.list_financial_event_groups(subject(), payload)

    @safe_tool()
    async def list_financial_events(payload: dict) -> dict:
        """Read one page of legacy financial events for this seller. Payload requires region ('NA', 'EU' or 'FE') and posted_after (ISO 8601); posted_before is optional and the range is at most 180 days."""
        return await finance.list_financial_events(subject(), payload)

    @safe_tool()
    async def list_financial_events_by_group(payload: dict) -> dict:
        """Read legacy financial events for one group under this seller's credentials. Payload requires region ('NA', 'EU' or 'FE') and event_group_id ('financial_event_group_id' and 'group_id' are accepted aliases). Optional: posted_after/posted_before (ISO 8601), max_results_per_page, next_token."""
        return await finance.list_financial_events_by_group(subject(), payload)

    @safe_tool()
    async def list_financial_events_by_order(payload: dict) -> dict:
        """Read legacy financial events for one order under this seller's credentials. Payload requires region ('NA', 'EU' or 'FE') and order_id (3-7-7 format). Optional: max_results_per_page, next_token."""
        return await finance.list_financial_events_by_order(subject(), payload)

    @safe_tool()
    async def analyze_seller_report(region: str, marketplace_id: str, report_id: str,
                                    section: Annotated[Literal['by_date', 'by_asin'], Field(
                                        description="Sales/traffic section: 'by_date' (default) returns daily sales, units, sessions and page views; 'by_asin' returns per-ASIN sales, units, sessions and page views for Detail Page Sales and Traffic, By Parent Item and By Child Item. Pass 'by_asin' whenever per-ASIN, Detail Page, By Parent or By Child numbers are asked for. Ignored for FBA returns and settlement reports.")] = 'by_date') -> dict:
        """Download and analyze a ready report. For sales/traffic reports, section 'by_asin' returns per-ASIN rows (Detail Page Sales and Traffic, By Parent Item, By Child Item); section 'by_date' (default) returns daily totals. Also analyzes FBA returns, MFN (seller-fulfilled) return requests, FBA reimbursements (by approval date), monthly storage fees (by month of charge, window enforced at month grain), removal orders (by request date), or settlement (a multi-marketplace settlement file is filtered to the requested marketplace's rows). AFN inventory and inventory planning are snapshots, not periods: they carry no request window and no per-SKU output, only aggregates. No pasted data; no refund inference."""
        if section not in ('by_date', 'by_asin'):
            raise ValueError('Invalid analysis section')
        who = subject()
        payload = {'region': region, 'marketplace_id': marketplace_id, 'report_id': report_id}
        report = await gateway.seller.get_report(who, payload)
        if report.get('reportType') not in REPORT_TYPES:
            raise Rejected('report_analytics_unsupported_report_type')
        if report.get('reportType') in SETTLEMENT_REPORTS:
            # Settlement files are multi-marketplace by construction: the
            # report list holds every marketplace in the account, and the
            # USA rows live inside the file. Exact-equality here would reject
            # every real settlement file, so containment is the fence and the
            # analyzer filters rows by marketplace-name.
            if marketplace_id not in (report.get('marketplaceIds') or []):
                raise Rejected('report_analytics_single_marketplace_required')
        elif report.get('marketplaceIds') != [marketplace_id]:
            raise Rejected('report_analytics_single_marketplace_required')
        if report.get('processingStatus') != 'DONE':
            raise Rejected('report_not_ready')
        downloaded = await gateway.seller.download_report(who, payload)
        if downloaded.get('encoding') == 'base64':
            # Real Amazon report files are not always UTF-8 (single-byte
            # bytes in free-text columns). The analyzer reads only ASCII
            # columns (return-date/quantity/reason for returns), so a
            # lossless Latin-1 decode cannot change its metrics; it only
            # affects ignored free text. Record the fallback openly
            # instead of failing with a misleading document-mismatch
            # (proven 31 Oct: a USA-only returns file failed exactly here).
            try:
                content = base64.b64decode(downloaded.get('content'), validate=True).decode('latin-1')
            except ValueError:
                raise Rejected('report_analytics_document_mismatch') from None
            downloaded = {**downloaded, 'encoding': 'utf-8', 'content': content}
            fallback_decode = True
        else:
            fallback_decode = False
        if (downloaded.get('encoding') != 'utf-8' or
                downloaded.get('report_id') != report_id or
                downloaded.get('report_type') != report['reportType'] or
                downloaded.get('report_document_id') != report.get('reportDocumentId')):
            raise Rejected('report_analytics_document_mismatch')
        result = analyze_report(report['reportType'], downloaded.get('content'), {
            'region': region, 'marketplace_id': marketplace_id,
            'data_start_time': report.get('dataStartTime'),
            'data_end_time': report.get('dataEndTime'),
            'sales_section': section,
        })
        if fallback_decode:
            result['warnings'] = [*result.get('warnings', []),
                                  'report_content_decoded_with_single_byte_fallback']
        result['source'].update({'provenance': 'authenticated_backend_report_download',
                                 'report_id': report_id,
                                 'report_document_id': downloaded['report_document_id']})
        return result
