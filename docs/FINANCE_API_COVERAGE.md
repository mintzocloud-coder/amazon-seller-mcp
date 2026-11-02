# Finances API coverage

Verified against Amazon's current public references and official model on 2026-10-25; integrated Gateway tests rechecked on 2026-10-26. This module performs seller-scoped **GET reads only**. The authenticated subject selects the connected company credentials through Gateway; no caller company, seller, credentials, destination, headers, or arbitrary operation is accepted.

| Python method (`async`, arguments `subject, payload: dict`) | Amazon operation and exact path | Default requests/sec; burst |
| --- | --- | --- |
| `list_transactions` | `listTransactions`, `/finances/2024-06-19/transactions` | 0.5; 10 |
| `list_financial_event_groups` | `listFinancialEventGroups`, `/finances/v0/financialEventGroups` | 0.5; 30 |
| `list_financial_events` | `listFinancialEvents`, `/finances/v0/financialEvents` | 0.5; 30 |
| `list_financial_events_by_group` | `listFinancialEventsByGroupId`, `/finances/v0/financialEventGroups/{eventGroupId}/financialEvents` | 0.5; 30 |
| `list_financial_events_by_order` | `listFinancialEventsByOrderId`, `/finances/v0/orders/{orderId}/financialEvents` | 0.5; 30 |

`FinanceOperations(gateway)` exports these methods. `operation_descriptor(method, path)` returns fresh read-only descriptors for precisely these GET paths, otherwise `None`. Quotas are marked `documented_default`; they are not promises of account-specific or application throughput.

All payloads require `region` (`NA`, `EU`, `FE`). Finance and Accounting authorizes all five operations in all three regions. Amazon also documents the Account Information Service Provider role for the first three legacy operations in EU, and Amazon Fulfillment for legacy listFinancialEvents in NA/FE. Role authorization is enforced by Amazon; the local adapter does not fabricate a role grant.

## Typed filters

| Method | Allowed additional fields | Wire query names |
| --- | --- | --- |
| `list_transactions` | `posted_after`, `posted_before`, optional `marketplace_id`, `transaction_status`, paired `related_identifier_name` / `related_identifier_value`, `next_token` | `postedAfter`, `postedBefore`, `marketplaceId`, `transactionStatus`, `relatedIdentifierName`, `relatedIdentifierValue`, `nextToken` |
| `list_financial_event_groups` | required `started_after`, optional `started_before`, `max_results_per_page`, `next_token` | `FinancialEventGroupStartedAfter`, `FinancialEventGroupStartedBefore`, `MaxResultsPerPage`, `NextToken` |
| `list_financial_events` | required `posted_after`, optional `posted_before`, `max_results_per_page`, `next_token` | `PostedAfter`, `PostedBefore`, `MaxResultsPerPage`, `NextToken` |
| `list_financial_events_by_group` | required `event_group_id`, optional `posted_after`, `posted_before`, `max_results_per_page`, `next_token` | ID in path; `PostedAfter`, `PostedBefore`, `MaxResultsPerPage`, `NextToken` |
| `list_financial_events_by_order` | required `order_id`, optional `max_results_per_page`, `next_token` | ID in path; `MaxResultsPerPage`, `NextToken` |

Current transactions require either `posted_after` or a paired related identifier. The only supported related identifier names are `ORDER_ID` and `FINANCIAL_EVENT_GROUP_ID`; the latter identifier is restricted locally to 1–256 ASCII letters, digits, underscores or hyphens. Amazon order IDs use exactly the documented `3-7-7` digits format. Transaction statuses are `DEFERRED`, `RELEASED`, `DEFERRED_RELEASED`.

Timestamps require an explicit timezone and complete ISO 8601 date and time, must be more than two minutes old, and any end requires a start. Ranges must be positive and at most 180 days, including the implicit current upper bound when end is omitted. This deliberately rejects broad requests Amazon would answer with empty data. For older starts supply an explicit end. Group reads with no date filters use the Amazon group bound; Amazon documents a two-year group history limit.

Legacy page sizes are integers 1–100 (booleans rejected). The current API does **not** expose a documented page size parameter despite mentioning it in token prose, so this adapter rejects it. Opaque tokens are bounded to 8192 characters without whitespace or controls. They are forwarded unchanged in encoded query parameters and never used as credentials or local cache keys. Repeat all original filters with a next token; empty pages can still carry a token.

Marketplace ID is optional **only for current transactions**. When supplied, it is checked with `Gateway.ensure_market` before the finance request. Omitting it queries the connected seller across marketplaces. Amazon specifically says US MFN retrieval must omit this filter; the adapter adds a scope warning. A marketplace ID never selects a different seller connection.

## Response and safety behavior

Every method returns `{api_version, region, data, next_token, warnings, provider_warnings}`. `data` is a copied Amazon `payload`; current `nextToken` and legacy `NextToken` are preserved both there and in `next_token`. Top-level provider warnings are preserved separately. Informational warnings explain data lag, pagination, currencies, and legacy deferred-event limitations.

There are no cross-company caches, balances, currency conversions, rollups, reconciliation claims, unrestricted buyer data options, restricted-data token requests, downloads, or mutations. Raw provider monetary amounts and their currency codes stay together. Current transaction seller metadata, when present, is checked against the authenticated subject's active connection in the response region. Amazon remains responsible for ownership authorization of order/group IDs and pagination tokens under the selected seller credentials. The adapter does not claim it can independently verify origin of an opaque Amazon cursor.

Response bodies are bounded to 10 MiB, malformed envelopes fail closed, and current transaction collection and metadata shapes are validated. Provider Rejected/Retryable exceptions become fixed safe finance codes; raw error bodies are not returned. No follow-up calls expand PII or fetch further pages.

## Sources and deliberate gaps

- [Current Amazon Finances guide, versions and roles](https://developer-docs.amazon/sp-api/docs/finances-api): explicitly lists v2024-06-19 as current and v0 as a legacy version, with active v0 use cases and role tables. Legacy coverage is supported by these current official references, rather than an archived SDK.
- [listTransactions reference](https://developer-docs.amazon/sp-api/reference/listtransactions): current path, query names, identifier filters, statuses, 0.5/10 plan, optional marketplace and US MFN restriction.
- [Official current OpenAPI model](https://github.com/amzn/selling-partner-api-models/blob/main/models/finances-api-model/finances_2024-06-19.json): response payload and transaction schema, including sellingPartnerMetadata and nextToken.
- [listFinancialEventGroups](https://developer-docs.amazon/sp-api/reference/listfinancialeventgroups): legacy group query names and 0.5/30 plan.
- [listFinancialEvents](https://developer-docs.amazon/sp-api/reference/listfinancialevents): legacy range queries and deferred-event behavior.
- [listFinancialEventsByGroupId](https://developer-docs.amazon/sp-api/reference/listfinancialeventsbygroupid): exact group path, optional dates, two-year history, 0.5/30 plan.
- [listFinancialEventsByOrderId](https://developer-docs.amazon/sp-api/reference/listfinancialeventsbyorderid): exact order path, 3-7-7 ID and pagination.

The current guide also lists `listBalances` and `listSummary`; these are deliberately outside this transactions/events module. No wallet transfers, finance invoices, remittances or write APIs are exposed. Fixture integration covers the production Gateway descriptor chain → Amazon transport behavior with MockTransport only, with no descriptor dispatch patch, including all five operations, separate tenant refresh/access tokens and rejection of foreign seller metadata. No live Amazon requests or cloud mutations are used by tests.

Run: `PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_finance_ops.py -v`.

## MCP registration and report analytics

`register_finance_tools(safe_tool, subject, gateway)` in `finance_tools.py` registers five finance readers and `analyze_seller_report(region, marketplace_id, report_id)`. Each invocation resolves the authenticated subject afresh. The application supplies its sanitizing tool decorator; callers cannot pass a subject or company override.

The analytics tool retrieves provider report metadata, requires a supported DONE report attributed to exactly the requested marketplace, and downloads through the backend's existing bounded, allowlisted report downloader. It verifies the downloaded document identity against the fetched metadata. Period and report type come from Amazon metadata; no pasted content, caller-provided period, or caller assertion of completeness is accepted. Results identify `authenticated_backend_report_download` provenance and preserve incomplete/unverified discovery and timezone warnings. This provenance does not assert a deployment-wide live-account acceptance test. Returns quantities describe items received at fulfillment centers, not refund amounts or distinct return requests. Monetary sums remain separated by currency and exact through all supported decimal digits, independent of the ambient Python Decimal precision.
