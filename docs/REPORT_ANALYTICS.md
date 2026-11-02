# Downloaded report analytics

`report_analytics.analyze_report(report_type, text, context) -> dict` is a pure,
bounded parser for backend-downloaded report text. It does not fetch URLs, read
paths, evaluate expressions, or expose a model-facing pasted-report tool.
`finance_tools.analyze_seller_report` is the authenticated integration boundary.

## Supported Amazon reports

| Exact report type | Format | Amazon role(s) | Interpretation |
| --- | --- | --- | --- |
| `GET_SALES_AND_TRAFFIC_REPORT` | JSON | Brand Analytics | Ordered product sales, units, order items, sessions, page views and buy box percentage. This parser requires `DAY` granularity. |
| `GET_FBA_FULFILLMENT_CUSTOMER_RETURNS_DATA` | Tab-delimited flat file | Pricing, Amazon Fulfillment | Customer-returned items received at an Amazon fulfillment center. Counts are received quantities and report rows. |

Official references reviewed during implementation:

- [Amazon analytics report types](https://developer-docs.amazon.com/sp-api/docs/report-type-values-analytics)
- [Amazon FBA report types](https://developer-docs.amazon.com/sp-api/docs/report-type-values-fba)
- [Amazon sales and traffic JSON schema](https://github.com/amzn/selling-partner-api-models/blob/main/schemas/reports/sellerSalesAndTrafficReport.json)

The FBA report's documented columns include `return-date`, `quantity`, `reason`
and `customer-comments`. Its supported format is TSV; this parser rejects CSV,
XML, seller-fulfilled return report types and other unverified variants. A return
receipt is not a refund or return request. Amazon's sales report can be requested
with weekly/monthly granularity, which can expand dates; this implementation
rejects those granularities rather than relabeling their rows as daily data.

## Trusted context and provenance

Required context keys are `region` (`NA`, `EU` or `FE`), `marketplace_id`,
`data_start_time` and `data_end_time`. Optional keys are `pagination_complete`
(boolean) and `timezone` (marketplace time zone label). The server, rather than
the model or raw content, must supply this context from authorized report
metadata. Date strings or timezone-aware ISO timestamps are accepted; the date
portion is used without timezone conversion. Windows are inclusive report
calendar dates, limited to 732 days. The timezone label is descriptive and never
causes implicit date conversion.

The wrapper currently authorizes the seller and marketplace through
`SellerOperations.get_report`, requires a single matching marketplace and
`processingStatus == DONE`, then downloads through `SellerOperations.download_report`.
It checks the returned report ID, document ID, type and UTF-8 encoding against
the metadata before analysis. A created report request or pending report is not
an analyzed/completed result. Raw document URLs and text are not returned by the
analysis result.

For JSON sales reports, embedded report type, exact single-marketplace list and
period must also match the trusted context. Combined marketplace reports,
metadata mismatches, duplicate dates, out-of-window rows and unsupported
aggregations fail closed. FBA returns have no marketplace column in this
supported schema: attribution relies on the authenticated, single-marketplace
report metadata and download binding. Do not pass a multi-market report with
one chosen marketplace label.

The pure parser reports `live_account_verified: false`: offline parsing and
fixtures cannot establish live access. The wrapper adds authenticated download
provenance and report/document IDs. `data_freshness_and_finality` remains
`not_verified_by_parser`; a row for every requested day establishes row coverage,
not that a recent day is finalized or Amazon's metrics have finished updating.

## Result semantics

Sales output contains daily source metrics and `totals_for_observed_rows`.
`total_order_items` is not a distinct-order count. The date and ASIN sections are
alternative aggregations; only date rows are summed, preventing double counting.
B2B fields are not added to their inclusive totals. Monetary values use Decimal
arithmetic and serialize as decimal strings. Currency totals remain separate,
even if multiple codes occur in one document. No conversion or cross-market
aggregation occurs. Missing metrics remain `null`; empty sales rows do not become
zero sales. Money coverage is explicit. Buy box values remain daily source
percentages; no unweighted period average is invented. No organic-versus-advertising
attribution is inferred.

FBA returns output contains report-row counts, received quantities, daily
buckets and reason buckets. It does not claim distinct returns or orders, infer
refund amounts, subtract returns from sales, or deduplicate receipts using
unverified assumptions. Event reports omit zero-event days, so date coverage is
explicitly unverifiable even when rows exist. An empty event report means zero
observed report rows, not proof of a complete zero-return period.

Sales coverage lists missing requested dates. Incomplete or unprovided discovery
pagination produces a warning; parsing one known report does not establish that
all reports were discovered. The wrapper presently omits pagination/timezone,
so the result explicitly retains those unknowns. Callers must retain coverage,
source, metric basis, currency and warnings when presenting figures.

## Bounds and data minimization

Limits are 5,000,000 UTF-8 bytes, 10,000 rows per array/TSV, 128 fields per object
or TSV row, 16,384 characters per field, JSON depth 24, 500,000 traversed nodes,
and a bounded reporting window. Inputs exceeding bounds fail instead of silently
truncating. TSV row widths and headers are validated. JSON duplicate keys,
nonfinite values, invalid/inexact counts and oversized/excessively precise
numbers are rejected with fixed error codes that do not echo raw input.

Output is constructed from an allowlist of metrics. Raw rows, buyer fields,
order identifiers, product names, customer comments and unrecognized fields
never leave the parser. A fixed conservative list of familiar reason codes is
retained; all other values become `OTHER_OR_UNRECOGNIZED`, including free text and
spreadsheet formulas. This list is not represented as Amazon's exhaustive reason
enumeration. No formula execution or raw spreadsheet export occurs.

## Verification

Run the parser fixtures with the recovered dependency directory:

```sh
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_report_analytics.py -v
```

The fixtures cover exact decimal aggregation, separate currencies, daily metrics,
ASIN double-count prevention, missing dates/metrics, empty reports, provenance
mismatches, non-DAY granularity, duplicate dates/keys, nonfinite and invalid numbers,
resource bounds, TSV shape, PII exclusion and formula-like input. These are local
fixtures, not live Amazon acceptance evidence. Authenticated permissions, real
report generation/download, regional availability and delayed-data behavior
require separately authorized live acceptance testing.
