# Fulfillment read API coverage

Reviewed against Amazon's official documentation and models on 2026-10-26. This module performs reads only. It does not create plans or orders, confirm placement or transportation, purchase shipping, generate labels, accept costs, cancel shipments, or download documents.

## Enabled operations

`FulfillmentOperations(gateway)` exposes async methods accepting `(subject: str, payload: dict) -> dict`. The authenticated subject comes from the server, never from payload. `operation_descriptor(method, path)` is a full-match GET whitelist used for routing and quota accounting; unknown routes, old versions, query fragments, encoded separators and dot path segments fail closed.

All enabled operations require the **Amazon Fulfillment** role and support the **NA, EU, FE** regional endpoints for participating sellers. Application role approval and seller authorization remain Amazon requirements, not permissions inferred from an identifier.

| Module method | Provider operation and exact path | Local rate / burst | Scope and fields |
| --- | --- | --- | --- |
| `list_inbound_plans` | `listInboundPlans`: `GET /inbound/fba/2024-03-20/inboundPlans` | 2 / 6 | Required `region`, `marketplace_id`; optional `page_size` 1–30, `pagination_token`, `status`, `sort_by`, `sort_order`. |
| `get_inbound_plan` | `getInboundPlan`: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}` | 2 / 6 | Required `region`, `marketplace_id`, `inbound_plan_id`; authenticated result must match the plan ID and requested marketplace. |
| `list_inbound_plan_shipments` | Local projection of `getInboundPlan.shipments`; same GET as above | 2 / 6 | Same required fields as `get_inbound_plan`. Returns selected placement shipment summaries. No invented provider `/shipments` list endpoint. |
| `list_inbound_plan_items` | `listInboundPlanItems`: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/items` | 2 / 6 | Required plan scope; optional `page_size` 1–1000, `pagination_token`. Re-fetches and validates parent plan on every page. |
| `get_shipment` | `getShipment`: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}` | 5 / 6 | Required plan scope plus `shipment_id`. Parent plan must list this shipment; result must echo the requested shipment ID. |
| `list_shipment_items` | `listShipmentItems`: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/items` | 2 / 30 | Required plan and shipment scope; optional `page_size` 1–1000, `pagination_token`. Revalidates parent and shipment membership on every page. |
| `get_inbound_operation_status` | `getInboundOperationStatus`: `GET /inbound/fba/2024-03-20/operations/{operationId}` | 5 / 6 | Required `region`, `operation_id`. Account scoped: no marketplace or plan association exists in this response schema. The company-bound Gateway credential authorizes the read; response ID must match. |

The rate/burst values match the current provider defaults, including **5 requests/sec, burst 6** for `getShipment` and `getInboundOperationStatus`; the older model description still contains lower values for those two operations. These rates are not a promise of available throughput; provider account/application limits and throttling still apply. Parent-plan preflight calls consume their own `getInboundPlan` quota.

## Payload, pagination and authorization boundaries

Every method rejects unknown fields, including caller-supplied subject/company IDs, credentials, provider URLs, and request headers. `region` must be exactly `NA`, `EU`, or `FE`. Marketplace IDs are bounded uppercase alphanumeric strings up to 20 characters. `ensure_market(subject, region, marketplace_id)` precedes all marketplace-scoped requests. Gateway must independently resolve the subject's company and active seller connection, obtain that company's credentials, choose the fixed regional Amazon host, and enforce its exact operation descriptor. This module never authorizes ownership from the caller's plan, shipment or operation ID alone.

Inbound plan and shipment IDs follow the official 38-character alphanumeric/hyphen constraint. Operation IDs are 36–38 alphanumeric/hyphen characters. Boolean values are rejected as page sizes. Tokens are nonempty strings of at most 1024 characters, with control characters rejected. The official inbound schema also permits an empty pagination token; this adapter instead omits the token for a first page.

Accepted list filters are `status`: `ACTIVE`, `VOIDED`, `SHIPPED`; `sort_by`: `LAST_UPDATED_TIME`, `CREATION_TIME`; and `sort_order`: `ASC`, `DESC`. `ERRORED` can occur in provider responses but is not an accepted provider status query filter. No unsupported date filters are invented for inbound plans.

Amazon's plan list has no marketplace query parameter. The adapter validates row marketplace metadata and filters the authenticated account/region page locally to the requested marketplace. It retains Amazon's pagination cursor, including on an empty locally filtered page. Callers must keep the original filter values when continuing and continue while a token exists. Each invocation reads one provider page; there is no unbounded pagination loop. Item response counts are bounded by the requested page size (default 10). The local shipment summary cap is 10,000, a local processing bound rather than a claimed Amazon limit.

A plan may omit `shipments` before placement is confirmed; the summary method returns an empty list. Only shipments returned by the selected placement are available through the child methods. Duplicate/malformed shipment summaries, a mismatched parent marketplace, mismatched response IDs, malformed rows and malformed pagination fail closed.

Inbound responses can contain seller source/contact addresses and shipment contact details. They are authenticated provider JSON and remain sensitive business data. No response-schema completeness, field-level redaction, general PII role support, tracking URL fetching or proof-of-delivery downloads are claimed here. Operation status is account scoped and is not a statement that an operation belongs to a caller-selected marketplace.

## Outbound scope

Amazon's current Fulfillment Outbound API is **v2026-07-04**; **v2020-07-01** is legacy. The current model defines `GET /fulfillment/outbound/2026-07-04/orders` (`listOrders`) and `GET /fulfillment/outbound/2026-07-04/orders/{orderId}` (`getOrder`), each with default 2 requests/sec and burst 30. Tracking data appears inside order shipments/packages rather than as a separate current-version GET tracking endpoint. The current outbound order schema does not expose a marketplace ID, so a marketplace filter must not be invented.

Enabled outbound methods:

| Method | Required payload | Optional fields | Output |
| --- | --- | --- | --- |
| `list_outbound_orders` | `region` | `updated_after`, `page_token`, `shipments` | One account/region page of safely projected orders plus `pagination.nextToken`, when present. |
| `get_outbound_order` | `region`, `order_id` | `shipments` | Safely projected `order`; provider `orderId` must match. |

`updated_after` must be a timezone-qualified ISO 8601 date-time, at most 35 characters, and not in the future. `page_token` is bounded to 4096 characters (a local bound). Subsequent requests must retain the filter arguments that produced the token; Amazon's response uses `pagination.nextToken` while the request query is `pageToken`. `shipments` is `INCLUDE` or `EXCLUDE`; no page-size or marketplace parameter is supported by this API. `order_id` is locally restricted to 1–40 alphanumeric, underscore, period or hyphen characters; literal `.` and `..` are rejected at both method and descriptor boundaries. This is a conservative subset of the provider's generic string ID contract. The optional fulfillment-service header is not exposed; the authenticated seller's default fulfillment service is used.

The fixed outbound response allowlist returns only `orderId`, `status`, `receiveTime`, `statusUpdateTime`; shipment `amazonShipmentId`, `status`, `shipTime`, `deliveryTime`; package `packageId`, `status`, `deliveryTime`; and tracking carrier `carrierCode`/`trackingNumber` plus Amazon `trackingNumber`. Lists and primitive values have local processing bounds and invalid selected shapes fail closed. It discards recipient destinations, names, addresses, phone numbers, email, contact data, free-text messages, line items, payment information, tracking URLs, drop-off details, proof of delivery and all other provider fields. No links are followed. This is deliberately limited status/tracking coverage, not a complete outbound order response implementation.

Outbound reads have the Amazon Fulfillment role and NA/EU/FE availability. They use company-bound Gateway credentials without a fabricated marketplace check: provider account authorization is the scope boundary. Legacy outbound routes are unlisted. No outbound create/update/cancel operation is exposed.

## Verification

Fixture-only command:

```sh
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_fulfillment_ops.py -v
```

The targeted suite contains 19 fixture tests. The module-only class most recently passed all 17 tests; the two wrapper-registration tests are included in the combined integration run after current outbound tool registration. Tests cover account authorization, authenticated wrapper registration, marketplace filtering, empty pages retaining cursors, parent plan and shipment membership, validation before requests, exact paths, status response binding, malformed rows/cursors, dot path segments and the outbound status/tracking projection with recipient/contact data excluded. These tests do not contact a live seller account and do not establish production role grants or marketplace access.

## Primary sources

- [Fulfillment Inbound API: version, roles and regions](https://developer-docs.amazon.com/sp-api/docs/fulfillment-inbound-api)
- [Official inbound v2024-03-20 model: paths, parameters, IDs, response schemas](https://github.com/amzn/selling-partner-api-models/blob/main/models/fulfillment-inbound-api-model/fulfillmentInbound_2024-03-20.json)
- [Current Fulfillment Inbound API default rates](https://developer-docs.amazon.com/sp-api/docs/fulfillment-inbound-api-rate-limits)
- [Fulfillment Outbound API: current/legacy versions, roles and regions](https://developer-docs.amazon.com/sp-api/docs/fulfillment-outbound-api)
- [Official outbound v2026-07-04 model](https://github.com/amzn/selling-partner-api-models/blob/main/models/fulfillment-outbound-api-model/fulfillmentOutbound_2026-07-04.json)
- [SP-API role mappings](https://developer-docs.amazon.com/sp-api/docs/role-mappings)
