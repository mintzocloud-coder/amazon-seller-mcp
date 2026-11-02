# Amazon Seller API coverage map

Mapping snapshot: 28 October 2026. No new implementation or tests are claimed by this file.

## Reconciled counts

| Measure | Count |
|---|---:|
| audit_rows | 329 |
| official_models | 57 |
| official_operation_entries | 342 |
| official_unique_method_paths | 342 |
| official_family_groups | 43 |
| audit_nonvendor_matches | 270 |
| audit_nonvendor_unmatched | 20 |
| official_additional_entries | 72 |
| current_mcp_tools | 59 |

## Old audit status

| Status | Operations |
|---|---:|
| pending | 182 |
| unverified | 39 |
| partial | 14 |
| implemented | 18 |
| legacy_excluded | 37 |
| vendor_excluded | 39 |

## Official model implementation status

| Status | Entries |
|---|---:|
| pending | 218 |
| newly_mapped | 72 |
| partial | 14 |
| implemented | 18 |
| legacy_excluded | 20 |

## Current official operations

| Family | Operation | Method / path | Source implementation status |
|---|---|---|---|
| amazon-warehousing-and-distribution-model | createInbound | `POST /awd/2024-05-09/inboundOrders` | pending |
| amazon-warehousing-and-distribution-model | getInbound | `GET /awd/2024-05-09/inboundOrders/{orderId}` | pending |
| amazon-warehousing-and-distribution-model | updateInbound | `PUT /awd/2024-05-09/inboundOrders/{orderId}` | pending |
| amazon-warehousing-and-distribution-model | cancelInbound | `POST /awd/2024-05-09/inboundOrders/{orderId}/cancellation` | pending |
| amazon-warehousing-and-distribution-model | confirmInbound | `POST /awd/2024-05-09/inboundOrders/{orderId}/confirmation` | pending |
| amazon-warehousing-and-distribution-model | getInboundShipment | `GET /awd/2024-05-09/inboundShipments/{shipmentId}` | pending |
| amazon-warehousing-and-distribution-model | getInboundShipmentLabels | `GET /awd/2024-05-09/inboundShipments/{shipmentId}/labels` | pending |
| amazon-warehousing-and-distribution-model | getLabelPageTypes | `GET /awd/2024-05-09/inboundShipments/{shipmentId}/labelPageTypes` | newly_mapped |
| amazon-warehousing-and-distribution-model | updateInboundShipmentTransportDetails | `PUT /awd/2024-05-09/inboundShipments/{shipmentId}/transport` | newly_mapped |
| amazon-warehousing-and-distribution-model | checkInboundEligibility | `POST /awd/2024-05-09/inboundEligibility` | pending |
| amazon-warehousing-and-distribution-model | listInboundShipments | `GET /awd/2024-05-09/inboundShipments` | pending |
| amazon-warehousing-and-distribution-model | listInventory | `GET /awd/2024-05-09/inventory` | pending |
| amazon-warehousing-and-distribution-model | listOutbounds | `GET /awd/2024-05-09/outboundOrders` | newly_mapped |
| amazon-warehousing-and-distribution-model | createOutbound | `POST /awd/2024-05-09/outboundOrders` | newly_mapped |
| amazon-warehousing-and-distribution-model | getOutbound | `GET /awd/2024-05-09/outboundOrders/{orderId}` | newly_mapped |
| amazon-warehousing-and-distribution-model | updateOutbound | `PUT /awd/2024-05-09/outboundOrders/{orderId}` | newly_mapped |
| amazon-warehousing-and-distribution-model | confirmOutbound | `POST /awd/2024-05-09/outboundOrders/{orderId}/confirmation` | newly_mapped |
| amazon-warehousing-and-distribution-model | listReplenishmentOrders | `GET /awd/2024-05-09/replenishmentOrders` | newly_mapped |
| amazon-warehousing-and-distribution-model | createReplenishmentOrder | `POST /awd/2024-05-09/replenishmentOrders` | newly_mapped |
| amazon-warehousing-and-distribution-model | getReplenishmentOrder | `GET /awd/2024-05-09/replenishmentOrders/{orderId}` | newly_mapped |
| amazon-warehousing-and-distribution-model | confirmReplenishmentOrder | `POST /awd/2024-05-09/replenishmentOrders/{orderId}/confirmation` | newly_mapped |
| aplus-content-api-model | searchContentDocuments | `GET /aplus/2020-11-01/contentDocuments` | pending |
| aplus-content-api-model | createContentDocument | `POST /aplus/2020-11-01/contentDocuments` | pending |
| aplus-content-api-model | getContentDocument | `GET /aplus/2020-11-01/contentDocuments/{contentReferenceKey}` | pending |
| aplus-content-api-model | updateContentDocument | `POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}` | pending |
| aplus-content-api-model | listContentDocumentAsinRelations | `GET /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/asins` | pending |
| aplus-content-api-model | postContentDocumentAsinRelations | `POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/asins` | pending |
| aplus-content-api-model | validateContentDocumentAsinRelations | `POST /aplus/2020-11-01/contentAsinValidations` | pending |
| aplus-content-api-model | searchContentPublishRecords | `GET /aplus/2020-11-01/contentPublishRecords` | pending |
| aplus-content-api-model | postContentDocumentApprovalSubmission | `POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/approvalSubmissions` | pending |
| aplus-content-api-model | postContentDocumentSuspendSubmission | `POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/suspendSubmissions` | pending |
| aplus-content-api-model | createMedia | `POST /aplus/2020-11-01/media` | newly_mapped |
| aplus-content-api-model | getMedia | `GET /aplus/2020-11-01/media/{mediaId}` | newly_mapped |
| aplus-content-api-model | updateMedia | `PATCH /aplus/2020-11-01/media/{mediaId}` | newly_mapped |
| application-integrations-api-model | createNotification | `POST /appIntegrations/2024-04-01/notifications` | pending |
| application-integrations-api-model | deleteNotifications | `POST /appIntegrations/2024-04-01/notifications/deletion` | pending |
| application-integrations-api-model | recordActionFeedback | `POST /appIntegrations/2024-04-01/notifications/{notificationId}/feedback` | pending |
| application-management-api-model | rotateApplicationClientSecret | `POST /applications/2023-11-30/clientSecret` | pending |
| catalog-items-api-model | listCatalogCategories | `GET /catalog/v0/categories` | newly_mapped |
| catalog-items-api-model | searchCatalogItems | `GET /catalog/2020-12-01/items` | pending |
| catalog-items-api-model | getCatalogItem | `GET /catalog/2020-12-01/items/{asin}` | pending |
| catalog-items-api-model | searchCatalogItems | `GET /catalog/2022-04-01/items` | partial |
| catalog-items-api-model | getCatalogItem | `GET /catalog/2022-04-01/items/{asin}` | implemented |
| customer-feedback-api-model | getItemReviewTopics | `GET /customerFeedback/2024-06-01/items/{asin}/reviews/topics` | pending |
| customer-feedback-api-model | getItemBrowseNode | `GET /customerFeedback/2024-06-01/items/{asin}/browseNode` | pending |
| customer-feedback-api-model | getBrowseNodeReviewTopics | `GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/reviews/topics` | pending |
| customer-feedback-api-model | getItemReviewTrends | `GET /customerFeedback/2024-06-01/items/{asin}/reviews/trends` | pending |
| customer-feedback-api-model | getBrowseNodeReviewTrends | `GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/reviews/trends` | pending |
| customer-feedback-api-model | getBrowseNodeReturnTopics | `GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/returns/topics` | pending |
| customer-feedback-api-model | getBrowseNodeReturnTrends | `GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/returns/trends` | pending |
| data-kiosk-api-model | getQueries | `GET /dataKiosk/2023-11-15/queries` | pending |
| data-kiosk-api-model | createQuery | `POST /dataKiosk/2023-11-15/queries` | pending |
| data-kiosk-api-model | cancelQuery | `DELETE /dataKiosk/2023-11-15/queries/{queryId}` | pending |
| data-kiosk-api-model | getQuery | `GET /dataKiosk/2023-11-15/queries/{queryId}` | pending |
| data-kiosk-api-model | getDocument | `GET /dataKiosk/2023-11-15/documents/{documentId}` | pending |
| delivery-by-amazon | submitInvoice | `POST /delivery/2022-07-01/invoice` | newly_mapped |
| delivery-by-amazon | getInvoiceStatus | `GET /delivery/2022-07-01/invoice/status` | newly_mapped |
| easy-ship-model | listHandoverSlots | `POST /easyShip/2022-03-23/timeSlot` | pending |
| easy-ship-model | getScheduledPackage | `GET /easyShip/2022-03-23/package` | pending |
| easy-ship-model | createScheduledPackage | `POST /easyShip/2022-03-23/package` | pending |
| easy-ship-model | updateScheduledPackages | `PATCH /easyShip/2022-03-23/package` | pending |
| easy-ship-model | createScheduledPackageBulk | `POST /easyShip/2022-03-23/packages/bulk` | pending |
| external-fulfillment | batchInventory | `POST /externalFulfillment/inventory/2024-09-11/inventories` | newly_mapped |
| external-fulfillment | createSandboxLocation | `POST /externalFulfillment/2026-07-30/location` | newly_mapped |
| external-fulfillment | listReturns | `GET /externalFulfillment/2024-09-11/returns` | newly_mapped |
| external-fulfillment | getReturn | `GET /externalFulfillment/2024-09-11/returns/{returnId}` | newly_mapped |
| external-fulfillment | getShipments | `GET /externalFulfillment/2024-09-11/shipments` | newly_mapped |
| external-fulfillment | createSandboxShipment | `POST /externalFulfillment/2024-09-11/shipments` | newly_mapped |
| external-fulfillment | updateSandboxShipment | `PATCH /externalFulfillment/2024-09-11/shipments/{shipmentId}` | newly_mapped |
| external-fulfillment | getShipment | `GET /externalFulfillment/2024-09-11/shipments/{shipmentId}` | newly_mapped |
| external-fulfillment | processShipment | `POST /externalFulfillment/2024-09-11/shipments/{shipmentId}` | newly_mapped |
| external-fulfillment | createPackages | `POST /externalFulfillment/2024-09-11/shipments/{shipmentId}/packages` | newly_mapped |
| external-fulfillment | updatePackage | `PUT /externalFulfillment/2024-09-11/shipments/{shipmentId}/packages/{packageId}` | newly_mapped |
| external-fulfillment | updatePackageStatus | `PATCH /externalFulfillment/2024-09-11/shipments/{shipmentId}/packages/{packageId}` | newly_mapped |
| external-fulfillment | retrieveShippingOptions | `GET /externalFulfillment/2024-09-11/shipments/{shipmentId}/shippingOptions` | newly_mapped |
| external-fulfillment | generateInvoice | `POST /externalFulfillment/2024-09-11/shipments/{shipmentId}/invoice` | newly_mapped |
| external-fulfillment | retrieveInvoice | `GET /externalFulfillment/2024-09-11/shipments/{shipmentId}/invoice` | newly_mapped |
| external-fulfillment | generateShipLabels | `PUT /externalFulfillment/2024-09-11/shipments/{shipmentId}/shipLabels` | newly_mapped |
| fba-inbound-eligibility-api-model | getItemEligibilityPreview | `GET /fba/inbound/v1/eligibility/itemPreview` | pending |
| fba-inventory-api-model | getInventorySummaries | `GET /fba/inventory/v1/summaries` | implemented |
| fba-inventory-api-model | createInventoryItem | `POST /fba/inventory/v1/items` | newly_mapped |
| fba-inventory-api-model | deleteInventoryItem | `DELETE /fba/inventory/v1/items/{sellerSku}` | newly_mapped |
| fba-inventory-api-model | addInventory | `POST /fba/inventory/v1/items/inventory` | newly_mapped |
| feeds-api-model | getFeeds | `GET /feeds/2021-06-30/feeds` | pending |
| feeds-api-model | createFeed | `POST /feeds/2021-06-30/feeds` | partial |
| feeds-api-model | cancelFeed | `DELETE /feeds/2021-06-30/feeds/{feedId}` | pending |
| feeds-api-model | getFeed | `GET /feeds/2021-06-30/feeds/{feedId}` | partial |
| feeds-api-model | createFeedDocument | `POST /feeds/2021-06-30/documents` | partial |
| feeds-api-model | getFeedDocument | `GET /feeds/2021-06-30/documents/{feedDocumentId}` | partial |
| finance-remittance-api-model | getRemittanceHeaders | `GET /finances/remittances/2026-03-17/remittances` | pending |
| finance-remittance-api-model | getRemittance | `GET /finances/remittances/2026-03-17/remittances/{uniquePaymentId}` | pending |
| finances-api-model | getInvoiceHeaders | `GET /finances/invoices/2026-06-25/invoices` | newly_mapped |
| finances-api-model | getInvoice | `GET /finances/invoices/2026-06-25/invoices/{invoiceIdentifier}` | newly_mapped |
| finances-api-model | listFinancialEventGroups | `GET /finances/v0/financialEventGroups` | implemented |
| finances-api-model | listFinancialEventsByGroupId | `GET /finances/v0/financialEventGroups/{eventGroupId}/financialEvents` | implemented |
| finances-api-model | listFinancialEventsByOrderId | `GET /finances/v0/orders/{orderId}/financialEvents` | implemented |
| finances-api-model | listFinancialEvents | `GET /finances/v0/financialEvents` | implemented |
| finances-api-model | listTransactions | `GET /finances/2024-06-19/transactions` | implemented |
| finances-api-model | listBalances | `GET /finances/2024-06-19/balances` | pending |
| finances-api-model | listSummary | `GET /finances/2024-06-19/summary` | pending |
| finances-api-model | initiatePayout | `POST /finances/transfers/2024-06-01/payouts` | newly_mapped |
| finances-api-model | listPayouts | `GET /finances/transfers/2024-06-01/payouts` | newly_mapped |
| finances-api-model | getPaymentMethods | `GET /finances/transfers/2024-06-01/paymentMethods` | newly_mapped |
| finances-api-model | listExpectedPayouts | `GET /finances/transfers/2024-06-01/payouts/expected` | newly_mapped |
| fulfillment-inbound-api-model | getPrepInstructions | `GET /fba/inbound/v0/prepInstructions` | legacy_excluded |
| fulfillment-inbound-api-model | getLabels | `GET /fba/inbound/v0/shipments/{shipmentId}/labels` | legacy_excluded |
| fulfillment-inbound-api-model | getBillOfLading | `GET /fba/inbound/v0/shipments/{shipmentId}/billOfLading` | legacy_excluded |
| fulfillment-inbound-api-model | getShipments | `GET /fba/inbound/v0/shipments` | legacy_excluded |
| fulfillment-inbound-api-model | getShipmentItemsByShipmentId | `GET /fba/inbound/v0/shipments/{shipmentId}/items` | legacy_excluded |
| fulfillment-inbound-api-model | getShipmentItems | `GET /fba/inbound/v0/shipmentItems` | legacy_excluded |
| fulfillment-inbound-api-model | listInboundPlans | `GET /inbound/fba/2024-03-20/inboundPlans` | implemented |
| fulfillment-inbound-api-model | createInboundPlan | `POST /inbound/fba/2024-03-20/inboundPlans` | pending |
| fulfillment-inbound-api-model | getInboundPlan | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}` | implemented |
| fulfillment-inbound-api-model | listInboundPlanBoxes | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/boxes` | pending |
| fulfillment-inbound-api-model | cancelInboundPlan | `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/cancellation` | pending |
| fulfillment-inbound-api-model | listInboundPlanItems | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/items` | implemented |
| fulfillment-inbound-api-model | updateInboundPlanName | `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/name` | pending |
| fulfillment-inbound-api-model | listPackingGroupBoxes | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingGroups/{packingGroupId}/boxes` | pending |
| fulfillment-inbound-api-model | listPackingGroupItems | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingGroups/{packingGroupId}/items` | pending |
| fulfillment-inbound-api-model | setPackingInformation | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingInformation` | pending |
| fulfillment-inbound-api-model | listPackingOptions | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingOptions` | pending |
| fulfillment-inbound-api-model | generatePackingOptions | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingOptions` | pending |
| fulfillment-inbound-api-model | confirmPackingOption | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingOptions/{packingOptionId}/confirmation` | pending |
| fulfillment-inbound-api-model | listInboundPlanPallets | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/pallets` | pending |
| fulfillment-inbound-api-model | listPlacementOptions | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/placementOptions` | pending |
| fulfillment-inbound-api-model | generatePlacementOptions | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/placementOptions` | pending |
| fulfillment-inbound-api-model | confirmPlacementOption | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/placementOptions/{placementOptionId}/confirmation` | pending |
| fulfillment-inbound-api-model | getShipment | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}` | implemented |
| fulfillment-inbound-api-model | listShipmentBoxes | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/boxes` | pending |
| fulfillment-inbound-api-model | listShipmentContentUpdatePreviews | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews` | pending |
| fulfillment-inbound-api-model | generateShipmentContentUpdatePreviews | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews` | pending |
| fulfillment-inbound-api-model | getShipmentContentUpdatePreview | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews/{contentUpdatePreviewId}` | pending |
| fulfillment-inbound-api-model | confirmShipmentContentUpdatePreview | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews/{contentUpdatePreviewId}/confirmation` | pending |
| fulfillment-inbound-api-model | getDeliveryChallanDocument | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryChallanDocument` | pending |
| fulfillment-inbound-api-model | listDeliveryWindowOptions | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryWindowOptions` | pending |
| fulfillment-inbound-api-model | generateDeliveryWindowOptions | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryWindowOptions` | pending |
| fulfillment-inbound-api-model | confirmDeliveryWindowOptions | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryWindowOptions/{deliveryWindowOptionId}/confirmation` | pending |
| fulfillment-inbound-api-model | listShipmentItems | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/items` | implemented |
| fulfillment-inbound-api-model | updateShipmentName | `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/name` | pending |
| fulfillment-inbound-api-model | listShipmentPallets | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/pallets` | pending |
| fulfillment-inbound-api-model | cancelSelfShipAppointment | `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentCancellation` | pending |
| fulfillment-inbound-api-model | getSelfShipAppointmentSlots | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentSlots` | pending |
| fulfillment-inbound-api-model | generateSelfShipAppointmentSlots | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentSlots` | pending |
| fulfillment-inbound-api-model | scheduleSelfShipAppointment | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentSlots/{slotId}/schedule` | pending |
| fulfillment-inbound-api-model | updateShipmentSourceAddress | `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/sourceAddress` | pending |
| fulfillment-inbound-api-model | updateShipmentTrackingDetails | `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/trackingDetails` | pending |
| fulfillment-inbound-api-model | listTransportationOptions | `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/transportationOptions` | pending |
| fulfillment-inbound-api-model | generateTransportationOptions | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/transportationOptions` | pending |
| fulfillment-inbound-api-model | confirmTransportationOptions | `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/transportationOptions/confirmation` | pending |
| fulfillment-inbound-api-model | listItemComplianceDetails | `GET /inbound/fba/2024-03-20/items/compliance` | pending |
| fulfillment-inbound-api-model | updateItemComplianceDetails | `PUT /inbound/fba/2024-03-20/items/compliance` | pending |
| fulfillment-inbound-api-model | createMarketplaceItemLabels | `POST /inbound/fba/2024-03-20/items/labels` | pending |
| fulfillment-inbound-api-model | listPrepDetails | `GET /inbound/fba/2024-03-20/items/prepDetails` | pending |
| fulfillment-inbound-api-model | setPrepDetails | `POST /inbound/fba/2024-03-20/items/prepDetails` | pending |
| fulfillment-inbound-api-model | getInboundOperationStatus | `GET /inbound/fba/2024-03-20/operations/{operationId}` | implemented |
| fulfillment-outbound-api-model | getFulfillmentPreview | `POST /fba/outbound/2020-07-01/fulfillmentOrders/preview` | legacy_excluded |
| fulfillment-outbound-api-model | deliveryOffers | `POST /fba/outbound/2020-07-01/deliveryOffers` | legacy_excluded |
| fulfillment-outbound-api-model | listAllFulfillmentOrders | `GET /fba/outbound/2020-07-01/fulfillmentOrders` | legacy_excluded |
| fulfillment-outbound-api-model | createFulfillmentOrder | `POST /fba/outbound/2020-07-01/fulfillmentOrders` | legacy_excluded |
| fulfillment-outbound-api-model | getPackageTrackingDetails | `GET /fba/outbound/2020-07-01/tracking` | legacy_excluded |
| fulfillment-outbound-api-model | listReturnReasonCodes | `GET /fba/outbound/2020-07-01/returnReasonCodes` | legacy_excluded |
| fulfillment-outbound-api-model | createFulfillmentReturn | `PUT /fba/outbound/2020-07-01/fulfillmentOrders/{sellerFulfillmentOrderId}/return` | legacy_excluded |
| fulfillment-outbound-api-model | getFulfillmentOrder | `GET /fba/outbound/2020-07-01/fulfillmentOrders/{sellerFulfillmentOrderId}` | legacy_excluded |
| fulfillment-outbound-api-model | updateFulfillmentOrder | `PUT /fba/outbound/2020-07-01/fulfillmentOrders/{sellerFulfillmentOrderId}` | legacy_excluded |
| fulfillment-outbound-api-model | cancelFulfillmentOrder | `PUT /fba/outbound/2020-07-01/fulfillmentOrders/{sellerFulfillmentOrderId}/cancel` | legacy_excluded |
| fulfillment-outbound-api-model | submitFulfillmentOrderStatusUpdate | `PUT /fba/outbound/2020-07-01/fulfillmentOrders/{sellerFulfillmentOrderId}/status` | legacy_excluded |
| fulfillment-outbound-api-model | getFeatures | `GET /fba/outbound/2020-07-01/features` | legacy_excluded |
| fulfillment-outbound-api-model | getFeatureInventory | `GET /fba/outbound/2020-07-01/features/inventory/{featureName}` | legacy_excluded |
| fulfillment-outbound-api-model | getFeatureSKU | `GET /fba/outbound/2020-07-01/features/inventory/{featureName}/{sellerSku}` | legacy_excluded |
| fulfillment-outbound-api-model | getOrderPreview | `POST /fulfillment/outbound/2026-07-04/previews` | pending |
| fulfillment-outbound-api-model | getOffers | `POST /fulfillment/outbound/2026-07-04/offers` | pending |
| fulfillment-outbound-api-model | cancelOrder | `PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/cancel` | pending |
| fulfillment-outbound-api-model | updateOrderStatus | `PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/status` | pending |
| fulfillment-outbound-api-model | updatePackage | `PUT /fulfillment/outbound/2026-07-04/orders/{orderId}/packages/{packageId}` | pending |
| fulfillment-outbound-api-model | updateOrder | `PUT /fulfillment/outbound/2026-07-04/orders/{orderId}` | pending |
| fulfillment-outbound-api-model | getOrder | `GET /fulfillment/outbound/2026-07-04/orders/{orderId}` | implemented |
| fulfillment-outbound-api-model | listOrders | `GET /fulfillment/outbound/2026-07-04/orders` | implemented |
| fulfillment-outbound-api-model | createOrder | `POST /fulfillment/outbound/2026-07-04/orders` | pending |
| invoices-api-model | getInvoicesAttributes | `GET /tax/invoices/2024-06-19/attributes` | pending |
| invoices-api-model | getInvoicesDocument | `GET /tax/invoices/2024-06-19/documents/{invoicesDocumentId}` | pending |
| invoices-api-model | createInvoicesExport | `POST /tax/invoices/2024-06-19/exports` | pending |
| invoices-api-model | getInvoicesExports | `GET /tax/invoices/2024-06-19/exports` | pending |
| invoices-api-model | getInvoicesExport | `GET /tax/invoices/2024-06-19/exports/{exportId}` | pending |
| invoices-api-model | createGovernmentInvoice | `POST /tax/invoices/2024-06-19/governmentInvoiceRequests` | newly_mapped |
| invoices-api-model | getGovernmentInvoiceStatus | `GET /tax/invoices/2024-06-19/governmentInvoiceRequests` | newly_mapped |
| invoices-api-model | getGovernmentInvoiceDocument | `GET /tax/invoices/2024-06-19/governmentInvoiceRequests/{shipmentId}` | newly_mapped |
| invoices-api-model | getInvoices | `GET /tax/invoices/2024-06-19/invoices` | pending |
| invoices-api-model | getInvoice | `GET /tax/invoices/2024-06-19/invoices/{invoiceId}` | pending |
| listings-items-api-model | deleteListingsItem | `DELETE /listings/2020-09-01/items/{sellerId}/{sku}` | pending |
| listings-items-api-model | patchListingsItem | `PATCH /listings/2020-09-01/items/{sellerId}/{sku}` | pending |
| listings-items-api-model | putListingsItem | `PUT /listings/2020-09-01/items/{sellerId}/{sku}` | pending |
| listings-items-api-model | deleteListingsItem | `DELETE /listings/2021-08-01/items/{sellerId}/{sku}` | pending |
| listings-items-api-model | getListingsItem | `GET /listings/2021-08-01/items/{sellerId}/{sku}` | partial |
| listings-items-api-model | patchListingsItem | `PATCH /listings/2021-08-01/items/{sellerId}/{sku}` | partial |
| listings-items-api-model | putListingsItem | `PUT /listings/2021-08-01/items/{sellerId}/{sku}` | pending |
| listings-items-api-model | searchListingsItems | `GET /listings/2021-08-01/items/{sellerId}` | pending |
| listings-restrictions-api-model | getListingsRestrictions | `GET /listings/2021-08-01/restrictions` | pending |
| merchant-fulfillment-api-model | getEligibleShipmentServices | `POST /mfn/v0/eligibleShippingServices` | pending |
| merchant-fulfillment-api-model | getShipment | `GET /mfn/v0/shipments/{shipmentId}` | pending |
| merchant-fulfillment-api-model | cancelShipment | `DELETE /mfn/v0/shipments/{shipmentId}` | pending |
| merchant-fulfillment-api-model | createShipment | `POST /mfn/v0/shipments` | pending |
| merchant-fulfillment-api-model | getAdditionalSellerInputs | `POST /mfn/v0/additionalSellerInputs` | pending |
| messaging-api-model | getMessagingActionsForOrder | `GET /messaging/v1/orders/{amazonOrderId}` | pending |
| messaging-api-model | confirmCustomizationDetails | `POST /messaging/v1/orders/{amazonOrderId}/messages/confirmCustomizationDetails` | pending |
| messaging-api-model | createConfirmDeliveryDetails | `POST /messaging/v1/orders/{amazonOrderId}/messages/confirmDeliveryDetails` | pending |
| messaging-api-model | createLegalDisclosure | `POST /messaging/v1/orders/{amazonOrderId}/messages/legalDisclosure` | pending |
| messaging-api-model | createConfirmOrderDetails | `POST /messaging/v1/orders/{amazonOrderId}/messages/confirmOrderDetails` | pending |
| messaging-api-model | createConfirmServiceDetails | `POST /messaging/v1/orders/{amazonOrderId}/messages/confirmServiceDetails` | pending |
| messaging-api-model | CreateWarranty | `POST /messaging/v1/orders/{amazonOrderId}/messages/warranty` | pending |
| messaging-api-model | GetAttributes | `GET /messaging/v1/orders/{amazonOrderId}/attributes` | pending |
| messaging-api-model | createDigitalAccessKey | `POST /messaging/v1/orders/{amazonOrderId}/messages/digitalAccessKey` | pending |
| messaging-api-model | createUnexpectedProblem | `POST /messaging/v1/orders/{amazonOrderId}/messages/unexpectedProblem` | pending |
| messaging-api-model | sendInvoice | `POST /messaging/v1/orders/{amazonOrderId}/messages/invoice` | pending |
| notifications-api-model | getSubscriptions | `GET /notifications/v1/subscriptions` | newly_mapped |
| notifications-api-model | getSubscription | `GET /notifications/v1/subscriptions/{notificationType}` | pending |
| notifications-api-model | createSubscription | `POST /notifications/v1/subscriptions/{notificationType}` | pending |
| notifications-api-model | getSubscriptionById | `GET /notifications/v1/subscriptions/{notificationType}/{subscriptionId}` | pending |
| notifications-api-model | deleteSubscriptionById | `DELETE /notifications/v1/subscriptions/{notificationType}/{subscriptionId}` | pending |
| notifications-api-model | sendTestNotification | `POST /notifications/v1/subscriptions/{notificationType}/testNotification` | newly_mapped |
| notifications-api-model | getDestinations | `GET /notifications/v1/destinations` | pending |
| notifications-api-model | createDestination | `POST /notifications/v1/destinations` | pending |
| notifications-api-model | getDestination | `GET /notifications/v1/destinations/{destinationId}` | pending |
| notifications-api-model | deleteDestination | `DELETE /notifications/v1/destinations/{destinationId}` | pending |
| orders-api-model | getOrders | `GET /orders/v0/orders` | pending |
| orders-api-model | getOrder | `GET /orders/v0/orders/{orderId}` | pending |
| orders-api-model | getOrderBuyerInfo | `GET /orders/v0/orders/{orderId}/buyerInfo` | pending |
| orders-api-model | getOrderAddress | `GET /orders/v0/orders/{orderId}/address` | pending |
| orders-api-model | getOrderItems | `GET /orders/v0/orders/{orderId}/orderItems` | pending |
| orders-api-model | getOrderItemsBuyerInfo | `GET /orders/v0/orders/{orderId}/orderItems/buyerInfo` | pending |
| orders-api-model | updateShipmentStatus | `POST /orders/v0/orders/{orderId}/shipment` | pending |
| orders-api-model | getOrderRegulatedInfo | `GET /orders/v0/orders/{orderId}/regulatedInfo` | pending |
| orders-api-model | updateVerificationStatus | `PATCH /orders/v0/orders/{orderId}/regulatedInfo` | pending |
| orders-api-model | confirmShipment | `POST /orders/v0/orders/{orderId}/shipmentConfirmation` | pending |
| orders-api-model | searchOrders | `GET /orders/2026-01-01/orders` | partial |
| orders-api-model | getOrder | `GET /orders/2026-01-01/orders/{orderId}` | partial |
| product-fees-api-model | getMyFeesEstimateForSKU | `POST /products/fees/v0/listings/{SellerSKU}/feesEstimate` | pending |
| product-fees-api-model | getMyFeesEstimateForASIN | `POST /products/fees/v0/items/{Asin}/feesEstimate` | implemented |
| product-fees-api-model | getMyFeesEstimates | `POST /products/fees/v0/feesEstimate` | pending |
| product-pricing-api-model | getPricing | `GET /products/pricing/v0/price` | pending |
| product-pricing-api-model | getCompetitivePricing | `GET /products/pricing/v0/competitivePrice` | pending |
| product-pricing-api-model | getListingOffers | `GET /products/pricing/v0/listings/{SellerSKU}/offers` | pending |
| product-pricing-api-model | getItemOffers | `GET /products/pricing/v0/items/{Asin}/offers` | implemented |
| product-pricing-api-model | getItemOffersBatch | `POST /batches/products/pricing/v0/itemOffers` | pending |
| product-pricing-api-model | getListingOffersBatch | `POST /batches/products/pricing/v0/listingOffers` | pending |
| product-pricing-api-model | getFeaturedOfferExpectedPriceBatch | `POST /batches/products/pricing/2022-05-01/offer/featuredOfferExpectedPrice` | pending |
| product-pricing-api-model | getCompetitiveSummary | `POST /batches/products/pricing/2022-05-01/items/competitiveSummary` | pending |
| product-type-definitions-api-model | searchDefinitionsProductTypes | `GET /definitions/2020-09-01/productTypes` | pending |
| product-type-definitions-api-model | getDefinitionsProductType | `GET /definitions/2020-09-01/productTypes/{productType}` | pending |
| promotions-api-model | searchPromotions | `GET /promotions/2025-12-01/promotions` | pending |
| promotions-api-model | getPromotion | `GET /promotions/2025-12-01/promotions/{promotionId}` | pending |
| promotions-api-model | getSelection | `GET /promotions/2025-12-01/promotions/{promotionId}/selections/{selectionId}` | pending |
| replenishment-api-model | getSellingPartnerMetrics | `POST /replenishment/2022-11-07/sellingPartners/metrics/search` | pending |
| replenishment-api-model | listOfferMetrics | `POST /replenishment/2022-11-07/offers/metrics/search` | pending |
| replenishment-api-model | listOffers | `POST /replenishment/2022-11-07/offers/search` | pending |
| reports-api-model | getReports | `GET /reports/2021-06-30/reports` | partial |
| reports-api-model | createReport | `POST /reports/2021-06-30/reports` | partial |
| reports-api-model | cancelReport | `DELETE /reports/2021-06-30/reports/{reportId}` | pending |
| reports-api-model | getReport | `GET /reports/2021-06-30/reports/{reportId}` | partial |
| reports-api-model | getReportSchedules | `GET /reports/2021-06-30/schedules` | newly_mapped |
| reports-api-model | createReportSchedule | `POST /reports/2021-06-30/schedules` | newly_mapped |
| reports-api-model | cancelReportSchedule | `DELETE /reports/2021-06-30/schedules/{reportScheduleId}` | newly_mapped |
| reports-api-model | getReportSchedule | `GET /reports/2021-06-30/schedules/{reportScheduleId}` | newly_mapped |
| reports-api-model | getReportDocument | `GET /reports/2021-06-30/documents/{reportDocumentId}` | partial |
| sales-api-model | getOrderMetrics | `GET /sales/v1/orderMetrics` | pending |
| seller-wallet-api-model | listAccounts | `GET /finances/transfers/wallet/2024-03-01/accounts` | pending |
| seller-wallet-api-model | getAccount | `GET /finances/transfers/wallet/2024-03-01/accounts/{accountId}` | pending |
| seller-wallet-api-model | listAccountBalances | `GET /finances/transfers/wallet/2024-03-01/accounts/{accountId}/balance` | pending |
| seller-wallet-api-model | getTransferPreview | `GET /finances/transfers/wallet/2024-03-01/transferPreview` | pending |
| seller-wallet-api-model | listAccountTransactions | `GET /finances/transfers/wallet/2024-03-01/transactions` | pending |
| seller-wallet-api-model | createTransaction | `POST /finances/transfers/wallet/2024-03-01/transactions` | pending |
| seller-wallet-api-model | getTransaction | `GET /finances/transfers/wallet/2024-03-01/transactions/{transactionId}` | pending |
| seller-wallet-api-model | listTransferSchedules | `GET /finances/transfers/wallet/2024-03-01/transferSchedules` | pending |
| seller-wallet-api-model | createTransferSchedule | `POST /finances/transfers/wallet/2024-03-01/transferSchedules` | pending |
| seller-wallet-api-model | updateTransferSchedule | `PUT /finances/transfers/wallet/2024-03-01/transferSchedules` | pending |
| seller-wallet-api-model | getTransferSchedule | `GET /finances/transfers/wallet/2024-03-01/transferSchedules/{transferScheduleId}` | pending |
| seller-wallet-api-model | deleteScheduleTransaction | `DELETE /finances/transfers/wallet/2024-03-01/transferSchedules/{transferScheduleId}` | pending |
| sellers-api-model | getMarketplaceParticipations | `GET /sellers/v1/marketplaceParticipations` | implemented |
| sellers-api-model | getAccount | `GET /sellers/v1/account` | pending |
| services-api-model | getServiceJobByServiceJobId | `GET /service/v1/serviceJobs/{serviceJobId}` | pending |
| services-api-model | cancelServiceJobByServiceJobId | `PUT /service/v1/serviceJobs/{serviceJobId}/cancellations` | pending |
| services-api-model | completeServiceJobByServiceJobId | `PUT /service/v1/serviceJobs/{serviceJobId}/completions` | pending |
| services-api-model | getServiceJobs | `GET /service/v1/serviceJobs` | pending |
| services-api-model | addAppointmentForServiceJobByServiceJobId | `POST /service/v1/serviceJobs/{serviceJobId}/appointments` | pending |
| services-api-model | rescheduleAppointmentForServiceJobByServiceJobId | `POST /service/v1/serviceJobs/{serviceJobId}/appointments/{appointmentId}` | pending |
| services-api-model | assignAppointmentResources | `PUT /service/v1/serviceJobs/{serviceJobId}/appointments/{appointmentId}/resources` | pending |
| services-api-model | setAppointmentFulfillmentData | `PUT /service/v1/serviceJobs/{serviceJobId}/appointments/{appointmentId}/fulfillment` | pending |
| services-api-model | getRangeSlotCapacity | `POST /service/v1/serviceResources/{resourceId}/capacity/range` | pending |
| services-api-model | getFixedSlotCapacity | `POST /service/v1/serviceResources/{resourceId}/capacity/fixed` | pending |
| services-api-model | updateSchedule | `PUT /service/v1/serviceResources/{resourceId}/schedules` | pending |
| services-api-model | createReservation | `POST /service/v1/reservation` | pending |
| services-api-model | updateReservation | `PUT /service/v1/reservation/{reservationId}` | pending |
| services-api-model | cancelReservation | `DELETE /service/v1/reservation/{reservationId}` | pending |
| services-api-model | getAppointmmentSlotsByJobId | `GET /service/v1/serviceJobs/{serviceJobId}/appointmentSlots` | pending |
| services-api-model | getAppointmentSlots | `GET /service/v1/appointmentSlots` | pending |
| services-api-model | createServiceDocumentUploadDestination | `POST /service/v1/documents` | pending |
| shipment-invoicing-api-model | getShipmentDetails | `GET /fba/outbound/brazil/v0/shipments/{shipmentId}` | pending |
| shipment-invoicing-api-model | submitInvoice | `POST /fba/outbound/brazil/v0/shipments/{shipmentId}/invoice` | pending |
| shipment-invoicing-api-model | getInvoiceStatus | `GET /fba/outbound/brazil/v0/shipments/{shipmentId}/invoice/status` | pending |
| shipping-api-model | createShipment | `POST /shipping/v1/shipments` | newly_mapped |
| shipping-api-model | getShipment | `GET /shipping/v1/shipments/{shipmentId}` | newly_mapped |
| shipping-api-model | cancelShipment | `POST /shipping/v1/shipments/{shipmentId}/cancel` | newly_mapped |
| shipping-api-model | purchaseLabels | `POST /shipping/v1/shipments/{shipmentId}/purchaseLabels` | newly_mapped |
| shipping-api-model | retrieveShippingLabel | `POST /shipping/v1/shipments/{shipmentId}/containers/{trackingId}/label` | newly_mapped |
| shipping-api-model | purchaseShipment | `POST /shipping/v1/purchaseShipment` | newly_mapped |
| shipping-api-model | getRates | `POST /shipping/v1/rates` | newly_mapped |
| shipping-api-model | getAccount | `GET /shipping/v1/account` | newly_mapped |
| shipping-api-model | getTrackingInformation | `GET /shipping/v1/tracking/{trackingId}` | newly_mapped |
| shipping-api-model | getRates | `POST /shipping/v2/shipments/rates` | pending |
| shipping-api-model | directPurchaseShipment | `POST /shipping/v2/shipments/directPurchase` | newly_mapped |
| shipping-api-model | purchaseShipment | `POST /shipping/v2/shipments` | pending |
| shipping-api-model | oneClickShipment | `POST /shipping/v2/oneClickShipment` | pending |
| shipping-api-model | getTracking | `GET /shipping/v2/tracking` | pending |
| shipping-api-model | getShipmentDocuments | `GET /shipping/v2/shipments/{shipmentId}/documents` | pending |
| shipping-api-model | cancelShipment | `PUT /shipping/v2/shipments/{shipmentId}/cancel` | pending |
| shipping-api-model | getAdditionalInputs | `GET /shipping/v2/shipments/additionalInputs/schema` | pending |
| shipping-api-model | getCarrierAccountFormInputs | `GET /shipping/v2/carrierAccountFormInputs` | newly_mapped |
| shipping-api-model | getCarrierAccounts | `PUT /shipping/v2/carrierAccounts` | newly_mapped |
| shipping-api-model | linkCarrierAccount | `PUT /shipping/v2/carrierAccounts/{carrierId}` | newly_mapped |
| shipping-api-model | linkCarrierAccount | `POST /shipping/v2/carrierAccounts/{carrierId}` | newly_mapped |
| shipping-api-model | unlinkCarrierAccount | `PUT /shipping/v2/carrierAccounts/{carrierId}/unlink` | newly_mapped |
| shipping-api-model | generateCollectionForm | `POST /shipping/v2/collectionForms` | newly_mapped |
| shipping-api-model | getCollectionFormHistory | `PUT /shipping/v2/collectionForms/history` | newly_mapped |
| shipping-api-model | getUnmanifestedShipments | `PUT /shipping/v2/unmanifestedShipments` | newly_mapped |
| shipping-api-model | getCollectionForm | `GET /shipping/v2/collectionForms/{collectionFormId}` | newly_mapped |
| shipping-api-model | getAccessPoints | `GET /shipping/v2/accessPoints` | pending |
| shipping-api-model | submitNdrFeedback | `POST /shipping/v2/ndrFeedback` | pending |
| shipping-api-model | createClaim | `POST /shipping/v2/claims` | newly_mapped |
| solicitations-api-model | getSolicitationActionsForOrder | `GET /solicitations/v1/orders/{amazonOrderId}` | pending |
| solicitations-api-model | createProductReviewAndSellerFeedbackSolicitation | `POST /solicitations/v1/orders/{amazonOrderId}/solicitations/productReviewAndSellerFeedback` | pending |
| supply-sources-api-model | getSupplySources | `GET /supplySources/2020-07-01/supplySources` | pending |
| supply-sources-api-model | createSupplySource | `POST /supplySources/2020-07-01/supplySources` | pending |
| supply-sources-api-model | getSupplySource | `GET /supplySources/2020-07-01/supplySources/{supplySourceId}` | pending |
| supply-sources-api-model | updateSupplySource | `PUT /supplySources/2020-07-01/supplySources/{supplySourceId}` | pending |
| supply-sources-api-model | archiveSupplySource | `DELETE /supplySources/2020-07-01/supplySources/{supplySourceId}` | pending |
| supply-sources-api-model | updateSupplySourceStatus | `PUT /supplySources/2020-07-01/supplySources/{supplySourceId}/status` | pending |
| support-api-model | listCases | `POST /support/2025-02-01/cases` | pending |
| support-api-model | getCase | `GET /support/2025-02-01/cases/{caseId}` | pending |
| support-api-model | listContacts | `GET /support/2025-02-01/cases/{caseId}/contacts` | pending |
| tokens-api-model | createRestrictedDataToken | `POST /tokens/2021-03-01/restrictedDataToken` | partial |
| tracking-api-model | getShipmentTracking | `GET /tracking/2026-01-30/shipments/track` | newly_mapped |
| uploads-api-model | createUploadDestinationForResource | `POST /uploads/2020-11-01/uploadDestinations/{resource}` | pending |
| vehicles-api-model | getVehicles | `GET /catalog/2024-11-01/automotive/vehicles` | pending |

## Boundaries

The 59 existing MCP tools include 28 local orchestration tools and 31 provider-facing tools. This is not 59 API endpoints. The old audit contains 39 vendor-only rows and explicit legacy exclusions. The current model snapshot includes older versions and specialized programs; presence is not live eligibility. Newly mapped rows still require semantic/role/region review. Ads has a separate contract inventory and is not included in the SP-API counts.

Source: https://github.com/amzn/selling-partner-api-models/tree/6ff4ad1fddb377a8febd5a8a300575703d6ca93e/models

See model_review.md for audit corrections and MASTER_SP_API_MAP.json for full audit-to-contract lineage.
