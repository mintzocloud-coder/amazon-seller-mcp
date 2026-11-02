# Amazon Seller — frozen implementation checklist

28 October 2026. Planning only; new adapters are not implemented by this document.

## Tool design

Existing: **59**. Planned new family tools: **46**. Planned total: **105**. A family tool accepts only a fixed operation enum; it is not an arbitrary URL proxy. Existing narrow tools remain available.

## Required order

1. Finish and retain endpoint mapping and exclusions.
2. Implement the full selected batch and operation-specific guards/readback.
3. Run combined tests only after that implementation phase.
4. Fix failures and rerun affected checks.
5. Complete credential-dependent live acceptance.

## Proposed tool list

| Tool | Mapped operations needing work | State |
|---|---:|---|
| `ads_api_profiles` | 3 | Not implemented |
| `ads_api_reporting` | 3 | Not implemented |
| `ads_api_sponsored_brands` | 50 | Not implemented |
| `ads_api_sponsored_display` | 72 | Not implemented |
| `ads_api_sponsored_products` | 80 | Not implemented |
| `seller_api_amazon_warehousing_and_distribution` | 21 | Not implemented |
| `seller_api_aplus_content` | 13 | Not implemented |
| `seller_api_application_integrations` | 3 | Not implemented |
| `seller_api_application_management` | 1 | Not implemented |
| `seller_api_catalog_items` | 2 | Not implemented |
| `seller_api_customer_feedback` | 7 | Not implemented |
| `seller_api_data_kiosk` | 5 | Not implemented |
| `seller_api_delivery_by_amazon` | 2 | Not implemented |
| `seller_api_easy_ship` | 5 | Not implemented |
| `seller_api_external_fulfillment` | 13 | Not implemented |
| `seller_api_fba_inbound_eligibility` | 1 | Not implemented |
| `seller_api_feeds` | 6 | Not implemented |
| `seller_api_finance_remittance` | 2 | Not implemented |
| `seller_api_finances` | 8 | Not implemented |
| `seller_api_fulfillment_inbound` | 39 | Not implemented |
| `seller_api_fulfillment_outbound` | 5 | Not implemented |
| `seller_api_invoices` | 10 | Not implemented |
| `seller_api_listings_items` | 5 | Not implemented |
| `seller_api_listings_restrictions` | 1 | Not implemented |
| `seller_api_merchant_fulfillment` | 5 | Not implemented |
| `seller_api_messaging` | 11 | Not implemented |
| `seller_api_notifications` | 9 | Not implemented |
| `seller_api_orders` | 6 | Not implemented |
| `seller_api_product_fees` | 2 | Not implemented |
| `seller_api_product_pricing` | 7 | Not implemented |
| `seller_api_product_type_definitions` | 2 | Not implemented |
| `seller_api_promotions` | 3 | Not implemented |
| `seller_api_replenishment` | 3 | Not implemented |
| `seller_api_reports` | 9 | Not implemented |
| `seller_api_sales` | 1 | Not implemented |
| `seller_api_seller_wallet` | 12 | Not implemented |
| `seller_api_sellers` | 1 | Not implemented |
| `seller_api_services` | 17 | Not implemented |
| `seller_api_shipment_invoicing` | 3 | Not implemented |
| `seller_api_shipping` | 29 | Not implemented |
| `seller_api_solicitations` | 2 | Not implemented |
| `seller_api_supply_sources` | 6 | Not implemented |
| `seller_api_support` | 3 | Not implemented |
| `seller_api_tracking` | 1 | Not implemented |
| `seller_api_uploads` | 1 | Not implemented |
| `seller_api_vehicles` | 1 | Not implemented |

## Counting and access boundaries

The selected source inventory has 342 SP-API and 216 Ads records. 48 records are marked legacy, deprecated or sandbox-only for the live seller rollout. Tokens remain internal. Vendor and mixed-product unified Ads scopes are recorded separately. A source model is not evidence of account eligibility or live acceptance.

Do not claim the planned total as available tools. Current implementation is still 59. No new implementation tests were run during mapping.
