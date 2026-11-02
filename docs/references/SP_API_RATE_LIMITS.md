# SP-API Rate Limits — Consolidated Reference

**Companion file:** `SP_API_ENDPOINT_AUDIT.md` (329 endpoints, 53 APIs) ka rate-limit saathi. Audit me har endpoint ke saath uska rate darj hai; ye file limits ko ek jagah jama karti hai, throttling ka model samjhati hai, aur batati hai ki kya ab bhi verify nahi ho paya hai.

**Source rule (sakht):** Is file me "verified" sirf wahi number hai jo is pass me official docs site `developer-docs.amazon.com` ke page par khud dikha ho (operation ka Usage Plan table, ya dedicated `...-api-rate-limits` page, ya official guide). Doosri sites (mirror, SDK, blog) se mili values ko verified nahi mana gaya hai — wo jahan zaroori thi, wahan sirf "hint" keh kar alag se likhi gayi hain, verified table me nahi.

**"Default" ka matlab:** Official pages par likha hota hai ki table me default rate aur burst values hain. Jin selling partners ko zyada throughput chahiye, unhe zyada rate/burst mil sakta hai. Isliye table ke numbers ko hardcode karne ki jagah live response header (neeche Section 1 me) se milana behtar hai.

**Docs ki date:** Zyadatar official pages September 2026 me update hue dikhe (updated 2026-09-09 / 2026-09-10). Ye file October 2026 ki docs-state ko darj karti hai; Amazon limits badal sakta hai.

**Rate ki unit:** Har jagah rate = requests per second hai, jab tak kuch aur na likha ho. Burst = ek saath bhej sakne wale requests ki sankhya (token bucket ka size).

---

## 1. Throttling kaise kaam karta hai

### 1.1 Token bucket model (restore rate + burst)

SP-API token bucket algorithm istemal karta hai:

- **Restore rate (rate):** Har second bucket me itne tokens judte hain. Example: rate 0.5 ka matlab har 2 second me 1 token.
- **Burst:** Bucket ka maximum size. Ek saath itne requests bhej sakte ho, jab tak bucket me tokens hon.
- **Har request 1 token kharch karta hai.** Bucket khali ho to request throttle ho jati hai — matlab us waqt request reject ho jati hai, aur dobara koshish karni padti hai.
- **Do limit ek saath lag sakti hain:** Ek operation par per-account-application pair ki limit bhi ho sakti hai aur per-application limit bhi. Jo threshold pehle pahunche, wahi lagega. (Example: Listings Items me dono tarah ki limits hain — Section 4.3 dekho.)

### 1.2 Limit kis par lagti hai — scope

- **Zyadatar operations:** Limit **selling partner + application ke pair** par lagti hai. Matlab ek seller ke liye ek app ki calls alag gini jati hain.
- **Kuch operations alag criteria par plan hote hain:** Grantless operations (jinke liye seller ka refresh token nahi chahiye) is pair wale niyam ke exception hain — unki planning doosre criteria par hoti hai.
- **Region/store ka farq:** Limits store-specific seller IDs se judi hoti hain, isliye NA/EU/FE me alag-alag seller ke liye alag counting ho sakti hai.
- **Application-level limit:** Ye ek universal threshold hai jo us application ke **saare** selling partners par ek saath lagta hai. Matlab ek app ke saare sellers ki calls mil kar is limit ko chhoo sakti hain.

### 1.3 Limit paar ho to kya hota hai — 429

- Limit paar karne par API **429 (Too Many Requests)** error deta hai.
- **Retry-After header ke baare me:** Official docs pages par SP-API 429 ke saath Retry-After header bhejne ka koi spasht bayaan is pass me nahi mila. Isliye ye file ye daava **nahi** karti ki Retry-After header milta hai. Retry ka documented tareeka neeche diya gaya hai, wahi istemal karo.
- **429 ko lekar ghabrao mat, code me sambhalo:** Official guide kehta hai ki kuch transient (chand) 429s aana normal hai — application ko inhe handle karne ke liye banaya jana chahiye, na ki ye maan kar chalna chahiye ki 429 kabhi nahi aayega.

### 1.4 Retry ka documented tareeka

Official optimize guide ke mutabiq:

1. **Retry + exponential back-off + jitter:** Har retry ke beech ka waqt badhate jao (exponential), aur usme thoda random jitter milao taaki saare clients ek saath retry na karen.
2. **Maximum delay aur maximum retries tay karo:** Bina seema ke retry mat karo.
3. **Spiky traffic se bacho:** Requests ko uniform failao, ek saath dher mat bhejo. Rate limiter istemal karo.
4. **Pre-built SDKs istemal karo:** Unme built-in rate limiter hota hai.
5. **Calls kam karo:** Cache istemal karo, batch APIs istemal karo jahan ho, polling ki jagah notifications istemal karo, queued requests ko stagger (thoda-thoda karke) bhejo.
6. **Headers se milao:** Apni call rate ko response headers me mili limits se compare karo, aur documented limits ka palan karo.

### 1.5 `x-amzn-RateLimit-Limit` header — fayda aur seema

- Ye response header us operation ke liye **per account-application pair** ki limits batata hai, **jab available ho**.
- **Is par poori tarah depend mat karo** — ye best-effort hai:
  - Ye sirf HTTP 20x, 400 aur 404 responses par milta hai.
  - Throttled (429), unauthorized ya unauthenticated responses par ye **kabhi nahi** milta.
  - Isme doosri usage-plan limits (jaise per-application limit) **shaamil nahi** hoti hain.
- Dynamic plans ke liye guide kehta hai: header ko padho, timer hardcode mat karo, events par code karo na ki loops par.

### 1.6 Standard plan vs dynamic plan

- **Standard plan:** Fixed (static) rate aur burst values.
- **Dynamic plan:** Seller ke business metrics ke hisaab se limit apne aap adjust hoti hai — **request frequency se nahi**. Business badhe to limit badh sakti hai, aur ghat bhi sakti hai.
- Amazon limits kabhi bhi badha sakta hai. Agar reference-doc wale rates par kami ki jati hai, to uski soochna pehle di jati hai.

### 1.7 Sandbox ki limits (testing ke liye, production ke liye nahi)

- Hosted sandbox me throttling: **rate 5 req/sec, burst 15 — saare operations ke liye ek jaisa**.
- **Sandbox me rate limits test nahi ho sakte.** Sandbox functionality check karne ke liye hai, scalability test karne ke liye nahi.
- Sandbox calls ke liye Restricted Data Token (RDT) production se lena hota hai.
- Sandbox endpoints: NA `https://sandbox.sellingpartnerapi-na.amazon.com`, EU `https://sandbox.sellingpartnerapi-eu.amazon.com`, FE `https://sandbox.sellingpartnerapi-fe.amazon.com`.

### 1.8 Listings Items ke 429 messages (khaas)

Listings Items API par 429 ka message batata hai ki kaun si limit lagi hai:

- "frequency ... greater than what is allowed for the application" = application limit lagi.
- "... for relationships" = relationship-update wale attributes (jaise `child_parent_sku_relationship`, `package_contains_sku`) ki limit lagi.
- "... for product data" = product-data attributes (jaise `item_name`) ki limit lagi.

---

## 2. Verified limits table (official docs se confirm)

Neeche har API ke operations, unka version, rate aur burst hai — sab is pass me official docs pages par khud dekhe gaye hain. Jahan scope official page par likha tha (jaise dedicated rate-limits pages par "per account-application pair"), wahan note kiya gaya hai; jahan reference page par scope label nahi tha, wahan scope ka daava nahi kiya gaya hai.

### Orders API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| getOrders | v0 (deprecated) | 0.0167 | 20 |
| getOrder | v0 (deprecated) | 0.5 | 30 |
| getOrderBuyerInfo | v0 (deprecated) | 0.5 | 30 |
| getOrderAddress | v0 (deprecated) | 0.5 | 30 |
| getOrderItems | v0 (deprecated) | 0.5 | 30 |
| getOrderItemsBuyerInfo | v0 (deprecated) | 0.5 | 30 |
| updateShipmentStatus | v0 | 5 | 15 |
| getOrderRegulatedInfo | v0 (deprecated) | 0.5 | 30 |
| updateVerificationStatus | v0 | 0.5 | 30 |
| searchOrders | v2026-01-01 | 0.0056 | 20 |

Note: v2026-01-01 ka 0.0056/sec matlab burst khatam hone ke baad lagbhag 20 requests per hour ki sustained speed hai. v2026-01-01 ke baaki operations (jaise getOrder) is pass me verify nahi ho paye — Section 5 dekho.

### Listings Items API

**Per-operation reference pages (2021-08-01 path):**

| Operation | Version | Rate | Burst |
|---|---|---|---|
| getListingsItem | 2021-08-01 | 5 | 10 |
| putListingsItem | 2021-08-01 | 5 | 10 |
| deleteListingsItem | 2021-08-01 | 5 | 5 |
| searchListingsItems | 2021-08-01 | 5 | 5 |

**Dedicated Listings Items rate-limits page (do tables, dono official):**

Is page par do tables hain, lekin text fetch me unke version/scope labels nahi dikhe — isliye unhe version-wise assign nahi kiya gaya hai:

- Table 1: delete/get/patch/put/search — sab ka per account-application pair rate 5, per-application limit 100 (patch ke liye 500), burst 5.
- Table 2: delete/patch/put — per account-application pair rate 5, per-application limit 100 (patch ke liye 500), burst 10. Is table me get/search maujood nahi hain.

**Tension (dhyaan se padho):** Burst ko lekar official docs ke andar hi alag-alag figures hain — per-operation pages par get/put 10 aur delete/search 5 hai, jabki dedicated page ki tables me burst 5 ya 10 hai. Code me in tables ko hardcode karne ki jagah live `x-amzn-RateLimit-Limit` header ko final maano. patchListingsItem ka per-operation page is pass me sirf schema dikha paya (rate table render nahi hui), isliye patch ki per-operation page wali rate/burst yahan darj nahi hai — dedicated page wali values upar di gayi hain.

**Listings ke khaas case limits (dedicated page se):** Relationship-update wale attributes (child_parent_sku_relationship, package_contains_sku) — 100 requests per application per second. Product-data attributes (jaise item_name) — 100 requests per application per second. Validation previews — 20 requests per application per second.

### Listings Restrictions API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| getListingsRestrictions | 2021-08-01 | 5 | 10 |

### Product Type Definitions API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| searchDefinitionsProductTypes | 2020-09-01 | 5 | 10 |
| getDefinitionsProductType | 2020-09-01 | 5 | 10 |

Dono operations par note hai: default 5/10; selling partner specific values variable ho sakti hain.

### Catalog Items API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| searchCatalogItems | 2022-04-01 | 2 | 2 |
| getCatalogItem | 2022-04-01 | 2 | 2 |

Catalog v0 is pass me verify nahi ho paya — current official pages par sirf 2022-04-01 path dikhta hai (Section 5 dekho).

### Product Pricing API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| getPricing | v0 | 0.5 | 1 |
| getCompetitivePricing | v0 | 0.5 | 1 |
| getListingOffers | v0 | 1 | 2 |
| getItemOffers | v0 | 0.5 | 1 |

Batch operations (getListingOffersBatch, getItemOffersBatch) is pass me verify nahi ho paye — unke pages par sirf schema dikha (Section 5 dekho).

### Product Fees API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| getMyFeesEstimates (POST /products/fees/v0/feesEstimate) | v0 | 0.5 | 1 |
| getMyFeesEstimateForSKU | v0 | 1 | 2 |
| getMyFeesEstimateForASIN | v0 | 1 | 2 |

Note: Singular naam `getMyFeesEstimate` ek alag operation ke taur par official pages par nahi mila.

### Feeds API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| createFeed | 2021-06-30 | 0.0083 | 15 |
| getFeed | 2021-06-30 | 2 | 15 |
| cancelFeed | 2021-06-30 | 2 | 15 |
| getFeeds | 2021-06-30 | 0.0222 | 10 |
| createFeedDocument | 2021-06-30 | 0.5 | 15 |
| getFeedDocument | 2021-06-30 | 0.0222 | 10 |

Feeds ka current version v2021-06-30 hai. createFeed ke page par note hai ki JSON_LISTINGS_FEED ke liye limit alag hai — wo processing limit Section 4.2 me hai. XML/flat-file product-listing feeds deprecated hain.

### Reports API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| getReport | 2021-06-30 | 2 | 15 |
| cancelReport | 2021-06-30 | 0.0222 | 10 |
| getReports | 2021-06-30 | 0.0222 | 10 |
| getReportDocument | 2021-06-30 | 0.0167 | 15 |
| getReportSchedule | 2021-06-30 | 0.0222 | 10 |
| getReportSchedules | 2021-06-30 | 0.0222 | 10 |
| cancelReportSchedule | 2021-06-30 | 0.0222 | 10 |

createReport aur createReportSchedule is pass me verify nahi ho paye — unke pages par sirf schema dikha (Section 5 dekho).

### FBA Inventory API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| getInventorySummaries | v1 | 2 | 2 |

Note: Is operation ka official page pehle ek baar docs-site 429 ki wajah se nahi khula tha; dobara koshish par khul gaya aur 2/2 confirm hua. `getInventorySummariesBatch` naam ka operation v1 reference me nahi hai.

### Fulfillment Outbound API

**v2020-07-01 (dedicated rate-limits page se, per account-application pair):**

| Operation | Rate | Burst |
|---|---|---|
| listAllFulfillmentOrders | 2 | 30 |
| createFulfillmentOrder | 2 | 30 |
| getFulfillmentOrder | 2 | 30 |
| updateFulfillmentOrder | 2 | 30 |
| cancelFulfillmentOrder | 2 | 30 |
| getFulfillmentPreview | 2 | 30 |
| listReturnReasonCodes | 2 | 30 |
| createFulfillmentReturn | 2 | 30 |
| getPackageTrackingDetails | 2 | 30 |
| getFeatures | 2 | 30 |
| getFeatureInventory | 2 | 30 |
| getFeatureSKU | 2 | 30 |

**deliveryOffers — contradiction (donon official pages):** Dedicated rate-limits page (updated 2026-09-30) kehta hai **10/30**, jabki operation ka apna reference page kehta hai **5/30**. Dono official hain; isliye yahan ek ko final keh kar nahi likha gaya hai. Hardcode karne se pehle live header se confirm karo.

`submitFulfillmentOrderStatusUpdate` sandbox-only operation hai — iski koi production rate/burst publish nahi hui hai.

**v2026-07-04 (per-operation reference pages, path se version confirm):**

| Operation | Rate | Burst |
|---|---|---|
| getOffers | 5 | 30 |
| getOrderPreview | 2 | 30 |
| listOrders | 2 | 30 |
| updateOrder | 2 | 30 |
| cancelOrder | 2 | 30 |

v2026-07-04 ke createOrder (page par Usage Plan table nahi dikhi), getOrder (slug collision — slug seller Orders v0 ke getOrder par khulta hai), updateOrderStatus aur updatePackage (sirf sandbox guide me dikhe) verify nahi ho paye.

### Merchant Fulfillment API (v0)

| Operation | Rate | Burst |
|---|---|---|
| getEligibleShipmentServices | 6 | 12 |
| cancelShipment | 1 | 1 |
| createShipment | 2 | 2 |
| getAdditionalSellerInputs | 1 | 1 |

Note: getEligibleShipmentServices par official page 6/12 kehta hai, jabki mirror/SDK pages par purana 5/10 faila hua hai — official page ko maano. getShipment is pass me verify nahi ho paya (slug collision — slug FBA Inbound v2024-03-20 ke getShipment par khulta hai).

### Easy Ship API (v2022-03-23)

| Operation | Rate | Burst |
|---|---|---|
| listHandoverSlots | 1 | 5 |
| createScheduledPackage | 1 | 5 |
| getScheduledPackage | 1 | 5 |
| updateScheduledPackages | 1 | 5 |
| createScheduledPackageBulk | 1 | 5 |

### Shipping API (v2)

| Operation | Rate | Burst |
|---|---|---|
| purchaseShipment | 5 | publish nahi hua |
| getRates | 5 | publish nahi hua |
| oneClickShipment | 5 | publish nahi hua |
| getTracking | 5 | publish nahi hua |
| getShipmentDocuments | 5 | publish nahi hua |
| cancelShipment | 5 | publish nahi hua |
| getAccessPoints (UK only) | 5 | publish nahi hua |
| submitNdrFeedback (IN only) | 5 | publish nahi hua |
| getAdditionalInputs | 5 | publish nahi hua |
| createClaim (IN only) | 5 | publish nahi hua |

**Zaroori note:** Official v2 reference table me sirf "Default Quota — 5 Requests Per Second" hai, burst ka column hi nahi hai, aur page ka text kehta hai ki table sirf default rate batati hai. Isliye Shipping v2 ke liye yahan koi burst figure **guess karke nahi likhi gayi hai** — v1 model ya mirror se burst copy karna galat hoga. getShipment aur getAccount v2 operation list me nahi hain (getShipment v1 ka operation hai).

### Notifications API (v1)

| Operation | Rate | Burst | Note |
|---|---|---|---|
| getSubscription | 1 | 5 | seller-authorized |
| getSubscriptionById | 1 | 5 | grantless |
| deleteSubscriptionById | 1 | 5 | grantless |
| getDestinations | 1 | 5 | grantless |
| createDestination | 1 | 5 | grantless |
| getDestination | 1 | 5 | grantless |
| deleteDestination | 1 | 5 | grantless |

createSubscription is pass me verify nahi ho paya (page par sirf schema ka tukda dikha, Usage Plan nahi). deleteSubscription aur createSubscriptionById current v1 guide ki operation list me nahi hain.

### Tokens API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| createRestrictedDataToken | 2021-03-01 | 1 | 10 |

### Sellers API (v1)

| Operation | Rate | Burst |
|---|---|---|
| getMarketplaceParticipations | 0.016 | 15 |
| getAccount | 0.016 | 15 |

0.016/sec matlab lagbhag 1 request per minute. getAccount guide ke mutabiq EU-only hai. Singular naam `getMarketplaceParticipation` Sellers v1 ka operation nahi hai.

### Application Management API

| Operation | Version | Rate | Burst |
|---|---|---|---|
| rotateApplicationClientSecret | 2023-11-30 | 0.0167 | 1 |

Ye grantless operation hai. Guide me sirf yahi ek operation listed hai — `getApplications` naam ka operation nahi hai, aur `rotateClientSecret` naam se bhi koi operation nahi hai (asli naam upar wala hai).

### App Integrations API (v2024-04-01)

| Operation | Rate | Burst |
|---|---|---|
| createNotification | 1 | 5 |
| deleteNotifications | 1 | 5 |
| recordActionFeedback | 1 | 5 |

Note: Task list wale lambe naam (createAppIntegrationsNotifications, deleteAppIntegrationsNotifications, recordAppIntegrationsFeedback) current guide me nahi hain — asli operation naam upar wale hain. deleteNotifications POST se hota hai (DELETE method se nahi).

### Messaging API (v1)

| Operation | Rate | Burst |
|---|---|---|
| createConfirmDeliveryDetails | 1 | 5 |
| createConfirmOrderDetails | 1 | 5 |
| createConfirmServiceDetails | 1 | 5 |
| createDigitalAccessKey | 1 | 5 |
| createUnexpectedProblem | 1 | 5 |
| createWarranty | 1 | 5 |
| createLegalDisclosure | 1 | 5 |
| getAttributes | 1 | 5 |
| getMessagingActionsForOrder | 1 | 5 |
| confirmCustomizationDetails | 1 | 5 |

Note: `createConfirmCustomDetails` naam ka slug 404 deta hai — asli operation `confirmCustomizationDetails` hai. `createNegativeFeedbackRemoval` Messaging v1 me nahi hai (slug 404, guide ki list me bhi nahi) — audit file me is par jo dispute flag tha, wo sahi tha.

### Solicitations API (v1)

| Operation | Rate | Burst |
|---|---|---|
| createProductReviewAndSellerFeedbackSolicitation | 1 | 5 |
| getSolicitationActionsForOrder | 1 | 5 |

Note: getSolicitationActionsForOrder ka page pehle docs-site 429 ki wajah se nahi khula tha; dobara koshish par khul gaya aur 1/5 confirm hua.

### Customer Feedback API (2024-06-01, dedicated rate-limits table, per account-application pair)

| Operation | Rate | Burst |
|---|---|---|
| getItemReviewTopics | 1 | 10 |
| getItemReviewTrends | 1 | 10 |
| getBrowseNodeReviewTopics | 1 | 10 |
| getBrowseNodeReviewTrends | 1 | 10 |
| getBrowseNodeReturnTopics | 1 | 10 |
| getBrowseNodeReturnTrends | 1 | 10 |
| getItemBrowseNode | 1 | 10 |

Note: In operations ke reference pages par text fetch me Usage Plan nahi dikhta, lekin dedicated rate-limits table authoritative hai — wahi upar darj hai.

### Services API (v1)

| Operation | Rate | Burst |
|---|---|---|
| getServiceJobs | 10 | 40 |
| getServiceJobByServiceJobId | 20 | 40 |
| addAppointmentForServiceJobByServiceJobId | 5 | 20 |
| rescheduleAppointmentForServiceJobByServiceJobId | 5 | 20 |
| cancelServiceJobByServiceJobId | 5 | 20 |
| completeServiceJobByServiceJobId | 5 | 20 |

Note: Services ke rates "sab kuch lagbhag 1 req/sec" wali aam dhaarna se kaafi zyada hain — ye official reference pages ke Usage Plan tables se liye gaye hain.

### Shipment Invoicing API (v0, Brazil FBA)

| Operation | Rate | Burst |
|---|---|---|
| getInvoiceStatus | 1.133 | 25 |

Note: Rate 1.133 non-integer hai, jaisa official page par chhapa hai — ise 1 par round mat karo. Path-verified: `/fba/outbound/brazil/v0/shipments/{shipmentId}/invoice/status`, Brazil marketplace only. Brazil wale `submitInvoice` aur `getShipmentDetails` is pass me verify nahi ho paye (slug Vendor DF operations par khulte hain).

### Amazon Warehousing and Distribution (AWD) API (2024-05-09)

| Operation | Rate | Burst |
|---|---|---|
| listInventory | 2 | 2 |
| createInbound | 1 | 1 |
| getInboundShipment | 2 | 2 |
| listInboundShipments | 1 | 1 |
| getInbound | 2 | 2 |
| updateInbound | 1 | 1 |
| cancelInbound | 1 | 1 |
| confirmInbound | 1 | 1 |
| getInboundShipmentLabels | 1 | 2 |
| updateInboundShipmentTransportDetails | 1 | 1 |
| checkInboundEligibility | 1 | 1 |

Note: `createInboundShipment` naam se koi alag operation nahi mila — asli operation `createInbound` hai.

### Replenishment API (2022-11-07)

| Operation | Rate | Burst |
|---|---|---|
| listOfferMetrics | 1 | 1 |

Path `/replenishment/2022-11-07/offers/metrics/search`; sellers aur vendors dono. getSellingPartnerMetrics is pass me verify nahi ho paya (page par Usage Plan table nahi dikhi).

### Supply Sources API (2020-07-01, dedicated rate-limits table, per account-application pair)

| Operation | Rate | Burst |
|---|---|---|
| getSupplySources | 10 | 10 |
| createSupplySource | 2 | 2 |
| getSupplySource | 40 | 40 |
| updateSupplySource | 1 | 1 |
| archiveSupplySource | 20 | 20 |
| updateSupplySourceStatus | 20 | 20 |

Note: Reference pages par text fetch me Usage Plan nahi dikhta, lekin dedicated rate-limits table authoritative hai.

### A+ Content API (2020-11-01)

| Operation | Rate | Burst |
|---|---|---|
| searchContentDocuments | 10 | 10 |
| getContentDocument | 10 | 10 |
| createContentDocument | 10 | 10 |
| updateContentDocument | 10 | 10 |
| listContentDocumentAsinRelations | 10 | 10 |
| postContentDocumentAsinRelations | 10 | 10 |
| validateContentDocumentAsinRelations | 10 | 10 |

Note: `validateContentDocument` shorthand wala slug 404 deta hai — asli operation `validateContentDocumentAsinRelations` hai. `suspendContentDocument` naam se koi standalone operation nahi mila — suspension `postContentDocumentAsinRelations` ka side effect bataya gaya hai.

### Vehicles API (2024-11-01, dedicated rate-limits table, per account-application pair)

| Operation | Rate | Burst |
|---|---|---|
| getVehicles | 20 | 5 |

Note: Rate (20) burst (5) se zyada hai, jaisa official table par chhapa hai — ise 20/20 par "theek" mat karo. Path `/catalog/2024-11-01/automotive/vehicles`. Dedicated table par iske alawa koi operation nahi hai.

### Vendor Direct Fulfillment APIs (v1 — sirf path-verified operations)

| Operation | API | Rate | Burst |
|---|---|---|---|
| submitInventoryUpdate | DF Inventory v1 | 10 | 10 |
| submitInvoice | DF Payments v1 | 10 | 10 |
| getTransactionStatus | DF Transactions v1 | 10 | 10 |
| getShippingLabel | DF Shipping v1 | 10 | 10 |
| getPackingSlip | DF Shipping v1 | 10 | 10 |
| getCustomerInvoices | DF Shipping v1 | 10 | 10 |
| getCustomerInvoice | DF Shipping v1 | 10 | 10 |

2021-12-28 variants is pass me alag se verify nahi ho paye — unke slugs v1 pages par khulte hain ya list pages par operation nahi dikhte (Section 5 dekho). DF Inventory v1 me `getInventory` naam ka operation nahi hai (sirf submitInventoryUpdate).

### Vendor Orders / Shipping / Payments APIs (v1 — sirf path-verified operations)

| Operation | API (path se) | Rate | Burst |
|---|---|---|---|
| submitAcknowledgement | Vendor Orders v1 | 10 | 10 |
| getShipmentDetails | Vendor Shipping v1 | 10 | 10 |
| submitShipmentConfirmations | Vendor Shipping v1 | 10 | 10 |
| submitInvoices | Vendor Payments v1 | 10 | 10 |

Note: Ye values unke SP-API paths se verify hui hain, lekin pages par "Retail Procurement" label nahi tha — isliye inhe Retail Procurement family ka keh kar darj nahi kiya gaya hai. Vendor DF Orders v1/2021-12-28 ke getOrders/getOrder aur Retail Procurement ke getShipments/getShipment is pass me verify nahi ho paye (slugs seller Orders ya FBA Inbound pages par khulte hain).

### FBA Inbound API (v2024-03-20 — sirf ek path-verified operation)

| Operation | Rate | Burst |
|---|---|---|
| getShipment | 2 | 6 |

Note: Ye value Merchant Fulfillment ke getShipment slug ki collision se mili hai — khula page path se v2024-03-20 ka getShipment tha (`/inbound/fba/2024-03-20/inboundPlans//shipments/`), isliye yahan darj hai. v2024-03-20 ke baaki saare operations is pass me verify nahi ho paye (Section 5 dekho).

---

## 3. Audit me darj values jo is pass me re-confirm nahi ho payi

Neeche wali values **audit file me darj hain** (ya mirror/SDK hints se match karti hain), lekin is pass me official docs pages par dobara confirm nahi ho payi hain — isliye inhe Section 2 ki verified table me **nahi** dala gaya hai. Inhe istemal karne se pehle official page ya live header se confirm kar lo.

| API / Operation | Audit me darj value | Is pass me re-confirm kyun nahi hua |
|---|---|---|
| Finances v0: listFinancialEventGroups, listFinancialEvents, listFinancialEventsByGroupId, listFinancialEventsByOrderId | 0.5 / 30 | Official reference pages text fetch me sirf summary dikhi, Usage Plan table render nahi hui |
| FBA Inbound v0: saare operations (getInboundGuidance, createInboundShipmentPlan, updateInboundShipment, createInboundShipment, getPreorderInfo, confirmPreorder, getPrepInstructions, getTransportDetails, getLabels, getBillOfLading, getShipments, getShipmentItemsByShipmentId, putTransportDetails, voidTransport, estimateTransport, confirmTransport, getShipmentItems) | 2 / 30 | Official pages se re-confirm nahi hua; mirror/SDK hints 2/30 se match karte hain, lekin wo verified nahi hain |
| FBA Small and Light v1: getSmallAndLightEnrollmentBySellerSKU, getSmallAndLightEligibilityBySellerSKU | 2 / 10 | Official pages se re-confirm nahi hua; mirror hints se match karta hai |
| FBA Small and Light v1: putSmallAndLightEnrollmentBySellerSKU, deleteSmallAndLightEnrollmentBySellerSKU | 2 / 5 | Official pages se re-confirm nahi hua; mirror hints se match karta hai |
| FBA Small and Light v1: getSmallAndLightFeePreview | 1 / 3 | Official pages se re-confirm nahi hua; mirror hints se match karta hai |
| Sales v1: getOrderMetrics | 0.5 / 15 | Is pass me official page se re-confirm nahi hua; mirror hint 0.5/15 se match karta hai |
| Data Kiosk: createQuery | 0.0167 / 15 | Data Kiosk guide/overview pages par Usage Plan tables nahi hain |
| Data Kiosk: getQuery | 2 / 15 | Data Kiosk guide/overview pages par Usage Plan tables nahi hain |
| Data Kiosk: getQueries, cancelQuery | 0.0222 / 10 (audit ke reference-page note se) | Data Kiosk pages par Usage Plan tables nahi hain; audit ke andar hi in par conflicting notes the — Section 6, point 15 dekho |
| Finance Remittance v2026-03-17: getRemittance, getRemittanceHeaders | rate unverified (audit me bhi) | Audit me paths/roles/regions mile the, rate dono pass me nahi mila; is pass me leaf ko ye API docs searches me hi nahi mili |
| Uploads v2020-11-01: createUploadDestinationForResource | rate unverified (audit me bhi) | Is pass me official reference page par HTTP 403 (access denied) mila |
| Seller Wallet v2024-03-01: saare operations | rate unverified (audit me bhi) | Kisi bhi source me usage-plan values nahi mili; audit ke mutabiq Seller Wallet rate-limits page moved/not-found tha; ye API private beta batayi gayi hai |
| Support API v2025-02-01: getCase, listCases, listContacts | rate unverified (audit me bhi) | Audit me docs 429s ki wajah se nahi khule; is pass me koi SP-API reference page nahi mila |
| Promotions API 2025-12-01: searchPromotions, getPromotion, getSelection | rate unverified (audit me bhi) | Koi official rate-limits page nahi mila; purane naam wale slugs 404 dete hain |
| FBA Inbound v2024-03-20: getShipment ke alawa saare operations | rate unverified (audit me bhi) | Official reference page sirf summary dikhi; is version ke liye mirror usage-plan tables nahi mili |
| Catalog v0 | sirf deprecated status darj (audit me timeout) | Current official pages par sirf 2022-04-01 path dikhta hai |
| Listings Items 2020-09-01 (alag version ke taur par) | — | Current official pages par sirf 2021-08-01 path dikhta hai; 2020 ke liye alag usage-plan table nahi mili |
| Orders v2026-01-01: searchOrders ke alawa (jaise getOrder) | — | v2026 getOrder ke liye alag official reference page nahi mila; endpoint sirf non-official sources me dikha |

**Small and Light program note (unverified, isliye sirf note hai):** Ek model note ke mutabiq Small and Light program US/EU me September 2023 me sunset bataya gaya tha (JP me 2024). Ye official docs se confirm nahi hua hai — program ki current status ko alag se verify karo, is note ko final mat maano.

**Finances v0 deprecation note (unverified, third-party):** Ek third-party deprecation summary ke mutabiq Finances v0 list calls 2026-07-21 ko deprecated aur 2026-08-27 ko remove ho gayi hain, jagah Finances v2024-06-19 `listTransactions` ne li hai. Ye official docs se confirm nahi hua hai — istemal se pehle official deprecation schedule check karo.

---

## 4. Special limits

### 4.1 Restricted operations aur Restricted Data Token (RDT)

Tokens API guide ke mutabiq neeche wale operations **restricted** hain — inhe call karne ke liye Restricted Data Token chahiye hota hai (jo `createRestrictedDataToken` se milta hai, ya kisi delegator app se):

- **Vendor Direct Fulfillment Orders:** getOrders, getOrder (v1 aur v2021-12-28 dono)
- **Vendor Direct Fulfillment Shipping:** getShippingLabel, getShippingLabels, getPackingSlip, getPackingSlips, getCustomerInvoice, getCustomerInvoices, createShippingLabels (v2021-12-28 subset me kam operations)
- **Easy Ship v2022-03-23:** createScheduledPackageBulk
- **Merchant Fulfillment:** getShipment, cancelShipment, cancelShipmentOld, createShipment
- **Orders API:** getOrders, getOrder, getOrderItems, getOrderRegulatedInfo, getOrderAddress, getOrderBuyerInfo, getOrderItemsBuyerInfo
- **Reports API:** getReportDocument
- **Shipment Invoicing:** getShipmentDetails
- **Shipping API:** getShipment

Note: Orders v2026-01-01 is restricted list me nahi dikha. RDT banane wale operation `createRestrictedDataToken` ki apni limit 1/10 hai (Section 2, Tokens). RDT ke liye iske alawa koi alag "rate limit" official guide me nahi mili.

### 4.2 Feeds aur Reports ki processing limits

- **Feeds — JSON_LISTINGS_FEED:** Feeds guide ki table ke mutabiq JSON_LISTINGS_FEED ke liye alag limit hai — **5 feed submissions har 5 minute me, aur 1,500–25,000 messages per feed**. Ye createFeed ke 0.0083/15 wale usage plan se alag, feed-content level ki limit hai.
- **Feeds — mirror figures (official se verify nahi hui):** Kuch mirror sites par 30,000–50,000 updates per feed, ek feed har 20 minute, aur file 10 MiB se neeche jaisi figures hain. Ye official docs se confirm nahi hui hain, isliye verified limits me shaamil nahi ki gayi hain.
- **Reports processing limits:** Reports ke liye operation rates ke alawa koi alag processing limit (jaise schedule ki sankhya ya report size) official docs se is pass me nahi mili — isliye yahan koi processing limit darj nahi ki gayi hai.

### 4.3 App-level vs seller-level quotas (ek saath)

- **Per account-application pair (seller-level):** Zyadatar operations ki limit isi scope par hai — ek seller + ek app ka pair.
- **Per application (app-level):** Listings Items dedicated page par saaf dikhta hai — delete/get/put/search ke liye 100 req/app/sec, patch ke liye 500 req/app/sec. Relationship-update attributes ke liye 100 req/app/sec, product-data attributes ke liye 100 req/app/sec, validation previews ke liye 20 req/app/sec.
- **Dono me jo pehle pahunche, wahi lagega.** Ek app ke saare sellers ki calls mil kar app-level limit ko chhoo sakti hain, isliye sirf apne seller ki rate dekhna kaafi nahi hai.
- **Grantless operations** (jaise Notifications ke kuch operations, Application Management ka rotateApplicationClientSecret) pair wale niyam ke exception hain — unki planning alag criteria par hoti hai.

### 4.4 Data Kiosk ki khaas limits

Data Kiosk guide ke mutabiq:

- Query scheduling nahi hai, backlogging nahi hai.
- **Concurrent non-terminal queries** per selling partner aur per GraphQL query ke hisaab se limited hain.
- Ek query + seller + app combination par ek hi pending request ho sakti hai — agar us combo ke liye pehle se pending request hai, to createQuery fail ho jayega.
- Results JSONL format me milte hain.

Data Kiosk ke operations ki numeric rates is pass me verify nahi ho payi hain — Section 3 dekho.

---

## 5. Still unverified — poori list (reason ke saath)

Ye wo operations/APIs hain jinki koi verified limit is file me nahi hai. Koi bhi number guess karke nahi likha gaya hai.

| Operation / API | Reason |
|---|---|
| Reports: createReport | Official page par sirf schema dikha, Usage Plan table nahi; aam taur par bataya jane wala 0.0167/15 official se verify nahi hua |
| Reports: createReportSchedule | Official page par sirf schema dikha; mirror hint 0.0222/10 official se verify nahi hua |
| Listings Items: patchListingsItem (per-operation page se) | Page par sirf schema dikha; dedicated page wali values Section 2 me hain |
| Product Pricing: getListingOffersBatch | Page par sirf schema dikha; non-official hint 0.5/1 verify nahi hua |
| Product Pricing: getItemOffersBatch | Page par sirf schema dikha |
| Product Fees: getMyFeesEstimate (singular, alag operation ke taur par) | Aisa operation official pages par nahi mila |
| Messaging: sendInvoice | Page par Usage Plan table nahi dikhi |
| Messaging: CreateAmazonMotors | Page kholne par Messaging index page khula, operation page nahi |
| Messaging: createConfirmCustomDetails (is naam se) | Slug 404; asli operation confirmCustomizationDetails Section 2 me hai |
| Messaging: createNegativeFeedbackRemoval | Slug 404, guide ki operation list me nahi — ye operation Messaging v1 me maujood nahi lagta |
| Replenishment: getSellingPartnerMetrics | Page par Usage Plan table nahi dikhi |
| A+ Content: suspendContentDocument | Slug 404; suspension postContentDocumentAsinRelations ka side effect hai |
| AWD: createInboundShipment (alag naam se) | Aisa alag operation nahi mila; asli operation createInbound hai |
| Fulfillment Outbound v2026: createOrder | Page par Usage Plan table nahi dikhi (do baar khola); sibling ops ke 2/30 ko is par guess karke nahi lagaya gaya |
| Fulfillment Outbound v2026: getOrder | Slug collision — slug seller Orders v0 ke getOrder par khulta hai |
| Fulfillment Outbound v2026: updateOrderStatus, updatePackage | Sirf sandbox guide me dikhe; koi production Usage Plan nahi mila |
| Fulfillment Outbound v2020: submitFulfillmentOrderStatusUpdate | Sandbox-only operation; koi production rate publish nahi hui |
| Merchant Fulfillment: getShipment | Slug collision — slug FBA Inbound v2024-03-20 ke getShipment par khulta hai; mirror hint 1/1 verify nahi hua |
| Notifications: createSubscription | Page par sirf schema ka tukda dikha (do baar khola), Usage Plan nahi |
| Notifications: deleteSubscription, createSubscriptionById | Current v1 guide ki operation list me nahi hain; slugs Page Not Found dete hain |
| Sellers: getMarketplaceParticipation (singular) | Sellers v1 ka operation nahi hai; slugs Page Not Found dete hain |
| Application Management: getApplications | Current guide me nahi hai (sirf rotateApplicationClientSecret hai) |
| Application Management: rotateClientSecret (is naam se) | Aisa naam nahi hai; asli operation rotateApplicationClientSecret hai |
| App Integrations: createAppIntegrationsNotifications, deleteAppIntegrationsNotifications, recordAppIntegrationsFeedback (in naamon se) | Current v2024-04-01 guide me nahi hain; asli operations Section 2 me hain |
| Shipping v2: burst (saare operations) | Official v2 table me burst column hi nahi hai — koi burst figure guess nahi ki gayi |
| Shipping v2: getShipment, getAccount | v2 operation list me nahi hain |
| Shipping v1: saare operations | Is pass me v2 par focus tha; v1 rates alag se verify nahi hue — audit file dekho |
| Seller Wallet v2024-03-01: saare operations | Kisi bhi source me usage-plan values nahi mili |
| Finance Remittance v2026-03-17: getRemittance, getRemittanceHeaders | Rate dono pass me nahi mila |
| Uploads v2020-11-01: createUploadDestinationForResource | Official reference page par HTTP 403 mila |
| Support API v2025-02-01: getCase, listCases, listContacts | Audit me docs 429; is pass me koi reference page nahi mila |
| Promotions API 2025-12-01: searchPromotions, getPromotion, getSelection | Koi official rate page nahi mila |
| FBA Inbound v2024-03-20: getShipment ke alawa saare operations | Official page sirf summary dikhi; mirror usage-plan tables nahi mili |
| FBA Inbound v0: listInboundShipments (is naam se) | v0 me aisa operation nahi hai; v0 ki list operation getShipments hai |
| FBA Inventory: getInventorySummariesBatch | v1 reference me aisa operation nahi hai |
| Finances v0: listFinancialEventGroupsByGroupId (is naam se) | Aisa naam nahi hai; asli operation listFinancialEventsByGroupId hai |
| Vendor DF Inventory: getInventory | v1 me aisa operation nahi hai (sirf submitInventoryUpdate) |
| Vendor DF Orders v1 / 2021-12-28: getOrders, getOrder | Slugs seller Orders v0 par khulte hain; DF path wali values alag nahi ho payi |
| Vendor DF Shipping 2021-12-28: getShipmentDetails, submitShipmentConfirmations, submitShipmentStatusUpdates, getPackingSlip, getShippingLabel | 2021-12-28 variants alag se isolate nahi ho paye |
| Vendor DF Transactions 2021-12-28: getTransactionStatus | Slug sirf v1 par khulta hai |
| Vendor Retail Procurement: Orders/Shipments/Invoices/Transactions variants | Slugs seller Orders, FBA Inbound ya v1 Vendor pages par khulte hain; Retail Procurement label wali alag values isolate nahi ho payi |
| Vehicles: getVehicles ke alawa koi operation | Dedicated table par sirf getVehicles hai |
| Authorization API: getAuthorizationCode | **Ye operation remove ho chuka hai** — Section 6, point 1 dekho; iski koi current limit nahi hai |
| Catalog v0, Listings Items 2020-09-01 (alag version), Orders v2026-01-01 ke searchOrders ke alawa operations | Section 3 dekho |

**Docs-site rendering ki seema (poori file par lagu):** Kuch official reference pages text fetch me sirf summary dikhate hain (Usage Plan table render nahi hoti), aur kuch pages par docs-site 429/403 aata hai. Isliye "unverified" ka matlab ye nahi hai ki limit maujood nahi hai — matlab ye hai ki is pass me official page se confirm nahi ho paya. Live browser se official pages khol kar inme se zyadatar verify ho sakte hain.

**Slug collision ki chetavni:** Naye docs site par ek `/sp-api/reference/<operation>` slug sirf ek API/version par khulta hai. Shared naam (getOrders, getOrder, submitInvoice, getShipmentDetails, getShipments, getShipment, getAccount) wale operations ki rates ko doosri API par copy karna galat hoga — hamesha khule page par SP-API path check karo ki wo wahi API/version hai ya nahi. Is file me isi wajah se vendor section ka bada hissa unverified chhoda gaya hai, guess karke bhara nahi gaya hai.

---

## 6. Audit file se discrepancies (SP_API_ENDPOINT_AUDIT.md ke muqable)

1. **getAuthorizationCode — audit entry outdated hai.** Audit me iski rate 1/5 ke saath current operation jaisa darj hai, lekin official Deprecations Schedule ke mutabiq Authorization v1 **20 September 2023 ko deprecated aur 27 March 2024 ko REMOVE** ho chuka hai. Is limit ko current mat maano; ye sirf itihasik value hai.
2. **deliveryOffers — official docs ke andar hi contradiction.** Audit me iski koi rate nahi thi. Is pass me dedicated Fulfillment Outbound rate-limits page kehta hai 10/30, jabki operation ka apna reference page kehta hai 5/30. Dono official hain — hardcode karne se pehle live header se confirm karo.
3. **getEligibleShipmentServices — mirror galat hai, official page sahi hai.** Audit me iski rate nahi thi. Official page kehta hai 6/12, jabki mirror/SDK pages par purana 5/10 faila hua hai.
4. **getOrderItems — audit sahi hai, mirror galat hai.** Audit ka 0.5/30 official page se match karta hai; kuch mirrors ka burst 20 galat hai.
5. **getPricing — audit sahi hai, mirror galat hai.** Audit ka 0.5/1 official page se match karta hai; mirror ka 10/20 galat hai.
6. **getMyFeesEstimateForASIN — audit sahi hai, mirror galat hai.** Audit ka 1/2 official page se match karta hai; mirror ka 10/20 galat hai.
7. **Listings Items 2021 — "sab 5/10" wali dhaarna galat hai.** Official per-operation pages par get/put 5/10 hai, lekin delete/search 5/5 hai. Dedicated page par burst 5 ya 10 hai (do tables, labels nahi dikhe) — teen sources me burst ko lekar farq hai, isliye header ko final maano.
8. **Catalog 2022-04-01 — reference page sahi hai.** Official reference pages par searchCatalogItems aur getCatalogItem dono 2/2 hain. Audit me ek consolidated page ke 5/5 ka note tha — wo reference page se match nahi karta, 2/2 ko maano.
9. **cancelReport — audit sahi hai, purana mirror galat hai.** Audit ka 0.0222/10 official page se match karta hai; purane mirror ka 0.0022/10 galat hai.
10. **getVehicles — audit ka gap ab bhara gaya.** Audit me iski rate unverified thi (reference page par Usage Plan nahi dikhi thi). Is pass me dedicated Vehicles rate-limits page se **20/5** verify hua — rate burst se zyada hai, jaisa chhapa hai.
11. **Customer Feedback operations — audit ka gap ab bhara gaya.** Audit me inki rates unverified thi; is pass me dedicated table se saare operations **1/10** verify hue.
12. **getMarketplaceParticipations — audit ka gap ab bhara gaya.** Audit me iski rate unverified thi; is pass me **0.016/15** verify hua.
13. **createNegativeFeedbackRemoval — audit ka dispute sahi tha.** Audit me ye operation dispute flag ke saath darj tha (sirf rate-limits table me dikha tha, guide ki list me nahi). Is pass me bhi confirm hua ki ye Messaging v1 me maujood nahi hai (slug 404, guide list me nahi).
14. **Finance Remittance — dono pass me rate unverified, lekin ek farq hai.** Audit me is API ke paths/roles/regions mile the, rate unverified thi. Is pass me leaf ko ye API docs searches me hi nahi mili (results Transfers API ki taraf gaye). Rate ab bhi unverified hai; API ka existence audit ke bharose hi hai.
15. **Data Kiosk getQueries/cancelQuery — audit ke andar hi conflicting notes, aur wajah shayad sibling mix-up hai.** Audit ke notes kehte hain: reference page par 0.0222/10 dikha, jabki "rate-limit guide ke snippet" me getQueries ke liye 0.0167/15 aur cancelQuery ke liye 2/15 dikha tha. Dhyaan do: wo "guide snippet" wale numbers bilkul sibling operations ke audit values hain (createQuery 0.0167/15, getQuery 2/15). Isliye wo comparison shayad sibling mix-up hai, do alag sources se mili ek hi operation ki values nahi. Is pass me Data Kiosk ke guide/overview pages par Usage Plan tables hi nahi mili, isliye 0.0222/10 ko dobara confirm nahi kiya ja saka — ye audit-value hi rakha gaya hai (Section 3), verified nahi.
16. **Support API — dono pass me unverified (consistent).** Audit me v2025-02-01 ke getCase, listCases, listContacts docs 429s ki wajah se unverified the; is pass me bhi koi reference page nahi mila.
17. **Vendor DF / Retail Procurement 2021-12-28 variants — dono pass me unverified (consistent).** Audit me bhi ye variants alag se verify nahi hue the; is pass me bhi slug collisions ki wajah se alag nahi ho paye. Sirf v1 path-verified values Section 2 me hain.
18. **Reports schedule operations — audit ka gap zyadatar bhara gaya.** Audit me 4 schedule operations docs 429s ki wajah se count nahi hue the. Is pass me getReportSchedule, getReportSchedules aur cancelReportSchedule **0.0222/10** verify ho gaye; sirf createReportSchedule ab bhi unverified hai.
19. **FBA Inbound v2024-03-20 — sirf ek operation verify hua.** Audit me is version ki rates nahi thi. Is pass me sirf getShipment **2/6** path-verified mila; baaki sab operations unverified hain.
20. **Seller Wallet — dono pass me unverified (consistent).** Audit me usage plan nahi dikha tha aur rate-limits page moved/not-found tha; is pass me bhi kisi source me usage-plan values nahi mili.
21. **Shipment Invoicing Brazil (submitInvoice, getShipmentDetails) — dono pass me unverified (consistent).** Dono pass me slugs Vendor DF operations par khul gaye; Brazil path wali values alag nahi ho payi.
22. **Vendor DF Orders getOrders/getOrder — dono pass me unverified (consistent).** Dono pass me slugs seller Orders v0 par khul gaye.
23. **getInventorySummaries — audit sahi hai, mirror ka burst galat hai.** Audit ka 2/2 is pass me official page se dobara confirm hua; kuch blogs ka burst 10 galat hai.
24. **FBA Inbound v0 createInboundShipment — audit ka pattern sahi lagta hai.** Audit ka 2/30 v0 ke uniform pattern se match karta hai; ek blog ka 2/10 is pattern se match nahi karta. Lekin official page se is pass me re-confirm nahi hua, isliye ye Section 3 me hi rakha gaya hai, verified me nahi.

**Audit se match hone wali mukhya values (ek line me):** getOrders v0, searchOrders, getListingsItem, putListingsItem, searchListingsItems, getListingsRestrictions, Product Type Definitions ke dono operations, getPricing, getCompetitivePricing, getListingOffers, getItemOffers, createFeed, cancelFeed, getFeeds, getFeedDocument, cancelReport, getReportDocument, getOrderItems, getServiceJobs, getServiceJobByServiceJobId, getSupplySources, submitInvoice (DF v1), submitInvoices, getTransactionStatus, getInventorySummaries — ye sab audit me darj values official pages se match karti hain (ya, jahan is pass me re-confirm nahi ho paya, mirror hints se match karti hain — wo Section 3 me hain).

---

## Sources (official docs hi)

- Usage Plans and Rate Limits in the SP-API — https://developer-docs.amazon.com/sp-api/docs/usage-plans-and-rate-limits-in-the-sp-api
- Strategies to Optimize Rate Limits for Your Application Workloads — https://developer-docs.amazon.com/sp-api/docs/strategies-to-optimize-rate-limits-for-your-application-workloads
- Listings Items API Rate Limits — https://developer-docs.amazon.com/sp-api/docs/listings-items-api-rate-limits
- Fulfillment Outbound API Rate Limits — https://developer-docs.amazon.com/sp-api/docs/fulfillment-outbound-api-rate-limits
- Customer Feedback API Rate Limits — https://developer-docs.amazon.com/sp-api/docs/customer-feedback-api-rate-limits
- Supply Sources API Rate Limits — https://developer-docs.amazon.com/sp-api/docs/supply-sources-api-rate-limits
- Vehicles API Rate Limits — https://developer-docs.amazon.com/sp-api/docs/vehicles-api-rate-limits
- SP-API Sandbox — https://developer-docs.amazon.com/sp-api/docs/sp-api-sandbox
- Tokens API guide — https://developer-docs.amazon.com/sp-api/docs/tokens-api
- Feeds API v2020-09-04 Use Case Guide — https://developer-docs.amazon.com/sp-api/docs/feeds-api-v2020-09-04-use-case-guide
- Data Kiosk API guide — https://developer-docs.amazon.com/sp-api/docs/data-kiosk-api
- Har operation ka apna reference page — https://developer-docs.amazon.com/sp-api/reference/&lt;operation&gt; (Usage Plan table se)
- Shipping API v2 reference — https://developer-docs.amazon.com/amazon-shipping/docs/shipping-api-v2-reference

**Note:** Is file me koi bhi number mirror, SDK ya blog se verified keh kar nahi likha gaya hai. Jahan mirror se hint mili thi, use ya to Section 3 me audit-value ke saath rakha gaya hai, ya Section 5/6 me saaf likha gaya hai ki wo verify nahi hui hai.
