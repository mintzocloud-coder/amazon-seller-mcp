# Seller API coverage

Verified against Amazon primary documentation on 25 October 2026. This document describes the `SellerOperations` adapters and their current Gateway integration. It is not a claim of full SP-API parity or live Amazon acceptance.

The authenticated MCP `seller_data(operation, payload)` tool dispatches only the ten named methods below. Every payload requires `region` (`NA`, `EU`, or `FE`) and `marketplace_id`. The backend derives company and regional seller credentials from the authenticated subject; payloads cannot choose a company, seller credential, transport destination, report type classification, RDT, or presigned URL. All adapters call `ensure_market` before SP-API reads. Orders and report records are checked against the requested marketplace before return.

## Operations and default quotas

Rates are requests per second; burst is the token bucket capacity. These are Amazon's documented operation defaults, not guaranteed live account limits. Gateway uses exact method/path descriptors and maintains account/application buckets. Dynamic response-header quota adjustment is not implemented.

| Adapter | Amazon operation/version | Method and path | Default rate/burst | Eligible role example; limits |
| --- | --- | --- | --- | --- |
| `search_orders` | `searchOrders`, 2026-01-01 | `GET /orders/2026-01-01/orders` | 0.0056 / 20 | Product Listing is one eligible role. One selected marketplace, exactly one created/updated range, 1–100 rows per page. |
| `get_order` | `getOrder`, 2026-01-01 | `GET /orders/2026-01-01/orders/{orderId}` | 0.5 / 30 | Product Listing is one eligible role. Returned `salesChannel.marketplaceId` must match. |
| `search_catalog` | `searchCatalogItems`, 2022-04-01 | `GET /catalog/2022-04-01/items` | 2 / 2 | Product Listing. Keywords or 1–20 identifiers, one marketplace, 1–20 rows per page. |
| `get_catalog_item` | `getCatalogItem`, 2022-04-01 | `GET /catalog/2022-04-01/items/{asin}` | 2 / 2 | Product Listing. Ten-character uppercase ASIN, one marketplace. |
| `get_item_offers` | `getItemOffers`, pricing v0 | `GET /products/pricing/v0/items/{Asin}/offers` | 0.5 / 1 | Pricing or Product Listing. Condition and Consumer/Business customer type validated. |
| `estimate_fees` | `getMyFeesEstimateForASIN`, fees v0 | `POST /products/fees/v0/items/{Asin}/feesEstimate` | 1 / 2 | Product Listing is one eligible role. Nonnegative finite bounded amounts, currency, correlation identifier, fulfillment flag. This POST is a read-only estimate. |
| `list_reports` | `getReports`, 2021-06-30 | `GET /reports/2021-06-30/reports` | 0.0222 / 10 | Report-type-dependent roles. 1–10 supported report types, 1–100 rows; next-token page requests contain only the token. |
| `get_report` | `getReport`, 2021-06-30 | `GET /reports/2021-06-30/reports/{reportId}` | 2 / 15 | Report-type-dependent roles. Seller credentials scope the ID; response ID/market/type are rechecked. |
| `get_report_document` | `getReportDocument`, 2021-06-30 | `GET /reports/2021-06-30/documents/{reportDocumentId}` | 0.0167 / 15 | Report-type-dependent roles and RDT only for restricted types. Fetches metadata through the caller's report ID, requires `DONE`, returns no signed URL. |
| `download_report` | Composition of `getReport`, `getReportDocument`, HTTPS download | Same API paths, then exact allowlisted storage host | API quotas above | Returns bounded content in memory. No caller-supplied document ID or URL. |

`Gateway.request_restricted` obtains an RDT with `POST /tokens/2021-03-01/restrictedDataToken` (default 1 / 10), requesting a single exact report document `GET` path. It then uses that RDT as the SP-API access token. No wildcard, delegated application, or caller-selected data elements are sent. Amazon must approve the restricted role; unavailable grants fail closed.

Orders v2026-01-01 supports these optional datasets here: `PROCEEDS`, `EXPENSE`, `PROMOTION`, `CANCELLATION`, `FULFILLMENT`, `PACKAGES`. Buyer, recipient, tax, payment, and fulfillment-order datasets are not exposed by this adapter. Unexpected top-level buyer/recipient data is rejected. This deliberately limited adapter does not claim general Orders PII support.

## Payload fields

All field names below are in addition to `region` and `marketplace_id`; unknown fields are rejected. Pagination is explicit, one response page per call. Amazon tokens must be reused with the originating filters; this adapter does not invent or auto-follow pagination tokens.

| Method | Required fields | Optional fields |
| --- | --- | --- |
| `search_orders` | Exactly one of `created_after`, `updated_after` | Matching `created_before`/`updated_before`, `statuses`, `fulfilled_by`, `page_size`, `pagination_token`, `included_data` |
| `get_order` | `order_id` | `included_data` |
| `search_catalog` | Exactly one of `keywords`, `identifiers`; `identifier_type` with identifiers | `included_data`, `locale`, `page_size`, `page_token` |
| `get_catalog_item` | `asin` | `included_data`, `locale` |
| `get_item_offers` | `asin` | `condition` (default `New`), `customer_type` (default `Consumer`) |
| `estimate_fees` | `asin`, `currency`, `price`, `amazon_fulfilled`, `identifier` | `shipping` |
| `list_reports` | `report_types`, or `next_token` alone | With report types: `statuses`, `page_size`, `created_since`, `created_until` |
| `get_report`, `get_report_document`, `download_report` | `report_id` | None |

Catalog identifier types are `ASIN`, `EAN`, `GTIN`, `ISBN`, `JAN`, `MINSAN`, `UPC`. SKU search is unavailable until the backend supplies its verified seller ID. Vendor-only datasets are unavailable. Catalog datasets otherwise include attributes, classifications, dimensions, identifiers, images, product types, relationships, sales ranks, and summaries.

## Supported report classifications

The code's `REPORT_TYPES` registry is the authoritative allowlist. Unknown report types fail closed, including on report-list responses. A type's appearance under a restricted role does not itself make that report restricted: only Amazon's report-type restriction classification determines the RDT requirement.

| Report types | Restricted document/RDT? | Required role alternatives or specific role | Region |
| --- | --- | --- | --- |
| `GET_FLAT_FILE_OPEN_LISTINGS_DATA`, `GET_MERCHANT_LISTINGS_ALL_DATA`, `GET_MERCHANT_LISTINGS_DATA`, `GET_MERCHANT_LISTINGS_DATA_BACK_COMPAT`, `GET_MERCHANT_LISTINGS_DATA_LITE`, `GET_MERCHANT_LISTINGS_DATA_LITER`, `GET_MERCHANT_CANCELLED_LISTINGS_DATA` | No | Inventory and Order Tracking, Pricing, Product Listing, or Direct to Consumer Shipping (Restricted) | NA/EU/FE |
| `GET_MERCHANT_LISTINGS_INACTIVE_DATA` | No | Inventory and Order Tracking, Pricing, or Product Listing | NA/EU/FE |
| `GET_MERCHANTS_LISTINGS_FYP_REPORT` | No | Product Listing | NA/EU/FE |
| `GET_FLAT_FILE_ACTIONABLE_ORDER_DATA_SHIPPING`, `GET_ORDER_REPORT_DATA_SHIPPING`, `GET_FLAT_FILE_ORDER_REPORT_DATA_SHIPPING` | Yes | Direct to Consumer Shipping (Restricted) | NA/EU/FE |
| `GET_ORDER_REPORT_DATA_INVOICING`, `GET_FLAT_FILE_ORDER_REPORT_DATA_INVOICING` | Yes | Tax Invoicing (Restricted) | EU |
| `GET_ORDER_REPORT_DATA_TAX`, `GET_FLAT_FILE_ORDER_REPORT_DATA_TAX` | Yes | Tax Remittance (Restricted) | NA |

These adapters retrieve existing reports; they do not add report schedules. Existing `request_report` creation is a separate workflow and can request types outside this download allowlist. Such reports remain unavailable through the new document adapter until their classifications are verified and registered.

## Report download controls

`REPORT_DOWNLOAD_HOSTS` is an operator-managed comma-separated exact-host allowlist. It defaults empty, which blocks downloads. A configured hostname must also match a supported public AWS S3 or CloudFront storage format; arbitrary DNS names, IP literals, alternate numeric IP forms, wildcard names, and suffix lookalikes are rejected. Only the authenticated `getReportDocument` URL may be downloaded. HTTPS is required; credentials in URLs, explicit ports, fragments, control characters, backslashes, and redirects are rejected.

The downloader constructs a separate unauthenticated HTTPX client with proxy environment settings disabled. It sends no Amazon access token, RDT, authorization header, or cookie to storage. It requests identity encoding and reads raw bytes, so automatic HTTP content decompression cannot bypass limits. Defaults are 2 MiB wire bytes, 8 MiB decoded bytes, a 100:1 compression ratio, and a 30-second total download deadline. Constructor limits are bounded. Only uncompressed or single-member valid GZIP content is accepted; truncation, trailing/concatenated GZIP, unknown compression, oversized content-length, excessive output, and excessive compression ratio fail closed.

Output contains report/document identifiers, report type, compression, content type, byte count, and `content` with `encoding` (`utf-8` or `base64`). Signed URLs are omitted. This module never writes unencrypted report content to disk. The caller and deployment must preserve appropriate access, retention, logging, and encryption controls for the returned data.

## Genuine gaps and live acceptance

There are no live credentials, real seller responses, approved-role proof, or production download hosts validated by these local tests. Amazon permission/eligibility and actual document hostnames remain deployment acceptance requirements. An unrecognized legitimate AWS hostname format is blocked until verified and added. Private/malicious DNS overrides of AWS-owned domains are outside this application-level hostname allowlist and require ordinary trusted DNS/TLS/egress controls.

Orders PII datasets, order modifications/shipments, catalog SKU search, pricing batches/competitive summary/featured offer expected price, fee SKU/batch endpoints, general financial/fulfillment APIs, report schedules/cancellation, and report types outside the allowlist are not implemented in this module. Report documents for non-`DONE` statuses, including diagnostic documents for failed reports, are not exposed. Large reports above limits require a separately designed encrypted streaming/export workflow. Estimates are not guaranteed actual Amazon fees. Catalog/pricing/fees responses are passed through as provider JSON after request validation; this is not a complete generated response-schema validator.

## Primary sources

- [Current Orders search](https://developer-docs.amazon/sp-api/reference/searchorders), [current Orders get](https://developer-docs.amazon/sp-api/reference/getorder-3), [official Orders 2026 model](https://github.com/amzn/selling-partner-api-models/blob/main/models/orders-api-model/orders_2026-01-01.json).
- [Catalog search](https://developer-docs.amazon/sp-api/reference/searchcatalogitems), [catalog item](https://developer-docs.amazon/sp-api/reference/getcatalogitem), [official Catalog model](https://github.com/amzn/selling-partner-api-models/blob/main/models/catalog-items-api-model/catalogItems_2022-04-01.json).
- [Item offers](https://developer-docs.amazon/sp-api/reference/getitemoffers), [ASIN fee estimate](https://developer-docs.amazon/sp-api/reference/getmyfeesestimateforasin), [official Fees model](https://github.com/amzn/selling-partner-api-models/blob/main/models/product-fees-api-model/productFeesV0.json).
- [Report listing](https://developer-docs.amazon/sp-api/reference/getreports), [report metadata](https://developer-docs.amazon/sp-api/reference/getreport), [report document](https://developer-docs.amazon/sp-api/reference/getreportdocument), [official Reports model](https://github.com/amzn/selling-partner-api-models/blob/main/models/reports-api-model/reports_2021-06-30.json).
- [Retrieve a report: specific RDT resource, five-minute URL, encryption at rest](https://developer-docs.amazon/sp-api/docs/retrieve-a-report), [Tokens API](https://developer-docs.amazon/sp-api/reference/createrestricteddatatoken).
- [Inventory report types](https://developer-docs.amazon/sp-api/docs/report-type-values-inventory), [restricted order report types](https://developer-docs.amazon/sp-api/docs/report-type-values-order), [operation role mappings](https://developer-docs.amazon/sp-api/docs/role-mappings).
