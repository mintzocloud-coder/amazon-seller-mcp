# Official model reconciliation review

Mapping-only review. No adapters, tests, or existing JSON mappings were changed. The five audit files preserve their original 329-row denominator, including 39 vendor exclusions. The pinned official inventory contains 342 operations across 57 non-vendor model files (43 family directories), retrieved 2026-10-28 from commit `6ff4ad1fddb377a8febd5a8a300575703d6ca93e`. Model presence is not proof of current production availability, account approval, or implementation.

## Join rule

Use uppercase HTTP method plus case-sensitive path with each complete `{parameterName}` replaced by `{}`. Preserve version segments, literal path casing, double slashes and trailing slashes: deleting empty segments would conceal malformed audit routes. Verify operation name and version after route matching. Normalize only a leading `v` when comparing version labels. Operation name plus version is a repair candidate, not automatic proof: require a unique candidate and family consistency. Never join by operation name alone (`getOrder`, for example, occurs in unrelated families). Preserve original audit provenance and add the official model/blob reference in a future mapping update.

Reconciliation: **231** old seller rows match a route; **39** have operation/version repair candidates resolved within the correct family; **20** remain absent from the pinned snapshot. Together these account for all 290 old non-vendor rows. **72** official operations remain additional after these repairs. Vendor rows are deliberately outside this comparison.

## Missing or malformed audit routes

| Old family / operation / version | Old route | Official candidate |
|---|---|---|
| Orders API · `getOrderAddress` · v0 | `unknown (absent)` | `GET /orders/v0/orders/{orderId}/address` (`getOrderAddress`, v0) |
| Orders API · `getOrderBuyerInfo` · v0 | `unknown (absent)` | `GET /orders/v0/orders/{orderId}/buyerInfo` (`getOrderBuyerInfo`, v0) |
| Orders API · `getOrderItems` · v0 | `unknown (absent)` | `GET /orders/v0/orders/{orderId}/orderItems` (`getOrderItems`, v0) |
| Orders API · `getOrder` · v2026-01-01 | `unknown (absent)` | `GET /orders/2026-01-01/orders/{orderId}` (`getOrder`, 2026-01-01) |
| Product Pricing API · `getItemOffersBatch` · v0 | `unknown (absent)` | `POST /batches/products/pricing/v0/itemOffers` (`getItemOffersBatch`, v0) |
| Product Pricing API · `getListingOffersBatch` · v0 | `unknown (absent)` | `POST /batches/products/pricing/v0/listingOffers` (`getListingOffersBatch`, v0) |
| Product Pricing API · `getCompetitiveSummary` · v2022-05-01 | `unknown (absent)` | `POST /batches/products/pricing/2022-05-01/items/competitiveSummary` (`getCompetitiveSummary`, 2022-05-01) |
| Product Pricing API · `getFeaturedOfferExpectedPriceBatch` · v2022-05-01 | `unknown (absent)` | `POST /batches/products/pricing/2022-05-01/offer/featuredOfferExpectedPrice` (`getFeaturedOfferExpectedPriceBatch`, 2022-05-01) |
| Uploads API · `createUploadDestinationForResource` · v2020-11-01 | `unknown (absent)` | `POST /uploads/2020-11-01/uploadDestinations/{resource}` (`createUploadDestinationForResource`, 2020-11-01) |
| Finances API · `listFinancialEventsByGroupId` · v0 | `GET /finances/v0/financialEventGroups//financialEvents` | `GET /finances/v0/financialEventGroups/{eventGroupId}/financialEvents` (`listFinancialEventsByGroupId`, v0) |
| Finances API · `listFinancialEventsByOrderId` · v0 | `GET /finances/v0/orders//financialEvents` | `GET /finances/v0/orders/{orderId}/financialEvents` (`listFinancialEventsByOrderId`, v0) |
| Fulfillment Outbound · `cancelOrder` · 2026-07-04 | `unknown (absent)` | `PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/cancel` (`cancelOrder`, 2026-07-04) |
| Fulfillment Outbound · `updateOrderStatus` · 2026-07-04 | `unknown (absent)` | `PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/status` (`updateOrderStatus`, 2026-07-04) |
| Fulfillment Outbound · `updatePackage` · 2026-07-04 | `unknown (absent)` | `PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/packages/{packageId}` (`updatePackage`, 2026-07-04) |
| Fulfillment Outbound · `updateOrder` · 2026-07-04 | `unknown (absent)` | `PUT /fulfillment/outbound/2026-07-04/orders/{orderId}` (`updateOrder`, 2026-07-04) |
| Fulfillment Outbound · `createOrder` · 2026-07-04 | `unknown (absent)` | `POST /fulfillment/outbound/2026-07-04/orders` (`createOrder`, 2026-07-04) |
| Fulfillment Outbound · `createFulfillmentOrder` · 2020-07-01 | `unknown (absent)` | `POST /fba/outbound/2020-07-01/fulfillmentOrders` (`createFulfillmentOrder`, 2020-07-01) |
| Fulfillment Outbound · `getFulfillmentPreview` · 2020-07-01 | `unknown (absent)` | `POST /fba/outbound/2020-07-01/fulfillmentOrders/preview` (`getFulfillmentPreview`, 2020-07-01) |
| Notifications · `createSubscription` · v1 | `unknown (absent)` | `POST /notifications/v1/subscriptions/{notificationType}` (`createSubscription`, v1) |
| Notifications · `deleteDestination` · v1 | `DELETE /notifications/v1/destinations/` | `DELETE /notifications/v1/destinations/{destinationId}` (`deleteDestination`, v1) |
| Notifications · `deleteSubscriptionById` · v1 | `DELETE /notifications/v1/subscriptions/` | `DELETE /notifications/v1/subscriptions/{notificationType}/{subscriptionId}` (`deleteSubscriptionById`, v1) |
| Notifications · `getDestination` · v1 | `GET /notifications/v1/destinations/` | `GET /notifications/v1/destinations/{destinationId}` (`getDestination`, v1) |
| Notifications · `getSubscription` · v1 | `GET /notifications/v1/subscriptions/` | `GET /notifications/v1/subscriptions/{notificationType}` (`getSubscription`, v1) |
| Notifications · `getSubscriptionById` · v1 | `GET /notifications/v1/subscriptions/` | `GET /notifications/v1/subscriptions/{notificationType}/{subscriptionId}` (`getSubscriptionById`, v1) |
| Application Management · `rotateApplicationClientSecret` · 2023-11-30 | `unknown (absent)` | `POST /applications/2023-11-30/clientSecret` (`rotateApplicationClientSecret`, 2023-11-30) |
| Support · `getCase` · 2025-02-01 | `unknown (absent)` | `GET /support/2025-02-01/cases/{caseId}` (`getCase`, 2025-02-01) |
| Support · `listCases` · 2025-02-01 | `unknown (absent)` | `POST /support/2025-02-01/cases` (`listCases`, 2025-02-01) |
| Support · `listContacts` · 2025-02-01 | `unknown (absent)` | `GET /support/2025-02-01/cases/{caseId}/contacts` (`listContacts`, 2025-02-01) |
| Messaging API · `confirmCustomizationDetails` · v1 | `unknown (absent)` | `POST /messaging/v1/orders/{amazonOrderId}/messages/confirmCustomizationDetails` (`confirmCustomizationDetails`, v1) |
| Messaging API · `createConfirmDeliveryDetails` · v1 | `unknown (absent)` | `POST /messaging/v1/orders/{amazonOrderId}/messages/confirmDeliveryDetails` (`createConfirmDeliveryDetails`, v1) |
| Messaging API · `createConfirmServiceDetails` · v1 | `unknown (absent)` | `POST /messaging/v1/orders/{amazonOrderId}/messages/confirmServiceDetails` (`createConfirmServiceDetails`, v1) |
| Messaging API · `createLegalDisclosure` · v1 | `unknown (absent)` | `POST /messaging/v1/orders/{amazonOrderId}/messages/legalDisclosure` (`createLegalDisclosure`, v1) |
| Messaging API · `createUnexpectedProblem` · v1 | `unknown (absent)` | `POST /messaging/v1/orders/{amazonOrderId}/messages/unexpectedProblem` (`createUnexpectedProblem`, v1) |
| Promotions API · `getPromotion` · 2025-12-01 | `unknown (absent)` | `GET /promotions/2025-12-01/promotions/{promotionId}` (`getPromotion`, 2025-12-01) |
| Shipment Invoicing API · `getShipmentDetails` · v0 | `unknown (absent)` | `GET /fba/outbound/brazil/v0/shipments/{shipmentId}` (`getShipmentDetails`, v0) |
| Shipment Invoicing API · `submitInvoice` · v0 | `unknown (absent)` | `POST /fba/outbound/brazil/v0/shipments/{shipmentId}/invoice` (`submitInvoice`, v0) |
| Replenishment API · `getSellingPartnerMetrics` · v2022-11-07 | `unknown (absent)` | `POST /replenishment/2022-11-07/sellingPartners/metrics/search` (`getSellingPartnerMetrics`, 2022-11-07) |
| Invoices API · `createInvoicesExport` · v2024-06-19 | `unknown (absent)` | `POST /tax/invoices/2024-06-19/exports` (`createInvoicesExport`, 2024-06-19) |

| Sellers · `getAccount` · v1 | `unknown (absent)` | `GET /sellers/v1/account` (`getAccount`, v1) |

Finances contains two dropped identifier slots. Notifications contains five truncated routes; in particular `getSubscription` and `getSubscriptionById` must not be collapsed into one endpoint. `CreateAmazonMotors` is absent even with a case-insensitive operation-name check. Sellers `getAccount` must be family-qualified because Shipping v1 also defines `getAccount`. Null routes were audit gaps, not evidence that no official contract exists.

## Old rows absent from pinned official inventory

| Family | Version | Operation | Existing status |
|---|---|---|
| FBA Small and Light API | v1 | `getSmallAndLightEnrollmentBySellerSKU` | legacy_excluded |
| FBA Small and Light API | v1 | `putSmallAndLightEnrollmentBySellerSKU` | legacy_excluded |
| FBA Small and Light API | v1 | `deleteSmallAndLightEnrollmentBySellerSKU` | legacy_excluded |
| FBA Small and Light API | v1 | `getSmallAndLightEligibilityBySellerSKU` | legacy_excluded |
| FBA Small and Light API | v1 | `getSmallAndLightFeePreview` | legacy_excluded |
| FBA Inbound API | v0 | `getInboundGuidance` | legacy_excluded |
| FBA Inbound API | v0 | `createInboundShipmentPlan` | legacy_excluded |
| FBA Inbound API | v0 | `updateInboundShipment` | legacy_excluded |
| FBA Inbound API | v0 | `createInboundShipment` | legacy_excluded |
| FBA Inbound API | v0 | `getPreorderInfo` | legacy_excluded |
| FBA Inbound API | v0 | `confirmPreorder` | legacy_excluded |
| FBA Inbound API | v0 | `getTransportDetails` | legacy_excluded |
| FBA Inbound API | v0 | `putTransportDetails` | legacy_excluded |
| FBA Inbound API | v0 | `voidTransport` | legacy_excluded |
| FBA Inbound API | v0 | `estimateTransport` | legacy_excluded |
| FBA Inbound API | v0 | `confirmTransport` | legacy_excluded |
| Fulfillment Outbound | 2026-07-04 | `getInvoiceHeaders` | unverified |
| Messaging API | v1 | `CreateAmazonMotors` | unverified |
| Messaging API | v1 | `createNegativeFeedbackRemoval` | unverified |
| Authorization API (v1) | v1 | `getAuthorizationCode` | legacy_excluded |

The audit misattributes `getInvoiceHeaders` to Fulfillment Outbound 2026-07-04: the official occurrence is Finances 2026-06-25 (`GET /finances/invoices/2026-06-25/invoices`). It is intentionally not silently joined across families/versions. These absences do not independently establish a retirement date. Preserve existing explicit legacy exclusions; do not invent routes or mark them implemented. The disputed Messaging negative-feedback-removal entry requires independent authoritative evidence before entering an implementation backlog.

## Additional official operations

These are inventory gaps, not automatically missing implementations. Each entry retains its version to prevent conflating legacy and current contracts. Families with no old counterpart are particularly important scope additions.

| Official family | Additional operations |
|---|---|
| amazon-warehousing-and-distribution-model | `getLabelPageTypes` (2024-05-09); `updateInboundShipmentTransportDetails` (2024-05-09); `listOutbounds` (2024-05-09); `createOutbound` (2024-05-09); `getOutbound` (2024-05-09); `updateOutbound` (2024-05-09); `confirmOutbound` (2024-05-09); `listReplenishmentOrders` (2024-05-09); `createReplenishmentOrder` (2024-05-09); `getReplenishmentOrder` (2024-05-09); `confirmReplenishmentOrder` (2024-05-09) |
| aplus-content-api-model | `createMedia` (2020-11-01); `getMedia` (2020-11-01); `updateMedia` (2020-11-01) |
| catalog-items-api-model | `listCatalogCategories` (v0) |
| delivery-by-amazon | `submitInvoice` (2022-07-01); `getInvoiceStatus` (2022-07-01) |
| external-fulfillment | `batchInventory` (2024-09-11); `createSandboxLocation` (2026-07-30); `listReturns` (2024-09-11); `getReturn` (2024-09-11); `getShipments` (2024-09-11); `createSandboxShipment` (2024-09-11); `updateSandboxShipment` (2024-09-11); `getShipment` (2024-09-11); `processShipment` (2024-09-11); `createPackages` (2024-09-11); `updatePackage` (2024-09-11); `updatePackageStatus` (2024-09-11); `retrieveShippingOptions` (2024-09-11); `generateInvoice` (2024-09-11); `retrieveInvoice` (2024-09-11); `generateShipLabels` (2024-09-11) |
| fba-inventory-api-model | `createInventoryItem` (v1); `deleteInventoryItem` (v1); `addInventory` (v1) |
| finances-api-model | `getInvoiceHeaders` (2026-06-25); `getInvoice` (2026-06-25); `initiatePayout` (2024-06-01); `listPayouts` (2024-06-01); `getPaymentMethods` (2024-06-01); `listExpectedPayouts` (2024-06-01) |
| invoices-api-model | `createGovernmentInvoice` (2024-06-19); `getGovernmentInvoiceStatus` (2024-06-19); `getGovernmentInvoiceDocument` (2024-06-19) |
| notifications-api-model | `getSubscriptions` (v1); `sendTestNotification` (v1) |
| reports-api-model | `getReportSchedules` (2021-06-30); `createReportSchedule` (2021-06-30); `cancelReportSchedule` (2021-06-30); `getReportSchedule` (2021-06-30) |
| shipping-api-model | `createShipment` (v1); `getShipment` (v1); `cancelShipment` (v1); `purchaseLabels` (v1); `retrieveShippingLabel` (v1); `purchaseShipment` (v1); `getRates` (v1); `getAccount` (v1); `getTrackingInformation` (v1); `directPurchaseShipment` (v2); `getCarrierAccountFormInputs` (v2); `getCarrierAccounts` (v2); `linkCarrierAccount` (v2); `linkCarrierAccount` (v2); `unlinkCarrierAccount` (v2); `generateCollectionForm` (v2); `getCollectionFormHistory` (v2); `getUnmanifestedShipments` (v2); `getCollectionForm` (v2); `createClaim` (v2) |
| tracking-api-model | `getShipmentTracking` (2026-01-30) |

## Implementation recommendations and approval boundaries

1. **Contracts available, engineering work can proceed:** prioritize bounded seller reads and repaired audit entries using the pinned full model definitions, including report schedules, account reads, pricing batches, current inbound/outbound reads, invoices, replenishment, and missing finance reads. A parameters-only inventory is insufficient for request/response validation; resolve referenced definitions, pagination, error responses and regional restrictions from the exact model blob before coding. Do not equate HTTP POST with a mutation: pricing and preview/search calls may be reads.
2. **Contracts available, deployment requires capability checks:** Shipping, Delivery by Amazon, Tracking, AWD, external fulfillment, Seller Wallet, remittance and other specialized families need per-account program/role/region checks. The snapshot does not identify which approvals this deployment possesses; label approval state `unknown`, not `unavailable` or `approved`. Their schemas can be mapped and adapters designed without implying live access.
3. **Restricted data and buyer communications:** separate address/buyer information contracts from general order reads; determine actual restricted roles/token requirements per operation. Message and solicitation sends require explicit user instruction or applicable standing authorization. Discovery of allowed actions does not authorize sending.
4. **Operational mutations:** financial transfers, shipping purchase/cancel, fulfillment create/update/cancel, subscriptions/destinations, and similar writes need scoped authorization, durable dispatch, idempotency/reconciliation and response contracts. Code readiness and execution authorization are separate states. Do not execute real writes merely to verify coverage.
5. **Application operator authority:** application secret rotation and grantless notification/application resources require the appropriate application identity and operator permission; tenant seller credentials or local admin status alone are insufficient. Never infer grants from empty model `security` arrays.
6. **Excluded or unsupported:** retain vendor and explicitly excluded legacy rows outside the seller rollout. An absent official row remains an evidence gap; an available official model remains a contract candidate, not a promise of runtime availability. Amazon Ads is a separate inventory and must not be merged into either SP-API denominator.

This review makes no claim about live provider access and ran no tests. Counts are a static reconciliation of the supplied JSON artifacts.
