# Amazon SP-API — Endpoint Audit (Study Notes)

Ye notes Amazon ke official Selling Partner API (SP-API) docs (https://developer-docs.amazon.com/sp-api) se banaye gaye hain, Roman Hinglish me — taaki har endpoint ko ek-ek karke samajh sako: ye kya karta hai, kaise kaam karta hai, aur seller isko kis kaam me layega. Official English operation naam, HTTP method aur path bilkul exact rakhe gaye hain.

- **Total sections (API groups): 13**
- **Total endpoints audited: 329**
- **Source:** Official SP-API docs hi source of truth hai. Jahan docs ke text fetch me koi detail nahi mili, wahan entry me "docs me detail nahi mila — unverified" likha hai — koi endpoint, parameter ya limit invent nahi kiya gaya hai.
- **Note:** Har section ki detail wali file `sections/` folder me bhi maujood hai; ye consolidated file un sabka ek jagah joda hua version hai.

## Index — Section-wise endpoint count

| Section file | APIs covered | Endpoints |
|---|---|---|
| [01-orders.md](sections/01-orders.md) | Orders API | 12 |
| [02-listings.md](sections/02-listings.md) | Listings Items API, Listings Restrictions API, Product Type Definitions API | 11 |
| [03-catalog-pricing-fees.md](sections/03-catalog-pricing-fees.md) | Catalog Items API, Product Pricing API, Product Fees API | 15 |
| [04-feeds-reports-uploads.md](sections/04-feeds-reports-uploads.md) | Feeds API, Reports API, Uploads API | 12 |
| [05-finances.md](sections/05-finances.md) | Finances API, Finance Remittance API, Seller Wallet API, Sales API | 22 |
| [06-fba.md](sections/06-fba.md) | FBA Inventory API, FBA Inbound API, FBA Inbound Eligibility API, FBA Small and Light API | 69 |
| [07-fulfillment-shipping.md](sections/07-fulfillment-shipping.md) | Fulfillment Outbound API, Merchant Fulfillment API, Easy Ship API, Shipping API, Delivery by Amazon API, Tracking API | 43 |
| [08-platform.md](sections/08-platform.md) | Notifications API, Tokens API, Sellers API, Application Management API, Support API | 15 |
| [09-buyer-comms.md](sections/09-buyer-comms.md) | Messaging API, Solicitations API, Customer Feedback API, Services API, Promotions API, Shipment Invoicing API | 45 |
| [10-data-ops.md](sections/10-data-ops.md) | Amazon Warehousing and Distribution API, Replenishment API, Supply Sources API, Data Kiosk API, Invoices API, A+ Content API, Vehicles API | 42 |
| [11-vendor.md](sections/11-vendor.md) | Vendor Direct Fulfillment (Transaction Status, Inventory, Orders, Shipping, Payments), Vendor Retail Procurement (Invoices, Orders, Shipments, Transaction Status) | 39 |
| [12-app-integrations.md](sections/12-app-integrations.md) | App Integrations API | 3 |
| [13-authorization.md](sections/13-authorization.md) | Authorization API | 1 |
| **Total** | | **329** |

## Section-wise short summary

- **01 Orders (12):** Order data padhna + shipment confirm karna. v0 (9 ops) deprecated hai, naya version v2026-01-01 hai (searchOrders, getOrder). 3 v0 reference pages 429 ki wajah se unverified rahe.
- **02 Listings (11):** Listing banane/update/delete/search karna, listing restrictions check karna, aur product type definitions dekhna. v2020 legacy writes ke kuch details unverified hain.
- **03 Catalog + Pricing + Fees (15):** Amazon catalog search karna, apne aur competitor ke prices dekhna, aur ASIN/SKU par fees estimate nikalna. Catalog v0 count nahi hua (reference fetch timeout); kuch batch paths/rates unverified hain.
- **04 Feeds + Reports + Uploads (12):** Bulk data upload (Feeds) aur bulk data download (Reports) ka async flow — create → status poll → download. Reports ke 4 schedule operations 429 ki wajah se count nahi hue.
- **05 Finances (22):** Paisa ka hisaab — financial events, settlements, wallet, transfers, sales metrics. Wallet/Remittance ke rate limits unverified hain; kuch response schemas Loading par atke.
- **06 FBA (69):** Sabse bada section — FBA inbound ka poora workflow (plan → packing → placement → transport → delivery window) v2024-03-20 me. v0 aur Small and Light ke details published API model se liye gaye hain (unke reference pages Page Not Found de rahe the) — isliye wo model-sourced hain, docs-page-verified nahi.
- **07 Fulfillment + Shipping (43):** FBA outbound orders, merchant-fulfilled shipments, Easy Ship, Amazon Shipping v2. Shipping v1 aur Delivery by Amazon ka koi verifiable operation list nahi mila — invent nahi kiya gaya.
- **08 Platform (15):** Notifications (webhook subscriptions), Tokens (restricted data token), Sellers, Application Management, Support cases. Kuch reference pages 429 ki wajah se methods/paths unverified hain.
- **09 Buyer comms (45):** Buyer ko message bhejna, review request (Solicitations), feedback, Services bookings, Promotions, Brazil shipment invoicing. 1 Messaging operation dispute flag ke saath count hua hai (sirf rate-limits table me milta hai, guide list me nahi).
- **10 Data ops (42):** AWD warehousing, replenishment metrics, supply sources, Data Kiosk queries, tax invoices, A+ Content, Vehicles. Roles/regions zyadatar unverified hain (reference pages ne wo table render nahi kiya).
- **11 Vendor (39):** Vendor ke liye Direct Fulfillment aur Retail Procurement — purchase orders, shipments, invoices, payments, inventory. DF Transaction Status ka 2021-12-28 version path-verify nahi ho paya, isliye alag se count nahi hua.
- **12 App Integrations (3):** Seller Central me seller ko app notifications bhejna, hatana, aur un par feedback record karna. Sab official docs se verify hua hai.
- **13 Authorization (1):** Sirf MWS-migration ke liye getAuthorizationCode. Method/path official grantless table se hai; params/rate model snippet se hain (dedicated reference page fetch nahi ho paya).

## Completeness sweep

Ek alag sweep ne check kiya ki koi SP-API section chhoot to nahi gaya — uski report `sections/00-index-gaps.md` me hai. Us sweep se Authorization API gap ke roop me mila tha, jo ab section 13 me cover kar diya gaya hai. Brand Analytics, Subscriptions, Returns, Capacity, Account Health jaise naam alag API nahi hain (wo Reports ke report types ya doosre APIs ka hissa hain) — isliye wo alag section ke roop me count nahi hue.

## Detail — Har endpoint, ek-ek karke

Neeche har section file ka poora content joda gaya hai, isi order me.

---

---

# Orders API — SP-API Endpoint Audit

Endpoints audited: 12

- getOrders (v0)
- getOrder (v0)
- getOrderAddress (v0)
- getOrderBuyerInfo (v0)
- getOrderItems (v0)
- getOrderItemsBuyerInfo (v0)
- getOrderRegulatedInfo (v0)
- updateShipmentStatus (v0)
- updateVerificationStatus (v0)
- confirmShipment (reference page par v0 path dikha)
- searchOrders (v2026-01-01)
- getOrder (v2026-01-01)

Source of truth: official Amazon SP-API docs, https://developer-docs.amazon.com/sp-api — guide page https://developer-docs.amazon.com/sp-api/docs/orders-api aur reference pages https://developer-docs.amazon.com/sp-api/reference/<operation-slug>. Guide page ke mutabiq: Orders API v0 deprecated hai, current version v2026-01-01 hai, availability Sellers only hai, sandbox Static hai, regions NA, EU, FE hain. Guide me ye bhi likha hai ki 2 saal se zyada purane orders API response me nahi dikhte (JP pre-orders is rule se bahar hain, wo hamesha dikhte hain).

Note on paths: Official docs ke text fetch me path ke beech ka `{orderId}` placeholder render nahi hua — fetch me double slash dikha (jaise `/orders/v0/orders//orderItems/buyerInfo`). Neeche paths me `{orderId}` usi jagah likha gaya hai jahan docs me order identifier parameter documented hai (3-7-7 format). Agar exact rendering chahiye to live docs page par dobara check karna.

Har operation ke liye guide ka rule: "Required roles (need at least one)" — matlab list me se kam se kam ek role hona chahiye. Auth token / RDT jaise details guide ya reference text fetch me nahi mile — un fields par "docs me detail nahi mila — unverified" likha gaya hai.

---

### getOrders (v0)
- Method + path: `GET /orders/v0/orders`
- Kya karta hai: Specified time period me create ya update hue orders return karta hai; filters se list ko narrow kiya ja sakta hai.
- Kaise kaam karta hai: Required parameters — `CreatedAfter` ya `LastUpdatedAfter` me se ek dena zaroori hai, dono khaali nahi ho sakte; `CreatedAfter` set ho to `LastUpdatedAfter` / `LastUpdatedBefore` set nahi kar sakte, aur ulta bhi. Key query fields — `MarketplaceIds` (required, list), `CreatedBefore`, `LastUpdatedBefore` (optional, date kam se kam current time se 2 minute pehle aur start date ke barabar ya baad me honi chahiye), `OrderStatuses` (PendingAvailability, Pending, Unshipped, PartiallyShipped, Shipped, InvoiceUnconfirmed, Canceled, Unfulfillable), `FulfillmentChannels` (AFN, MFN), `PaymentMethod` (COD, CVS, Other), `BuyerEmail`, `SellerOrderId` (is ke saath FulfillmentChannels, OrderStatuses, PaymentMethod, LastUpdatedAfter, LastUpdatedBefore, BuyerEmail nahi de sakte), `MaxResultsPerPage` (1–100, default 100), `EasyShipShipmentStatus`, `ElectronicInvoiceStatus`, `AmazonOrderIds`, `NextToken`, earliest/latest delivery date filters. Roles (guide, kam se kam ek): Amazon Fulfillment, Buyer Communication, Buyer Solicitation, Direct to Consumer Shipping (Restricted), Finance and Accounting, Inventory and Order Tracking, Pricing, Product Listing, Professional Services (Restricted), Selling Partner Insights, Tax Invoicing (Restricted), Tax Remittance (Restricted). Regions: NA, EU, FE. Response shape: docs me detail nahi mila — unverified (example text fetch me load nahi hua); description ke mutabiq pagination `NextToken` se hoti hai — agar `NextToken` present hai to wo hi use hota hai, baaki criteria nahi. Rate limit: 0.0167 requests/second, burst 20.
- Seller-ops use case: Order sync ke liye naye ya update hue orders ki list nikaalna.

### getOrder (v0)
- Method + path: `GET /orders/v0/orders/{orderId}`
- Kya karta hai: Jo order specify kiya gaya hai, wo ek order return karta hai.
- Kaise kaam karta hai: Required parameter — `orderId`, Amazon-defined order identifier, 3-7-7 format. Roles (guide, kam se kam ek): Amazon Fulfillment, Buyer Communication, Buyer Solicitation, Direct to Consumer Shipping (Restricted), Finance and Accounting, Inventory and Order Tracking, Pricing, Product Listing, Professional Services (Restricted), Selling Partner Insights, Tax Invoicing (Restricted), Tax Remittance (Restricted). Regions: NA, EU, FE. Response shape: docs me detail nahi mila — unverified. Pagination: single order hai, isliye pagination applicable nahi. Rate limit: 0.5 requests/second, burst 30. Reference page par ye operation "deprecated" mark hai (v0).
- Seller-ops use case: Kisi ek order ki poori detail dekhna.

### getOrderAddress (v0)
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: docs me detail nahi mila — unverified
- Kaise kaam karta hai: Guide me operation ka naam, regions NA, EU, FE, aur roles mile hain — roles (kam se kam ek): Amazon Fulfillment, Buyer Communication, Buyer Solicitation, Finance and Accounting, Inventory and Order Tracking, Pricing, Product Listing, Professional Services (Restricted), Selling Partner Insights, Direct to Consumer Shipping (Restricted), Tax Invoicing (Restricted), Tax Remittance (Restricted). Method, path, required parameters, response shape, pagination, rate limit: docs me detail nahi mila — unverified (is operation ka official reference page text fetch rate-limit 429 par fail hua; dobara fetch nahi kiya gaya).
- Seller-ops use case: docs me detail nahi mila — unverified (naam se address se related lagta hai, par ye guess hoga isliye verified use case nahi likha gaya).

### getOrderBuyerInfo (v0)
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: docs me detail nahi mila — unverified
- Kaise kaam karta hai: Guide me operation ka naam, regions NA, EU, FE, aur roles mile hain — roles (kam se kam ek): Amazon Fulfillment, Buyer Communication, Buyer Solicitation, Finance and Accounting, Inventory and Order Tracking, Pricing, Product Listing, Professional Services (Restricted), Selling Partner Insights, Direct to Consumer Shipping (Restricted), Tax Invoicing (Restricted), Tax Remittance (Restricted). Method, path, required parameters, response shape, pagination, rate limit: docs me detail nahi mila — unverified (is operation ka official reference page text fetch rate-limit 429 par fail hua; dobara fetch nahi kiya gaya).
- Seller-ops use case: docs me detail nahi mila — unverified.

### getOrderItems (v0)
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: docs me detail nahi mila — unverified
- Kaise kaam karta hai: Guide me operation ka naam, regions NA, EU, FE, aur roles mile hain — roles (kam se kam ek): Amazon Fulfillment, Buyer Communication, Buyer Solicitation, Finance and Accounting, Inventory and Order Tracking, Pricing, Product Listing, Professional Services (Restricted), Selling Partner Insights, Direct to Consumer Shipping (Restricted), Tax Invoicing (Restricted), Tax Remittance (Restricted). Method, path, required parameters, response shape, pagination, rate limit: docs me detail nahi mila — unverified (is operation ka official reference page text fetch rate-limit 429 par fail hua; dobara fetch nahi kiya gaya).
- Seller-ops use case: docs me detail nahi mila — unverified.

### getOrderItemsBuyerInfo (v0)
- Method + path: `GET /orders/v0/orders/{orderId}/orderItems/buyerInfo`
- Kya karta hai: Specified order ke order items ki buyer information return karta hai.
- Kaise kaam karta hai: Required parameter — order identifier (jo order specify kiya gaya hai); text fetch me parameter ka naam render nahi hua, isliye parameter naam ke liye docs me detail nahi mila — unverified. Roles (guide, kam se kam ek): Amazon Fulfillment, Buyer Communication, Buyer Solicitation, Finance and Accounting, Inventory and Order Tracking, Pricing, Product Listing, Professional Services (Restricted), Selling Partner Insights, Direct to Consumer Shipping (Restricted), Tax Invoicing (Restricted), Tax Remittance (Restricted). Regions: NA, EU, FE. Response shape: docs me detail nahi mila — unverified. Pagination: docs me detail nahi mila — unverified. Rate limit: 0.5 requests/second, burst 30. Reference page par ye operation "deprecated" mark hai (v0).
- Seller-ops use case: Ek order ke items ke buyer ki jaankari nikaalna.

### getOrderRegulatedInfo (v0)
- Method + path: `GET /orders/v0/orders/{orderId}/regulatedInfo`
- Kya karta hai: Specified order ki regulated information return karta hai.
- Kaise kaam karta hai: Required parameter — order identifier (jo order specify kiya gaya hai); text fetch me parameter ka naam render nahi hua, isliye parameter naam ke liye docs me detail nahi mila — unverified. Roles (guide, sirf ek): Direct to Consumer Shipping (Restricted). Regions: NA, EU, FE. Response shape: docs me detail nahi mila — unverified. Pagination: single order hai, isliye pagination applicable nahi. Rate limit: 0.5 requests/second, burst 30. Reference page par ye operation "deprecated" mark hai (v0).
- Seller-ops use case: Regulated product wale order ki regulated jaankari check karna.

### updateShipmentStatus (v0)
- Method + path: `POST /orders/v0/orders/{orderId}/shipment`
- Kya karta hai: Specified order ka shipment status update karta hai.
- Kaise kaam karta hai: Path parameter — Amazon-defined order identifier, 3-7-7 format. Request body (required fields): `marketplaceId` (unobfuscated marketplace identifier, required), `shipmentStatus` (required, enum: ReadyForPickup, PickedUp, RefusedPickup), aur partial update ke liye `orderItems` array (order items aur quantities ki list). Roles (guide, sirf ek): Inventory and Order Tracking. Regions: NA, EU, FE. Response shape: docs me detail nahi mila — unverified. Pagination: applicable nahi (write operation). Rate limit: 5 requests/second, burst 15.
- Seller-ops use case: Order ka shipment status update karna (jaise pickup ready / picked up).

### updateVerificationStatus (v0)
- Method + path: `PATCH /orders/v0/orders/{orderId}/regulatedInfo`
- Kya karta hai: Regulated products wale order ka verification status update karta hai (approve ya reject).
- Kaise kaam karta hai: Path parameter — Amazon order identifier, 3-7-7 format. Request body (required): `regulatedOrderVerificationStatus` object — `VerificationStatus` field ke updated values. Roles (guide, sirf ek): Direct to Consumer Shipping (Restricted). Regions: NA, EU, FE. Response shape: docs me detail nahi mila — unverified. Pagination: applicable nahi (write operation). Rate limit: 0.5 requests/second, burst 30.
- Seller-ops use case: Regulated order ko approve ya reject karna.

### confirmShipment
- Method + path: `POST /orders/v0/orders/{orderId}/shipmentConfirmation`
- Kya karta hai: Specified order ka shipment confirmation status update karta hai.
- Kaise kaam karta hai: Path parameter — Amazon-defined order identifier, 3-7-7 format. Request body: shipment confirmation ka request schema; text fetch me mile fields — `packageDetail` (object, required, packages ki properties), `codCollectionMethod` (string, enum, sirf JP marketplace me supported), `marketplaceId` (string, required, unobfuscated marketplace identifier). Poora body schema: docs me detail nahi mila — unverified. Roles (guide, kam se kam ek): Inventory and Order Tracking, Direct to Consumer Shipping (Restricted). Regions: NA, EU, FE. Response shape: docs me detail nahi mila — unverified. Pagination: applicable nahi (write operation). Rate limit: 2 requests/second, burst 10. Note: Guide me ye operation current operations ki list me hai, par iska reference page jo text fetch me mila us par v0 path dikha — isliye iska v2026-01-01 path (agar alag hai to) docs me detail nahi mila — unverified.
- Seller-ops use case: Shipped order ki shipment confirmation dena / shipment details confirm karna.

### searchOrders (v2026-01-01)
- Method + path: `GET /orders/2026-01-01/orders`
- Kya karta hai: Specified time period me create ya update hue orders return karta hai; response ko specific types ke orders ke liye filter kiya ja sakta hai. Guide ke mutabiq ye v0 ke `getOrders` ka naya version jaisa operation hai.
- Kaise kaam karta hai: Required rule — `createdAfter` aur `lastUpdatedAfter` me se exactly ek dena zaroori hai. `createdAfter` diya ho to `lastUpdatedAfter` / `lastUpdatedBefore` nahi de sakte; `lastUpdatedAfter` diya ho to `createdAfter` / `createdBefore` nahi de sakte. Key query fields — `createdBefore` (optional jab `createdAfter` ho; `createdAfter` ke barabar ya baad me, aur request time se kam se kam 2 minute pehle), `lastUpdatedBefore` (optional jab `lastUpdatedAfter` ho; same 2-minute rule), `fulfillmentStatuses` (PENDING_AVAILABILITY, PENDING, UNSHIPPED, PARTIALLY_SHIPPED, SHIPPED, CANCELLED, UNFULFILLABLE), `marketplaceIds` (list), `fulfilledBy` (MERCHANT, AMAZON), `maxResultsPerPage` (1–100, default 100), `datasets` (BUYER, RECIPIENT, PROCEEDS, EXPENSE, PROMOTION, CANCELLATION, FULFILLMENT, PACKAGES, TAX, PAYMENT, FULFILLMENT_ORDERS). Roles (guide, kam se kam ek): Amazon Fulfillment, Buyer Communication, Buyer Solicitation, Direct to Consumer Shipping (Restricted), Finance and Accounting, Inventory and Order Tracking, Pricing, Product Listing, Professional Services (Restricted), Selling Partner Insights, Tax Invoicing (Restricted), Tax Remittance (Restricted). Regions: NA, EU, FE. Response shape: docs me detail nahi mila — unverified (example load nahi hua); pagination — response me `nextToken` aata hai, agle page ke liye use `paginationToken` query parameter me bhejna hota hai; aakhri page par `nextToken` nahi milta. Rate limit: 0.0056 requests/second, burst 20.
- Seller-ops use case: Naye version me order sync / order research ke liye orders search karna, datasets chun kar sirf zaroori data lena.

### getOrder (v2026-01-01)
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: Guide ke use-case example ke mutabiq, specified order ki information return karta hai.
- Kaise kaam karta hai: Guide me ye operation do baar list hua hai (ek baar current list me, ek baar aakhir me dobara) — is se lagta hai ki v0 ke alawa ek v2026-01-01 version bhi hai, par uska alag path, parameters, aur rate limit text fetch me verify nahi hue. Reference page jo mila wo v0 deprecated version tha (`GET /orders/v0/orders/{orderId}`, 0.5/sec, burst 30) — wo v0 entry me upar darj hai, yahan dobara v2026 ke naam par nahi chipkaya gaya hai. Roles (guide, kam se kam ek): Amazon Fulfillment, Buyer Communication, Buyer Solicitation, Direct to Consumer Shipping (Restricted), Finance and Accounting, Inventory and Order Tracking, Pricing, Product Listing, Professional Services (Restricted), Selling Partner Insights, Tax Invoicing (Restricted), Tax Remittance (Restricted). Regions: NA, EU, FE. Response shape, pagination, rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Naye version me kisi ek order ki detail dekhna.

---

## Uncovered / unverified

- getOrderAddress (v0), getOrderBuyerInfo (v0), getOrderItems (v0): In teeno ka official reference page text fetch ek parallel batch me rate-limit 429 par fail hua; us failure ko dobara fetch karke bypass nahi kiya gaya. Isliye inka method, path, parameters, response shape, aur rate limit is audit me unverified hai. Guide se sirf naam, regions (NA, EU, FE), aur upar darj roles verified hain.
- Orders API Migration Guide: Is page ka text fetch timeout par fail hua; dobara fetch nahi kiya gaya. Isliye v0 se v2026-01-01 migration mapping (kaunsa v0 operation kis v2026 operation se replace hota hai, aur koi removal date) is audit me unverified hai. Guide page par sirf ye verified hai ki v0 deprecated hai aur v2026-01-01 current version hai.
- v2026-01-01 versions of getOrderAddress, getOrderBuyerInfo, getOrderItems, getOrderItemsBuyerInfo, getOrderRegulatedInfo, updateShipmentStatus, updateVerificationStatus, confirmShipment, getOrders: Guide ki list me ye naam aate hain, par reference pages ke text fetch me inke v2026-specific paths nahi mile (jo pages mile wo v0 deprecated version dikhate hain, sirf searchOrders ne v2026 path dikhaya). Isliye shared-naam operations ke liye v2026 path alag se verify nahi hua — inhe v2026 entry ke roop me alag se list nahi kiya gaya hai, sirf getOrder (v2026-01-01) ko guide me do baar aane ki wajah se alag entry di gayi hai, uske bhi path/rate unverified hain.
- Response schemas (payload fields) sabhi operations ke liye: Reference pages par example/schema section text fetch me "Loading…" par atka raha, isliye koi bhi full response shape verified nahi hai.
- Auth mechanism (access token, signing, RDT requirement): Guide ya reference text fetch me is audit ke liye kaafi detail nahi mili — isliye is file me auth ke baare me roles ke alawa kuch claim nahi kiya gaya hai.
- Path placeholder rendering: Upar note me bataya gaya hai — `{orderId}` wali paths me placeholder text fetch me double slash ke roop me dikha tha; parameter ki maujoodgi docs ke parameter description se verified hai, exact placeholder spelling live docs page par dobara check karne layak hai.


---

# SP-API Endpoint Audit — Section 02: Listings

Endpoints audited: 11

Full list of operation names covered (version-specific endpoints):
1. getListingsItem — Listings Items API v2021-08-01
2. putListingsItem — Listings Items API v2021-08-01
3. patchListingsItem — Listings Items API v2021-08-01
4. deleteListingsItem — Listings Items API v2021-08-01
5. searchListingsItems — Listings Items API v2021-08-01
6. putListingsItem — Listings Items API v2020-09-01 (legacy)
7. patchListingsItem — Listings Items API v2020-09-01 (legacy)
8. deleteListingsItem — Listings Items API v2020-09-01 (legacy)
9. getListingsRestrictions — Listings Restrictions API v2021-08-01
10. getDefinitionsProductType — Product Type Definitions API v2020-09-01
11. searchDefinitionsProductTypes — Product Type Definitions API v2020-09-01

Source: sirf official Amazon SP-API docs, https://developer-docs.amazon.com/sp-api — har API ki use-case guide page aur har operation ki reference page (`/sp-api/reference/<operation-slug>`) ka text fetch karke padha gaya hai. Notes 23 Oct 2026 ko banaye gaye; reference pages par "Updated: 2026-09-10" aur guide pages par "Updated: 2026-09-09 / 2026-09-29" likha tha. Jahan fetched text me detail poori nahi dikhi, wahan saaf likha hai "docs me detail nahi mila — unverified" — kuch invent nahi kiya gaya hai.

Common baatein (teeno APIs ke liye):
- Regions (guide tables ke mutabiq): NA, EU, FE — teeno APIs ke liye same.
- Required roles ka matlab guide tables me "need at least one" likha hai — matlab list me se kam se kam ek role chahiye.
- Rate limits token-bucket style me diye gaye hain: rate = requests per second, burst = ek saath bheje ja sakne wale requests. `x-amzn-RateLimit-Limit` response header se applied limit pata chalta hai, jab available ho.
- Token/auth mechanism ki detail in fetched guide/reference pages me poori nahi dikhi — docs me detail nahi mila — unverified.

---

## 1. Listings Items API

Guide ke mutabiq: current version v2021-08-01 hai, legacy version v2020-09-01 hai, availability "Sellers and Vendors" hai, sandbox "Static" hai. Ye API selling partner ki listings ko programmatic tarike se banane, padhne, update karne, dhoondhne aur delete karne ke liye hai. Product Type Definitions API ke saath use hoti hai — pehle wahan se product type ka schema/requirements lo, phir yahan listing bhejo.

Guide ki important baatein:
- Listings updates ek-ek karke (1x1) hoti hain. Bulk ke liye `JSON_LISTINGS_FEED` feed type use hoti hai (Feeds API), jo Listings Items API ka bulk equivalent hai.
- `putListingsItem` poori listing ko replace kar deta hai — jo attributes submission me nahi bheje, woh existing listing se drop ho sakte hain (jaise `LISTING_OFFER_ONLY` bhejne par bullet points hat sakte hain).
- `putListingsItem`, `patchListingsItem` aur `deleteListingsItem` ke responses batate hain ki submission accept hui ya nahi, aur kaunsi issues ne acceptance roka. Submission ke baad hone wali issues `getListingsItem` ke response me dikhti hain.
- Attributes section me seller ka last bheja hua data dikhta hai, jabki `fulfillmentAvailability` jaise sections me live data dikhta hai (jaise last bheji quantity 1 ho aur ek bik jaye to attributes me 1 aur fulfillmentAvailability me 0 dikhega).
- Sabhi 5 v2021-08-01 operations ke liye regions NA, EU, FE hain aur required roles (kam se kam ek): Inventory and Order Tracking, Product Listing.

### getListingsItem (v2021-08-01)
- Method + path: `GET /listings/2021-08-01/items/{sellerId}/{sku}`
- Kya karta hai: Ek selling partner ki ek listing item ka detail wapas karta hai.
- Kaise kaam karta hai: Path me `sellerId` (selling partner identifier, jaise merchant account ya vendor code) aur `sku` (seller ka diya hua listing identifier) lagta hai. Query me `marketplaceIds` required hai (comma-delimited list of Amazon store identifiers). `issueLocale` optional hai — issues ki localization ke liye, jaise `en_US`, `fr_CA`, `fr_FR`; na dene par pehle store ki default language use hoti hai, aur localization na mile to `en_US` default hai. `includedData` se tay hota hai response me kaunse datasets aayenge; default `summaries` hai. Values: `summaries` (listing item ka summary detail), `attributes` (attribute name se keyed JSON object), `issues` (listing se judi issues), `offers` (current offers), `fulfillmentAvailability` (fulfillment availability detail), `procurement` (vendor procurement detail), `relationships` (jaise variations), `productTypes` (listing se jude product types). Rate limit: 5 requests per second, burst 10. Auth/role: guide ke mutabiq regions NA, EU, FE; required roles (kam se kam ek): Inventory and Order Tracking, Product Listing. Response ka poora field-level schema fetched reference text me nahi dikha — docs me detail nahi mila — unverified. Pagination is operation par lagu nahi hoti (single item hai) — iske baare me alag se docs me detail nahi mila — unverified.
- Seller-ops use case: Ek SKU ki listing ki haalat check karna — summary, issues, offers aur fulfillment availability ek call me dekhna.

### putListingsItem (v2021-08-01)
- Method + path: `PUT /listings/2021-08-01/items/{sellerId}/{sku}`
- Kya karta hai: Ek selling partner ke liye nayi listings item banata hai ya existing item ko poori tarah update (replace) kar deta hai.
- Kaise kaam karta hai: Path me `sellerId` aur `sku` required hain. Query me `marketplaceIds` required hai aur iski length ≤ 1 hai — matlab ek call me sirf ek marketplace. `includedData` ka default `issues` hai; `identifiers` dataset sirf tab manga ja sakta hai jab `mode` `VALIDATION_PREVIEW` ho. `issueLocale` optional hai (upar wali definition jaisi). `mode` parameter hai jo operation ka mode batata hai — iske exact allowed values fetched reference text me poori tarah extract nahi hue — docs me detail nahi mila — unverified. Body me `productType` required hai (listing item ka Amazon product type), `attributes` required hai (attribute name se keyed JSON object), aur `requirements` optional enum hai: `LISTING` (product facts + sales terms dono), `LISTING_PRODUCT_ONLY` (sirf product facts), `LISTING_OFFER_ONLY` (sirf sales terms). Rate limit: 5 requests per second, burst 10. Response guide ke mutabiq batata hai ki submission accept hui ya nahi aur kaunsi issues ne acceptance roka; response ka poora field-level schema fetched text me nahi dikha — docs me detail nahi mila — unverified. Auth/role: regions NA, EU, FE; required roles (kam se kam ek): Inventory and Order Tracking, Product Listing. Dhyaan rakhne wali baat: PUT poora replace hai — jo attributes nahi bheje woh drop ho sakte hain, isliye preview (VALIDATION_PREVIEW) se pehle errors check karna guide me ek alag use case hai.
- Seller-ops use case: Nayi listing banana ya ek listing ko poori tarah dobara likhna (title, description, price, quantity sab ek saath).

### patchListingsItem (v2021-08-01)
- Method + path: `PATCH /listings/2021-08-01/items/{sellerId}/{sku}`
- Kya karta hai: Ek listings item ko partially update karta hai — poori listing dobara bheje bina sirf kuch fields badalta hai.
- Kaise kaam karta hai: Body me `productType` required hai (listing item ka Amazon product type) aur `patches` required hai — kam se kam 1 JSON Patch operation ki array. Patch ops: `add` (target property add ya replace karta hai), `replace` (target property add ya replace karta hai), `merge` (target property ko merge karta hai), `delete` (target property ko hata deta hai); har patch me ek JSON value hoti hai jo `add`, `replace`, `merge` ya `delete` ke liye use hoti hai. Guide ke mutabiq `merge` operation sirf `fulfillment_availability` ke andar `quantity` field aur B2B offers ke liye `purchasable_offer` ke andar `quantity_discount_plan` ki pehle set values delete karne ke liye supported hai — baaki attributes ke liye merge supported nahi hai. Path/query parameters aur rate limit fetched reference text me poori tarah extract nahi hue (page body se shuru hua tha) — docs me detail nahi mila — unverified. Response ka poora field-level schema bhi fetched text me nahi dikha — docs me detail nahi mila — unverified. Auth/role (guide table se): regions NA, EU, FE; required roles (kam se kam ek): Inventory and Order Tracking, Product Listing.
- Seller-ops use case: Sirf price, quantity ya title jaise ek-do fields jaldi badalna bina poori listing dobara submit kiye.

### deleteListingsItem (v2021-08-01)
- Method + path: `DELETE /listings/2021-08-01/items/{sellerId}/{sku}`
- Kya karta hai: Ek selling partner ki ek listings item ko delete karta hai.
- Kaise kaam karta hai: Path pattern `putListingsItem` / `getListingsItem` wali verified path jaisa hai; fetched reference text me path ke placeholders blank dikhe the, isliye path ko partially verified samjho. Rate limit (fetched reference page se): 5 requests per second, burst 5. Path/query parameters aur response ka poora detail fetched reference text me nahi dikha (sirf rate limit aur example placeholder dikha) — docs me detail nahi mila — unverified. Auth/role (guide table se): regions NA, EU, FE; required roles (kam se kam ek): Inventory and Order Tracking, Product Listing. Guide me iska use case "Delete a listing" ke naam se list hai.
- Seller-ops use case: Kisi SKU ki listing ko Amazon se hatana jab product band ho ya listing galat ban gayi ho.

### searchListingsItems (v2021-08-01)
- Method + path: `GET /listings/2021-08-01/items/{sellerId}`
- Kya karta hai: Ek selling partner ki listings items ko dhoondhkar unki list aur unka detail wapas karta hai.
- Kaise kaam karta hai: Path me `sellerId` required hai. Query me `marketplaceIds` required hai (comma-delimited list). `issueLocale` optional hai (upar wali definition jaisi). `includedData` ka default `summaries` hai; values wahi 8 hain jo `getListingsItem` me hain (summaries, attributes, issues, offers, fulfillmentAvailability, procurement, relationships, productTypes). Filter params: `identifiers` (≤ 20 ki comma-delimited list; `identifiersType` dene par required hai; `variationParentSku` ya `packageHierarchySku` ke saath use nahi ho sakta), `identifiersType` (identifier ka type; `identifiers` dene par required hai), `variationParentSku` (sirf us SKU ke variation children dikhata hai; `identifiers` ya `packageHierarchySku` ke saath nahi), `packageHierarchySku` (us SKU ko contain karne wali ya usme contain hone wali listings dikhata hai; baaki dono ke saath nahi), `createdAfter` / `createdBefore` (ISO 8601 date-time; us time par ya baad/pehle banayi listings), `lastUpdatedAfter` / `lastUpdatedBefore` (ISO 8601; us time par ya baad/pehle update hui listings), `withIssueSeverity` (sirf woh listings jinki issues ki severity match kare: `ERROR` — submission process nahi ho paya, jaise validation error; `WARNING` — review karne layak issue, par submission process ho gaya), `withStatus` (sirf woh listings jinki status match kare: `BUYABLE` — shoppers khareed sakte hain, vendor listings par lagu nahi; `DISCOVERABLE` — shoppers ko dikhayi deti hai), `withoutStatus` (in statuses wali listings ko chhodkar). Sorting: `sortBy` (default `lastUpdatedDate`), `sortOrder` (default `DESC`). Pagination: `pageSize` ≤ 20, default 10 (har page me kitne results); `pageToken` (multiple pages hone par specific page lane ke liye token). Rate limit: 5 requests per second, burst 5. Response me items ki list aur pagination token milta hai — poora field-level response schema fetched text me nahi dikha — docs me detail nahi mila — unverified. Auth/role: regions NA, EU, FE; required roles (kam se kam ek): Inventory and Order Tracking, Product Listing.
- Seller-ops use case: Apni listings ko bulk me dhoondhna aur filter karna — jaise sirf ERROR wali listings, ya kisi date ke baad bani/update hui listings, ya kisi parent SKU ke saare variation children.

### putListingsItem (v2020-09-01, legacy)
- Method + path: `PUT /listings/2020-09-01/items/{sellerId}/{sku}`
- Kya karta hai: v2021-08-01 wale `putListingsItem` jaisa hi — nayi listings item banana ya existing ko poori tarah update karna — sirf version segment alag hai.
- Kaise kaam karta hai: Path ka version segment `2020-09-01` hai; is version ki alag reference page ka text fetch nahi ho paya (neeche "Uncovered" me wajah hai), isliye is version ke liye rate limit, query params aur body fields alag se verify nahi hue — docs me detail nahi mila — unverified. v2021-08-01 wale entry me diye gaye `productType`, `attributes` aur `requirements` wale body concept ko is version par lagu maan kar likhna invent karna hoga, isliye yahan dobara claim nahi kiya gaya hai. Roles/regions is version ke liye guide table se alag se verify nahi hue — docs me detail nahi mila — unverified.
- Seller-ops use case: Purane integration me nayi listing banana ya poori listing replace karna (naye kaam ke liye v2021-08-01 use karna chahiye).

### patchListingsItem (v2020-09-01, legacy)
- Method + path: `PATCH /listings/2020-09-01/items/{sellerId}/{sku}`
- Kya karta hai: v2021-08-01 wale `patchListingsItem` jaisa hi — listings item ko partially update karna — sirf version segment alag hai.
- Kaise kaam karta hai: Path ka version segment `2020-09-01` hai; is version ki alag reference page ka text fetch nahi ho paya, isliye is version ke liye rate limit, query params, body fields aur patch-op support alag se verify nahi hue — docs me detail nahi mila — unverified.
- Seller-ops use case: Purane integration me ek-do fields ka partial update karna (naye kaam ke liye v2021-08-01 use karna chahiye).

### deleteListingsItem (v2020-09-01, legacy)
- Method + path: `DELETE /listings/2020-09-01/items/{sellerId}/{sku}`
- Kya karta hai: v2021-08-01 wale `deleteListingsItem` jaisa hi — listings item ko delete karna — sirf version segment alag hai.
- Kaise kaam karta hai: Path ka version segment `2020-09-01` hai; is version ki alag reference page ka text fetch nahi ho paya, isliye is version ke liye rate limit, params aur response alag se verify nahi hue — docs me detail nahi mila — unverified.
- Seller-ops use case: Purane integration me listing hatana (naye kaam ke liye v2021-08-01 use karna chahiye).

Note (v2020-09-01 ke baare me): v2021-08-01 guide page par v2020-09-01 ko "Legacy versions" me list kiya gaya hai aur v2020-09-01 ki index page par likha hai ki ye API selling partner listings par programmatic access deti hai aur Product Type Definitions API ke saath use hoti hai. `getListingsItem` aur `searchListingsItems` ko v2020-09-01 ke operations ke roop me is audit me include NAHI kiya gaya hai, kyunki v2020 ki alag operation list fetched official text me verify nahi hui — isliye un dono ko v2020 me hone ka claim nahi kiya gaya hai (dekho "Uncovered / unverified").

---

## 2. Listings Restrictions API (v2021-08-01)

Guide ke mutabiq: current version v2021-08-01 hai, koi legacy version nahi hai ("None"), availability "Sellers only" hai (vendors nahi), sandbox "Static" hai. Ye API batati hai ki Amazon catalog ke kisi item par koi restriction to nahi hai jo uski listing banane se roke. Ek call me multiple Amazon store IDs check kiye ja sakte hain, aur condition type se filter bhi lagaya ja sakta hai. Har Amazon store ID request me rate limit ke liye alag request ki tarah gina jata hai, par call ki cost par iska asar nahi padta. Agar item restricted hai to aage approval lene ke liye next-step links milte hain.

### getListingsRestrictions (v2021-08-01)
- Method + path: `GET /listings/2021-08-01/restrictions`
- Kya karta hai: Amazon Catalog ke kisi item ke liye listing restrictions wapas karta hai — matlab kya seller us item ko list kar sakta hai ya koi approval/restriction beech me hai.
- Kaise kaam karta hai: Ye GET call query params se chalti hai, path me koi sellerId/sku nahi hai. Fetched reference text me ye descriptions mile: ASIN (item ka Amazon Standard Identification Number), condition (restrictions ko filter karne wali condition), sellerId (selling partner identifier, jaise merchant account), `marketplaceIds` required hai (comma-delimited list of Amazon marketplace identifiers). Reason text ki localization ke liye locale param hai — na dene par pehle marketplace ki default language use hoti hai, aur localization na mile to `en_US` default hai; is param ka exact naam fetched text me extract nahi hua — docs me detail nahi mila — unverified. Ek aur description mili: item ka product type — jab brand name ke saath diya jaye to API us product type ke liye brand restrictions ke saath GTIN exemption restrictions bhi evaluate karti hai; in params (brand name / product type) ke exact naam fetched text me extract nahi hue — docs me detail nahi mila — unverified. Rate limit: 5 requests per second, burst 10; guide ke mutabiq har marketplaceId rate limit ke liye alag request gina jata hai. Response me restrictions ki list milti hai aur restricted hone par approval ke liye next-step links milte hain (guide se); poora field-level response schema fetched text me nahi dikha — docs me detail nahi mila — unverified. Auth/role (guide table se): regions NA, EU, FE; required role (kam se kam ek, aur list me sirf yahi hai): Product Listing.
- Seller-ops use case: Koi offer ya listing banane se PEHLE check karna ki us ASIN par brand/category approval ya koi aur restriction to nahi hai, warna mehnat bekaar jayegi.

---

## 3. Product Type Definitions API (v2020-09-01)

Guide ke mutabiq: current version v2020-09-01 hai, koi legacy version nahi hai ("None"), availability "Sellers and Vendors" hai, sandbox "Static" hai. Ye API Amazon catalog ke product types ke liye attribute aur data requirements batati hai, JSON schemas ke roop me. Ye schemas Listings Items API, Catalog Items API aur JSON-based listings feeds (Feeds API) me use hote hain. Schemas JSON Schema 2019-09 ko extend karte hain, aur Amazon ka apna custom vocabulary bhi use karte hain — custom vocabulary ki validation recommended hai par mandatory nahi hai; isse submit karne se pehle zyadatar listings issues pakde ja sakte hain. Jab tak purana `productTypeVersion` specify na kiya jaye, definitions hamesha latest up-to-date catalog requirements batati hain. Variation family listings ke schemas ke liye `getDefinitionsProductType` me `parentageLevel` query param use hota hai (`CHILD`, `PARENT`, ya `NONE`).

### getDefinitionsProductType (v2020-09-01)
- Method + path: `GET /definitions/2020-09-01/productTypes/{productType}`
- Kya karta hai: Kisi ek Amazon product type ki poori definition (schema + requirements) wapas karta hai.
- Kaise kaam karta hai: Path me product type ka naam lagta hai. Query descriptions fetched text se: sellerId optional hai — dene par seller-specific requirements aur values schema me populate ho jati hain, jaise seller se jude brand names. `marketplaceIds` required hai, par is waqt sirf ek marketplaceId tak limited hai. Product type ka version — default `LATEST` hai; prerelease version `RELEASE_CANDIDATE` se manga ja sakta hai, aur agar koi prerelease available nahi hai to `LATEST` live version mil jata hai. Requirements set ka naam dena hota hai (kaunse requirements set ke liye requirements chahiye). `requirementsEnforced` batata hai ki requirements set ke required attributes schema se enforce hote hain ya nahi — non-enforced requirements se bina saare required attributes diye bhi individual attributes ki structural validation ho sakti hai (jaise partial updates ke liye). Locale param display labels aur presentation details ke liye hai — default pehle marketplace ki default language hoti hai. Parentage level param se schema simplify ho jata hai — us listing type se judi conditional logic resolve ho jati hai aur chhota schema milta hai. In params ke exact naam (version, requirements, requirementsEnforced, locale, parentageLevel ke alawa) fetched text me poori tarah extract nahi hue — jahan naam nahi mila wahan docs me detail nahi mila — unverified. Rate limit: Default plan 5 requests per second, burst 10; Selling partner specific plan variable rate aur variable burst hai. Response me product type definition aur uska JSON Schema milta hai — poora field-level schema (jaise schema/metaSchema links, propertyGroups) fetched text me nahi dikha — docs me detail nahi mila — unverified. Auth/role (guide table se): regions NA, EU, FE; required roles (kam se kam ek): Inventory and Order Tracking, Product Listing.
- Seller-ops use case: Listing banane se pehle us product type ke liye exact required attributes, allowed values aur schema nikalna, taaki PUT/PATCH submission reject na ho.

### searchDefinitionsProductTypes (v2020-09-01)
- Method + path: `GET /definitions/2020-09-01/productTypes`
- Kya karta hai: Un Amazon product types ki list dhoondhkar wapas karta hai jinki definitions available hain.
- Kaise kaam karta hai: Query me `marketplaceIds` required hai (comma-delimited list). `keywords` se product types ko naam se search kiya ja sakta hai — aur note hai ki `keywords` ko `itemName` ke saath use nahi kiya ja sakta; keywords na dene par available product types ki poori list mil jati hai. `itemName` se product type recommendation li ja sakti hai — ye ASIN ka title hota hai, aur isko `keywords` ke saath use nahi kiya ja sakta. Display names ke liye locale param hai — default marketplace ki primary locale hoti hai. `keywords` ya `itemName` ke liye language batane wala ek aur param hai — default marketplace ki primary locale hoti hai; in dono locale/language params ke exact naam fetched text me extract nahi hue — docs me detail nahi mila — unverified. Rate limit: Default plan 5 requests per second, burst 10; Selling partner specific plan variable rate aur variable burst hai. Response me matching product types ki list milti hai (har entry me product type ka naam aur woh marketplaceIds jinke liye woh available hai) — poora field-level schema fetched text me nahi dikha — docs me detail nahi mila — unverified. Auth/role (guide table se): regions NA, EU, FE; required roles (kam se kam ek): Inventory and Order Tracking, Product Listing. Guide me iske use cases hain: available definitions dhoondhna, item name se product type recommendations lena, aur product type ke liye recommended browse nodes / item type keywords lena (aakhri wala use case isi operation se juda bataya gaya hai, par uska alag operation naam guide page par nahi dikha — docs me detail nahi mila — unverified).
- Seller-ops use case: Naya product list karne se pehle sahi product type dhoondhna — jaise "LUGGAGE" keyword se, ya item ke naam se recommendation lena.

---

## Uncovered / unverified

- Listings Items API v2020-09-01 ki alag operation list: v2021-08-01 guide page se v2020-09-01 ki index page tak link follow karke pahuncha gaya, par us index page ke fetched text me individual operations ki list extract nahi hui. Isliye v2020 ke liye sirf put/patch/delete ko version-segment wale alag endpoints ke roop me list kiya gaya hai (task ke instruction ke mutabiq jahan path alag ho wahan alag endpoint likhna hai), aur unke rate limits/params ko unverified likha gaya hai. `getListingsItem` aur `searchListingsItems` v2020 me hain ya nahi — ye fetched official text se verify nahi hua, isliye unko v2020 me include nahi kiya gaya hai.
- Chaar guide/reference index pages ka text fetch ek baar rate limit (429) se fail hua tha — woh pages dobara usi URL se nahi khole gaye; unki jagah alag use-case guide pages (jo successfully khule) aur pehle successfully khule reference pages se kaam chalaya gaya hai. Isliye kuch details (jaise Listings Items API Rate Limits page ka poora table) is file me nahi hain.
- `patchListingsItem` (v2021-08-01) ke reference page ka text fetch body se shuru hua tha — method/path ka upari hissa aur usage plan extract nahi hua. Iski path `putListingsItem` / `getListingsItem` wali verified path pattern par likhi gayi hai aur upar "partially verified" ke roop me flag ki gayi hai; iska rate limit unverified hai.
- `deleteListingsItem` (v2021-08-01) ke reference page me path ke placeholders blank dikhe the aur params/response extract nahi hue — path ko partially verified samjho, params/response unverified hain.
- `getListingsItem`, `getListingsRestrictions`, `getDefinitionsProductType` aur `searchDefinitionsProductTypes` ke kuch query param naam fetched text me extract nahi hue (sirf unki descriptions dikhi) — un jagahon par naam ke liye unverified likha gaya hai, aur descriptions ke aadhaar par param ka matlab likha gaya hai, naam invent nahi kiya gaya hai.
- Kisi bhi operation ka poora response field-level schema (jaise ListingsItemSubmissionResponse ke fields, RestrictionList ke andar ke fields, ProductTypeDefinition ke andar ke fields) fetched reference text me nahi dikha (examples "Loading…" par atke the) — isliye response shapes ko sirf guide-level description tak likha gaya hai, field-level detail unverified hai.
- SP-API calls ka token/auth mechanism (jaise Login with Amazon access token kaise milta hai, kitni der valid rehta hai) in fetched pages me detail me nahi dikha — unverified hai. Roles aur regions guide tables se liye gaye hain, wahi verified hain.
- Product Type Definitions guide me "Get recommended browse nodes or item type keywords" ek use case ke roop me list hai, par uske liye koi teesra operation naam guide page par nahi dikha — isliye is audit me sirf 2 operations cover kiye gaye hain; teesra operation ho to woh uncovered hai.
- Batch listings operations: v2021-08-01 ki operation list me koi batch operation (jaise ek call me multiple listings submit karna) guide/reference pages par nahi dikha — guide ke mutabiq bulk ke liye `JSON_LISTINGS_FEED` use hota hai. Agar kisi nayi version me batch operations add hue hon to woh is audit ke scope se bahar hain.


---

# 03 — Catalog Items API, Product Pricing API, Product Fees API

Source: sirf official Amazon SP-API docs — https://developer-docs.amazon.com/sp-api (guide pages aur
https://developer-docs.amazon.com/sp-api/reference/<operation-slug> wale reference pages, text fetch se padhe gaye).
~/workspace/amazon-spapi-public-app/RESEARCH.md sirf background ke liye dekha gaya hai, isko source nahi mana gaya hai.
~/workspace/amazon-mcp use nahi kiya gaya hai. Training data se koi endpoint, parameter ya limit guess nahi kiya gaya hai.

Endpoints audited: 15
- Catalog Items API v2022-04-01: searchCatalogItems, getCatalogItem
- Catalog Items API v2020-12-01: searchCatalogItems, getCatalogItem
- Product Pricing API v0: getPricing, getCompetitivePricing, getListingOffers, getItemOffers, getItemOffersBatch, getListingOffersBatch
- Product Pricing API v2022-05-01: getCompetitiveSummary, getFeaturedOfferExpectedPriceBatch
- Product Fees API v0: getMyFeesEstimateForASIN, getMyFeesEstimateForSKU, getMyFeesEstimates

Common baatein (sab APIs par lagu, official docs se):
- Auth: har call par Login with Amazon (LWA) access token header me chahiye; SP-API calls AWS SigV4 se sign hoti hain.
  (Yeh general SP-API auth rule hai; in teen APIs ke reference pages par alag se auth section render nahi hua.)
- Rate limit header: `x-amzn-RateLimit-Limit` response header me us operation ka lagu limit batata hai, jab available ho.
  Neeche diye gaye rate/burst values reference pages par likhe default values hain; zyada throughput wale selling
  partners ko zyada values mil sakti hain.
- Regions/roles: jahan guide page se mile hain wahi likhe hain; jahan nahi mile wahan "docs me detail nahi mila — unverified" likha hai.
- Note on rate-limit mismatch (Catalog): Catalog Items v2022-04-01 ke consolidated reference page par searchCatalogItems
  aur getCatalogItem dono ka rate 5 req/sec, burst 5 likha hai, jabki inhi operations ke alag reference pages
  (updated 2026-09-10) par rate 2 req/sec, burst 2 likha hai. Neeche reference-page wale values likhe hain aur
  mismatch ko Uncovered section me bhi note kiya gaya hai.

---

## 1. Catalog Items API

Guide page ke mutabiq: current version v2022-04-01 hai; legacy versions v0 (deprecated) aur v2020-12-01 hain.
Availability: Sellers and Vendors. Kaam: Amazon catalog ke items ki detail nikalna — summaries, attributes, browse
classifications, dimensions, product identifiers, images, sales ranks, relationships — aur identifier ya keywords se search karna.
Vendors ko extra vendor-specific details milte hain.

### searchCatalogItems (v2022-04-01)
- Method + path: `GET /catalog/2022-04-01/items`
- Kya karta hai: Amazon catalog items ki list search karta hai — identifier se ya keywords se — aur item-related information deta hai.
- Kaise kaam karta hai: Required parameter: `marketplaceIds` (comma-delimited list, max 1 marketplace is version me).
  `identifiers` (max 20) aur `keywords` (max 20) ek request me ek saath nahi diye ja sakte. `identifiersType` tab required hai
  jab `identifiers` diya jaye; values: ASIN, EAN, GTIN, ISBN, JAN, MINSAN, SKU, UPC. `sellerId` tab required hai jab
  `identifiersType` SKU ho. Optional: `includedData` (default `summaries`; values: attributes, classifications, dimensions,
  identifiers, images, productTypes, relationships, salesRanks, summaries, vendorDetails), `locale`, `brandNames` aur
  `classificationIds` (sirf keywords wali search me, identifiers ke saath nahi), `keywordsLocale`. Pagination: `pageSize`
  (default 10, max 20) aur `pageToken`; response me `pagination` me `nextToken`/`previousToken` milte hain aur
  identifiers wali search me `numberOfResults` total count hota hai; max 1,000 items tak page kiye ja sakte hain.
  Response shape: `ItemSearchResults` — `numberOfResults`, `pagination`, `refinements` (keywords search ke liye),
  `items` (har item ek `Item` object: asin + maange gaye datasets). Roles: Product Listing (kam se kam ek required role);
  regions: NA, EU, FE. Rate limit: 2 req/sec, burst 2 (reference page; consolidated page par 5/5 likha hai — upar note dekho).
- Seller-ops use case: Kisi GTIN/EAN/ASIN se check karna ki product Amazon catalog me hai ya nahi, aur uska title, image, sales rank aur variation data nikalna.

### getCatalogItem (v2022-04-01)
- Method + path: `GET /catalog/2022-04-01/items/{asin}` (reference page par base URL `/catalog/2022-04-01/items/` tak dikha hai;
  `asin` path parameter hai — yeh consolidated reference page se confirmed hai)
- Kya karta hai: Ek ASIN ke liye Amazon catalog item ki detail nikalta hai.
- Kaise kaam karta hai: Path parameter: `asin` (required). Query: `marketplaceIds` (required, comma-delimited list),
  `includedData` (optional, default `summaries`; vahi datasets jo searchCatalogItems me hain — attributes, classifications,
  dimensions, identifiers, images, productTypes, relationships, salesRanks, summaries, vendorDetails; vendorDetails sirf
  vendors ko milta hai), `locale` (optional, localized summaries ke liye; default marketplace ka primary locale).
  Response shape: `Item` — `asin` (required) + maange gaye datasets. Roles: Product Listing; regions: NA, EU, FE.
  Rate limit: 2 req/sec, burst 2 (reference page; consolidated page par 5/5 likha hai — upar note dekho).
- Seller-ops use case: Listing banane ya optimize karne se pehle kisi ASIN ka catalog data (title, brand, images, attributes, variation parent/child) verify karna.

### searchCatalogItems (v2020-12-01)
- Method + path: `GET /catalog/2020-12-01/items` (version segment official guide page ki legacy-version listing se confirmed hai;
  is version ka full reference page text fetch me sirf stub ki tarah render hua, isliye neeche ke fields ke liye alag note dekho)
- Kya karta hai: v2022-04-01 wale searchCatalogItems jaisa hi — identifier ya keywords se Amazon catalog items search karta hai.
- Kaise kaam karta hai: Required parameters, key query fields, response shape, pagination aur rate limits —
  docs me detail nahi mila — unverified (official v2020-12-01 reference page text fetch me poora render nahi hua, sirf
  guide/model links dikhe; is version ke operation-level params ko is audit me verify nahi kiya gaya hai).
  Roles/regions — docs me detail nahi mila — unverified.
- Seller-ops use case: v2022 wali search jaisa hi — purane version par chal rahe integration ke liye catalog search karna.

### getCatalogItem (v2020-12-01)
- Method + path: `GET /catalog/2020-12-01/items/{asin}` (version segment official guide page ki legacy-version listing se confirmed hai;
  is version ka full reference page text fetch me sirf stub ki tarah render hua)
- Kya karta hai: v2022-04-01 wale getCatalogItem jaisa hi — ek ASIN ke liye catalog item ki detail nikalta hai.
- Kaise kaam karta hai: Required parameters, key query fields (marketplaceIds, includedData, locale), response shape aur
  rate limits — docs me detail nahi mila — unverified (official v2020-12-01 reference page text fetch me poora render nahi hua).
  Roles/regions — docs me detail nahi mila — unverified.
- Seller-ops use case: v2022 wale getCatalogItem jaisa hi — purane version par chal rahe integration ke liye ek ASIN ki detail nikalna.

### Catalog Items API v0 — alag entry nahi banayi gayi (wajah neeche)
- Guide page ke mutabiq v0 ek legacy version hai aur deprecated hai (deprecation announcement ka link guide page par hai).
  v0 ke operations ki list official reference text fetch se verify nahi ho saki — iska reference page fetch timeout hua aur
  usko dobara try nahi kiya gaya. Isliye v0 ke liye koi operation entry invent nahi ki gayi hai; poora vivran
  "Uncovered / unverified" section me hai. v0 ko endpoint count (15) me shaamil nahi kiya gaya hai.

---

## 2. Product Pricing API

Kaam (official reference pages se): Amazon Marketplace products ke liye product pricing aur offer information nikalna.
Do versions mile hain: v0 (6 operations) aur v2022-05-01 (2 batch operations). Roles/regions ke liye is API ka guide page
is audit ke dauran text fetch me rate-limit ki wajah se khul nahi saka, isliye har operation par roles ke liye
"docs me detail nahi mila — unverified" likha hai — koi role guess nahi kiya gaya hai.

### getPricing (v0)
- Method + path: `GET /products/pricing/v0/price`
- Kya karta hai: Seller ke offer listings ki pricing information deta hai, seller SKU ya ASIN ke basis par.
- Kaise kaam karta hai: Query parameters: `MarketplaceId` (marketplace jiske liye prices chahiye), `Asins` (max 20 ASINs),
  `Skus` (max 20 seller SKUs), `ItemType` (Asin ya Sku — batata hai ki Asins list use hogi ya Skus list),
  `ItemCondition` (New, Used, Collectible, Refurbished, Club — offer listings ko condition se filter karta hai),
  offer type (B2C ya B2B; default B2C). Required/optional flags — docs me detail nahi mila — unverified
  (reference page ke text extraction me parameter names ke saath required flag render nahi hua). Note: parameters me
  special characters ho sakte hain, isliye URL encoding zaroori hai (SKUs ke liye official URL-encoding guide ka hawala
  reference page par hai). Response shape — docs me detail nahi mila — unverified (reference page par response example
  render nahi hua). Pagination: is operation par lagu nahi hai (ek call me max 20 ASIN/SKU). Rate limit: 0.5 req/sec, burst 1.
  Roles/regions — docs me detail nahi mila — unverified.
- Seller-ops use case: Apne khud ke listings ki current price/condition dekhna, repricing se pehle.

### getCompetitivePricing (v0)
- Method + path: `GET /products/pricing/v0/competitivePrice`
- Kya karta hai: Seller ke offer listings ki competitive pricing information deta hai, seller SKU ya ASIN ke basis par.
- Kaise kaam karta hai: Query parameters: `MarketplaceId`, `Asins` (max 20), `Skus` (max 20), `ItemType` (Asin ya Sku),
  `CustomerType` (Consumer ya Business buyers ke nazariye se pricing; default Consumer). Required/optional flags —
  docs me detail nahi mila — unverified (wahi extraction wajah). URL encoding note getPricing jaisa hi hai.
  Response shape — docs me detail nahi mila — unverified. Pagination: lagu nahi hai (max 20 items per call).
  Rate limit: 0.5 req/sec, burst 1. Roles/regions — docs me detail nahi mila — unverified.
- Seller-ops use case: Apne ASIN/SKU par competition ki pricing dekhna — Buy Box/competitive position samajhne ke liye.

### getListingOffers (v0)
- Method + path: `GET /products/pricing/v0/listings/{SellerSKU}/offers`
- Kya karta hai: Ek SKU listing ke liye sabse kam price wale offers deta hai.
- Kaise kaam karta hai: Path parameter: `SellerSKU` (marketplace me item ki pehchaan; seller ke SellerId se qualified hota hai,
  jo har operation ke saath bheja jata hai). Query: `MarketplaceId`, `ItemCondition` (required jaisa dikha hai;
  values: New, Used, Collectible, Refurbished, Club), `CustomerType` (Consumer ya Business; default Consumer).
  Required/optional flags (ItemCondition ke alawa) — docs me detail nahi mila — unverified. URL encoding note lagu hai.
  Response shape — docs me detail nahi mila — unverified. Pagination: lagu nahi hai (single SKU).
  Rate limit: 1 req/sec, burst 2. Roles/regions — docs me detail nahi mila — unverified.
- Seller-ops use case: Apni ek SKU par sabse saste competing offers dekhna — price match ya undercut karne se pehle.

### getItemOffers (v0)
- Method + path: `GET /products/pricing/v0/items/{Asin}/offers`
- Kya karta hai: Ek item (ASIN) ke liye sabse kam price wale offers deta hai.
- Kaise kaam karta hai: Path parameter: `Asin`. Query: `MarketplaceId`, `ItemCondition` (New, Used, Collectible,
  Refurbished, Club), `CustomerType` (Consumer ya Business; default Consumer). Required/optional flags —
  docs me detail nahi mila — unverified. Response shape — docs me detail nahi mila — unverified.
  Pagination: lagu nahi hai (single ASIN). Rate limit: 0.5 req/sec, burst 1.
  Roles/regions — docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi ASIN par lowest offers dekhna — nayi listing ki price set karne ya Buy Box chance aakne ke liye.

### getItemOffersBatch (v0)
- Method + path: docs me detail nahi mila — unverified (is operation ka reference page text fetch me poora render nahi hua —
  sirf batch-request schema dikha; batch endpoint ka path aur rate limit us page par nahi dikhe, isliye yahan invent nahi kiye gaye hain)
- Kya karta hai: ASIN ke basis par items ke ek batch ke liye sabse kam price wale offers deta hai.
- Kaise kaam karta hai: Body me individual requests ki list hoti hai; har individual request me `uri` (bina query parameters
  ke, us operation ka resource path — getItemOffers ke liye example: `/products/pricing/v0/items/B000P6Q7MY/offers`),
  `method` (individual API ka HTTP method — yahan GET), aur optional `headers` hote hain. Individual request ke fields:
  `MarketplaceId`, `ItemCondition` (New, Used, Collectible, Refurbished, Club), `CustomerType` (Consumer ya Business;
  default Consumer). Batch ka apna path aur rate limit — docs me detail nahi mila — unverified.
  Response shape — docs me detail nahi mila — unverified. Pagination: batch ke andar lagu nahi hai.
  Roles/regions — docs me detail nahi mila — unverified.
- Seller-ops use case: Ek hi call me kayi ASINs ke lowest offers nikalna — bulk repricing/monitoring ke liye.

### getListingOffersBatch (v0)
- Method + path: docs me detail nahi mila — unverified (wahi wajah — reference page par sirf batch-request schema render hua)
- Kya karta hai: SKU listings ke ek batch ke liye sabse kam price wale offers deta hai.
- Kaise kaam karta hai: Body me individual requests ki list hoti hai; har individual request me `uri` (getListingOffers ka
  path — example: `/products/pricing/v0/listings/B000P6Q7MY/offers`), `method` (GET), aur optional `headers` hote hain.
  Individual request ke fields: `MarketplaceId`, `ItemCondition` (New, Used, Collectible, Refurbished, Club),
  `CustomerType` (Consumer ya Business; default Consumer). Batch ka apna path aur rate limit —
  docs me detail nahi mila — unverified. Response shape — docs me detail nahi mila — unverified.
  Roles/regions — docs me detail nahi mila — unverified.
- Seller-ops use case: Ek hi call me kayi SKUs ke lowest offers nikalna — apne poore catalog ki price monitoring ke liye.

### getCompetitiveSummary (v2022-05-01)
- Method + path: docs me detail nahi mila — unverified (reference page par batch-request schema dikha, batch endpoint ka
  path aur rate limit render nahi hue)
- Kya karta hai: Ek batch me kayi ASINs ke liye competitive pricing summary deta hai (official changelog ke mutabiq is
  operation me baad me `sampleLocation` bhi juda — yeh representative location hai us segment ki jahan offer featured hai).
- Kaise kaam karta hai: Body me `requests` array hota hai; har individual request me: `asin`, `marketplaceId`
  (Amazon store ka globally unique identifier), `includedData` (maanga gaya competitive pricing data — supported data
  types ki list reference page par enum ke roop me hai), aur `lowestPricedOffersInput` (sirf tab valid jab `includedData`
  me `lowestPricedOffers` maanga gaya ho). Har individual request ka apna `method` aur `uri` bhi hota hai (batch pattern).
  Batch endpoint ka path, rate limit aur response shape — docs me detail nahi mila — unverified.
  Roles/regions — docs me detail nahi mila — unverified.
- Seller-ops use case: Kayi ASINs ka competitive summary ek saath nikalna — kis product par featured offer ki race me kahan khade hain, yeh dekhne ke liye.

### getFeaturedOfferExpectedPriceBatch (v2022-05-01)
- Method + path: docs me detail nahi mila — unverified (batch endpoint ka path aur rate limit reference page par render nahi hue)
- Kya karta hai: Batched requests ke jawab me har request ke liye Featured Offer Expected Price (FOEP) deta hai — matlab
  woh computed listing price jis par ya jis se neeche seller ke featured offer banne ki ummeed kar sakta hai (applicable
  promotions se pehle). Featured offer guaranteed nahi hai — competing offers badal sakte hain aur fulfillment
  capability jaise factors se alag offers featured ho sakte hain.
- Kaise kaam karta hai: Body me individual requests ki list hoti hai; har individual request ka URI hota hai:
  `/products/pricing/2022-05-01/offer/featuredOfferExpectedPrice`, method, optional body aur headers. Individual request
  ke fields: `marketplaceId`, seller `SKU`, aur `segment` (input segment — location information jis ke liye FOEP chahiye;
  official changelog ke mutabiq `getCompetitiveSummary` se mila `sampleLocation` yahan location-specific FOEP ke liye use
  ho sakta hai). Batch endpoint ka path, rate limit aur response shape — docs me detail nahi mila — unverified.
  Roles/regions — docs me detail nahi mila — unverified.
- Seller-ops use case: Yeh jaanna ki featured offer (Buy Box) jeetne ke liye price kitna rakhna chahiye — repricing strategy ke liye.
- Note: Is version me standalone (single) FOEP operation ka alag reference page text fetch me nahi mila — uske do
  slug try karne par "Page Not Found" mila. Isliye v2022-05-01 me sirf yeh batch operation count kiya gaya hai;
  single FOEP ko alag endpoint nahi mana gaya hai.

---

## 3. Product Fees API

Kaam (official reference pages se): Kisi product ke estimated fees nikalna, taaki seller un fees ko apni pricing me
ginn sake. Version: v0 (3 operations, sab POST). Estimate sirf estimate hai — actual costs alag ho sakte hain;
sabse fresh fee schedule ke liye Seller Central me "fees" search karne ko kaha gaya hai. Har fees request me ek
original identifier hona chahiye; wahi identifier estimate me wapas milta hai taaki request aur estimate ko milaya ja sake.

### getMyFeesEstimateForASIN (v0)
- Method + path: `POST /products/fees/v0/items/{Asin}/feesEstimate`
- Kya karta hai: Diye gaye ASIN wale item ke estimated fees deta hai, request body me diye gaye marketplace ke liye.
- Kaise kaam karta hai: Path parameter: `Asin` (required). Body (required): `FeesEstimateRequest` — ek product, marketplace
  aur proposed price jis se estimated fees maangi jati hai (body ke andar ke fields ka detail reference page par render
  nahi hua — docs me detail nahi mila — unverified). Seller is operation ko us item ke liye bhi call kar sakta hai
  jiski price abhi set nahi hui hai, taaki fees ko pehle se dhyan me rakha ja sake. Note: ASIN wale estimates me
  item ke catalog size ka use hota hai, jo hamesha Amazon ko bheje gaye actual item ke size se match nahi karta —
  isliye estimate alag ho sakta hai. Response shape — docs me detail nahi mila — unverified (response example render nahi hua).
  Pagination: lagu nahi hai. Rate limit: 1 req/sec, burst 2. Roles: Pricing aur Product Listing role (official Product Fees
  tutorial page se — SKU wale tutorial me yahi role bataya gaya hai; ASIN operation ke liye alag role page par nahi dikha,
  isliye yeh role dono par lagu mana gaya hai, regions — docs me detail nahi mila — unverified).
- Seller-ops use case: Kisi ASIN ko list karne se pehle us par lagne wale referral + FBA fees ka andaza lagana — margin check ke liye.

### getMyFeesEstimateForSKU (v0)
- Method + path: `POST /products/fees/v0/listings/{SellerSKU}/feesEstimate`
- Kya karta hai: Diye gaye seller SKU wale item ke estimated fees deta hai, request body me diye gaye marketplace ke liye.
- Kaise kaam karta hai: Path parameter: `SellerSKU` (required; seller ke SellerId se qualified hota hai). Body (required):
  `FeesEstimateRequest` — product, marketplace aur proposed price (andar ke fields — docs me detail nahi mila — unverified).
  Price set karne se pehle call kiya ja sakta hai. Note: SKU wale estimates me real item measurements ka use hota hai —
  lekin sirf tab jab seller apne items Amazon ko bhej chuka ho — isliye yeh ASIN wale estimate se zyada accurate hota hai.
  SKU me special characters ho sakte hain, isliye URL encoding zaroori hai. Response shape —
  docs me detail nahi mila — unverified. Pagination: lagu nahi hai. Rate limit: 1 req/sec, burst 2.
  Roles: Pricing aur Product Listing (official tutorial page se — tutorial me developer profile aur app registration
  dono par yeh role chahiye bataya gaya hai); regions — docs me detail nahi mila — unverified.
- Seller-ops use case: Apni existing SKU par exact fees ka andaza lagana — price change ya promotion se pehle margin verify karna.

### getMyFeesEstimates (v0)
- Method + path: `POST /products/fees/v0/feesEstimate`
- Kya karta hai: Products ki ek list ke estimated fees deta hai (batch version).
- Kaise kaam karta hai: Body (required): `GetMyFeesEstimates` request — products ki list ke liye estimated fees ki request
  (andar ke fields — docs me detail nahi mila — unverified). Koi path parameter nahi hai. Response shape —
  docs me detail nahi mila — unverified. Pagination: lagu nahi hai. Rate limit: 0.5 req/sec, burst 1.
  Roles/regions — docs me detail nahi mila — unverified (ASIN/SKU operations wale tutorial se role ka andaza lagaya ja
  sakta hai, par is batch operation ke liye alag se verify nahi hua hai, isliye yahan unverified likha hai).
- Seller-ops use case: Ek hi call me kayi products ke fees ka andaza lagana — poore catalog ki profitability review ke liye.

---

## Uncovered / unverified

1. Catalog Items API v0 ke operations: official guide page par v0 ko deprecated legacy version bataya gaya hai, par
   uske operations ki list official reference text fetch se verify nahi ho saki — v0 reference page ka fetch timeout hua
   aur us request ko dobara try nahi kiya gaya. Isliye v0 ke liye koi operation entry nahi banayi gayi aur v0 count me nahi hai.
2. Catalog Items API v2020-12-01 ke operation-level params, response shapes aur rate limits: official v2020-12-01
   reference page text fetch me sirf stub ki tarah render hua (guide/model links ke saath), isliye in fields ko
   "docs me detail nahi mila — unverified" likha gaya hai. Sirf version ka naam aur uska legacy status guide page se verified hai.
3. Product Pricing API ka guide page (roles + regions): is audit ke dauran text fetch rate-limit (429) ki wajah se
   khul nahi saka, aur us failed request ko dobara try nahi kiya gaya. Isliye Pricing ke sab operations par roles/regions
   unverified likhe hain. Product Fees ka guide page bhi isi wajah se nahi khula; Fees ke roles sirf official SKU
   tutorial page ke search snippet se liye gaye hain (Pricing + Product Listing).
4. Pricing v0 ke batch operations (getItemOffersBatch, getListingOffersBatch) aur Pricing v2022-05-01 ke dono batch
   operations (getCompetitiveSummary, getFeaturedOfferExpectedPriceBatch) ke batch endpoint paths aur rate limits:
   inke reference pages par sirf batch-request schema render hua, endpoint path/rate-limit section render nahi hua.
   Isliye in fields ko unverified likha gaya hai — koi path ya limit guess nahi kiya gaya hai.
5. Pricing v2022-05-01 me standalone getFeaturedOfferExpectedPrice operation: uske do slug try karne par official
   docs par "Page Not Found" mila. Isliye isko alag endpoint nahi mana gaya hai; FOEP sirf batch operation ke andar
   individual request URI ke roop me verified hai. Agar standalone operation kisi aur slug par maujood hai to woh is audit me uncovered hai.
6. Catalog rate-limit mismatch: v2022-04-01 consolidated reference page par searchCatalogItems aur getCatalogItem ka
   rate 5 req/sec, burst 5 hai; alag reference pages (updated 2026-09-10) par 2 req/sec, burst 2 hai. Neeche reference-page
   wale values use kiye gaye hain; kaun sa value production me lagu hoga, yeh official docs se aur verify karna baaki hai.
7. Jin reference pages par response example "Loading…" ya "technical issues" ki wajah se render nahi hua (Catalog ke dono
   operations, Pricing ke sab v0 operations, Fees ke teeno operations), unki response shapes ko unverified likha gaya hai —
   sirf wahi response fields likhe gaye hain jo consolidated Catalog reference page par dikhe (Item / ItemSearchResults).
8. Pricing v0 operations ke required/optional flags: reference pages ke text extraction me parameter descriptions to dikhe,
   par required flag har parameter ke liye render nahi hua. Isliye jahan flag clearly nahi dikha wahan unverified likha gaya hai.
9. Auth detail: teenon APIs ke liye LWA token + SigV4 general SP-API rule ke roop me likha gaya hai; in APIs ke apne
   reference pages par alag auth section render nahi hua, isliye operation-level auth/role requirement jahan nahi mili wahan unverified hai.


---

# 04 — Feeds API, Reports API, Uploads API

Endpoints audited: 12

Feeds API (v2021-06-30): createFeedDocument, createFeed, getFeed, cancelFeed, getFeeds, getFeedDocument
Reports API (v2021-06-30): createReport, getReport, cancelReport, getReports, getReportDocument
Uploads API (v2020-11-01): createUploadDestinationForResource

Source: official Amazon SP-API docs, https://developer-docs.amazon.com/sp-api — har operation ka reference page text fetch karke check kiya gaya hai. Jahan reference page ka text fetch poora nahi mila (response example "Loading…" dikha, ya page ka upari hissa kata hua mila), wahan us field par "docs me detail nahi mila — unverified" likha hai. Koi endpoint, parameter ya limit guess nahi kiya gaya hai.

Note on base URL: reference pages me NA endpoint dikhta hai — `https://sellingpartnerapi-na.amazon.com`. EU/FE ya India ke liye kaunsa host use hota hai, ye is section ke liye verify nahi hua — docs me detail nahi mila — unverified. Har SP-API call me aam taur par LWA access token header me chahiye hota hai, lekin in reference pages ke fetched text me auth/role ka alag section nahi mila — isliye har entry me role ke liye "docs me detail nahi mila — unverified" likha hai, jab tak guide page se verify na ho.

## Feeds API (v2021-06-30)

### Feeds ka async flow — Kaise kaam karta hai

1. `createFeedDocument` call karo — ye presigned upload URL aur `feedDocumentId` deta hai.
2. Us presigned URL par feed ka content upload karo (SP-API call nahi, seedha URL par upload).
3. `createFeed` call karo, usme `feedType`, `marketplaceIds` aur `inputFeedDocumentId` do — tabhi Amazon feed ko process karna shuru karta hai.
4. `getFeed` (ya `getFeeds`) se status poll karo: `IN_QUEUE` (abhi shuru nahi hua), `IN_PROGRESS` (process ho raha hai), `DONE` (poora ho gaya — result document me errors check karo), `FATAL` (fatal error se abort hua — kuch, koi ya saare operations complete ho sakte hain), `CANCELLED` (cancel ho gaya).
5. `DONE` hone par `getFeed` se mila `resultFeedDocumentId` lekar `getFeedDocument` call karo — ye processing report download karne ke liye URL/details deta hai.
6. Agar feed abhi `IN_QUEUE` me hai to `cancelFeed` se cancel kar sakte ho.

Important note (official Feeds guide ke hisaab se): 31 July 2025 se Feeds API legacy XML aur flat file listing feeds (pricing, inventory, relationships, images) support nahi karta — aise feeds par `getFeed` me fatal `processingStatus` milta hai. Isliye listing kaam ke liye naya JSON/Listings workflow dekhna chahiye — is section me us workflow ka detail verify nahi hua.

### createFeedDocument
- Method + path: `POST /feeds/2021-06-30/documents`
- Kya karta hai: Feed upload karne ke liye ek feed document banata hai — presigned URL aur `feedDocumentId` deta hai, jise baad me `createFeed` me dena hota hai.
- Kaise kaam karta hai: Body me required field `contentType` (string) — feed ka content type, jaise feed type ke hisaab se text/xml ya text/tab-separated-values. Response me `feedDocumentId` aur presigned `url` milta hai. Auth/role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota. Rate limit: 0.5 requests per second, burst 15 (default usage plan; `x-amzn-RateLimit-Limit` header me applied limit mil sakta hai).
- Seller-ops use case: Bulk me listing/inventory/price data Amazon ko bhejne se pehle upload jagah banana.

### createFeed
- Method + path: `POST /feeds/2021-06-30/feeds`
- Kya karta hai: Upload ho chuke feed document ko Amazon ko submit karta hai, taaki wo use process kare.
- Kaise kaam karta hai: Pehle feed document ka content upload karna zaroori hai, uske baad hi ye call karo. Body required fields: `feedType` (string), `marketplaceIds` (array of strings, 1 se 25 tak — jin marketplaces par feed apply karni hai), `inputFeedDocumentId` (string — `createFeedDocument` se mila ID). Optional field: `feedOptions` (object — feed type ke hisaab se extra options). Response shape: docs me detail nahi mila — unverified (reference page ka response example text fetch me "Loading…" dikha). Auth/role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota. Rate limit: 0.0083 requests per second, burst 15 — lekin docs me ye bhi likha hai ki `JSON_LISTINGS_FEED` feed type ka rate limit is operation ke aam limit se alag hai; us alag limit ka number docs me detail nahi mila — unverified.
- Seller-ops use case: Ek hi baar me bahut saare SKUs ki listing, price ya inventory update submit karna.

### getFeed
- Method + path: `GET /feeds/2021-06-30/feeds/{feedId}`
- Kya karta hai: Ek khaas feed ki details deta hai, jisme agar available ho to `feedDocumentId` (result document ka ID) bhi hota hai.
- Kaise kaam karta hai: Path me `feedId` dena hota hai — path parameter ka naam text fetch me poora nahi dikha, isliye docs me detail nahi mila — unverified (lekin URL pattern se `feedId` hi banta hai). Response me feed ki `processingStatus` milti hai: `IN_QUEUE`, `IN_PROGRESS`, `DONE`, `FATAL`, `CANCELLED`. Poora response shape: docs me detail nahi mila — unverified. Auth/role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota. Rate limit: 2 requests per second, burst 15.
- Seller-ops use case: Submit ki hui feed ka status check karna — process hui ya fail hui.

### cancelFeed
- Method + path: `DELETE /feeds/2021-06-30/feeds/{feedId}`
- Kya karta hai: Ek khaas feed ko cancel karta hai.
- Kaise kaam karta hai: Sirf wahi feed cancel ho sakti hai jiska `processingStatus=IN_QUEUE` ho. Cancel ki hui feed baad me `getFeed` aur `getFeeds` call me dikhti hai. Path parameter ka naam text fetch me poora nahi dikha — docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified. Auth/role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota. Rate limit: 2 requests per second, burst 15.
- Seller-ops use case: Galti se submit hui ya ab zaroorat na rahi feed ko process shuru hone se pehle rokna.

### getFeeds
- Method + path: `GET /feeds/2021-06-30/feeds`
- Kya karta hai: Filter ke hisaab se match karne wali feeds ki details list karta hai.
- Kaise kaam karta hai: Query params — `feedTypes` (array of strings, 1 se 10 tak) ya `nextToken` me se ek dena zaroori hai; `feedTypes` dene par saath me `processingStatuses`, `marketplaceIds`, `createdSince`, `createdUntil` aur `pageSize` bhi de sakte ho. `marketplaceIds` (array, 1 se 10 tak), `processingStatuses` (array — `CANCELLED`, `DONE`, `FATAL`, `IN_PROGRESS`, `IN_QUEUE`), `createdSince` (date-time, ISO 8601 — default 90 din pehle; feeds maximum 90 din tak retain hoti hain), `createdUntil` (date-time — default abhi ka time). Pagination: `pageSize` (integer, 1 se 100, default 10); result zyada hone par response me `nextToken` milta hai, aur agle page ke liye `getFeeds` ko sirf us token ke saath call karo — `nextToken` ke saath koi aur parameter dene par request fail ho jati hai. Response shape: docs me detail nahi mila — unverified. Auth/role: docs me detail nahi mila — unverified. Rate limit: 0.0222 requests per second, burst 10.
- Seller-ops use case: Pichle kuch din me submit ki hui saari feeds ka status ek saath dekhna aur failed feeds dhoondhna.

### getFeedDocument
- Method + path: `GET /feeds/2021-06-30/documents/{feedDocumentId}`
- Kya karta hai: Ek feed document ko retrieve karne ke liye zaroori jaankari deta hai (jaise processing report download karne ke liye URL).
- Kaise kaam karta hai: Path me required `feedDocumentId` (string — document ka identifier). Query param optional: `enableContentEncodingUrlHeader` (boolean — `true` hone par, jab `compressionAlgorithm` `GZIP` ho to returned URL par Content-Encoding header `gzip` set hota hai, default `identity` ki jagah, taaki HTTP client apne aap decompress kar sake). Response shape: docs me detail nahi mila — unverified. Auth/role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota. Rate limit: 0.0222 requests per second, burst 10.
- Seller-ops use case: Feed process hone ke baad uski processing report (kaunsi line fail hui, kya error aaya) download karna.

## Reports API (v2021-06-30)

### Reports ka async flow — Kaise kaam karta hai

1. `createReport` call karo — `reportType` aur `marketplaceIds` do, optional `dataStartTime`/`dataEndTime`/`reportOptions` do. Ye `reportId` deta hai.
2. `getReport` se status poll karo: `IN_QUEUE` (abhi shuru nahi hua), `IN_PROGRESS` (ban raha hai), `DONE` (taiyaar hai), `FATAL` (fatal error se abort hua), `CANCELLED` (cancel ho gaya — khud cancel karne par, ya data na hone par automatic cancel hone par).
3. `DONE` hone par `getReport` se mila `reportDocumentId` lekar `getReportDocument` call karo — ye report file download karne ke liye URL/details deta hai.
4. Agar report abhi `IN_QUEUE` me hai to `cancelReport` se cancel kar sakte ho. Reports maximum 90 din tak retain hoti hain (ye `getReports` ke `createdSince` default se verify hua hai).
5. Ek hi report type ko baar-baar banane ki jagah schedule bhi banaya ja sakta hai — schedule wale operations is section me verify nahi ho paye, neeche "Uncovered / unverified" dekho.

### createReport
- Method + path: `POST /reports/2021-06-30/reports` — method/path is section ke text fetch me upari hissa kata hua mila, isliye docs me detail nahi mila — unverified (lekin body fields neeche official reference page se verify hue hain)
- Kya karta hai: Ek nayi report banane ka request deta hai — Amazon use async me banata hai.
- Kaise kaam karta hai: Body required fields: `reportType` (string — Report Type Values list se chunna hota hai), `marketplaceIds` (array of strings, 1 se 25 tak — report document me in marketplaces ka data aayega, jab tak report type kuch aur na kahe). Optional fields: `dataStartTime` (date-time, ISO 8601 — data select karne ki range ki shuruaat; default abhi ka time; current time se pehle ya barabar hona chahiye; har report type ise use nahi karta), `dataEndTime` (date-time, ISO 8601 — range ka ant; default abhi ka time; same rule), `reportOptions` (object — report type ke hisaab se extra jaankari). Response shape aur rate limit: docs me detail nahi mila — unverified (reference page ka upari hissa text fetch me nahi mila). Auth/role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: Orders, inventory, settlement ya sales/traffic ki bulk report mangwana — jaise hisaab-kitab ya stock analysis ke liye.

### getReport
- Method + path: `GET /reports/2021-06-30/reports/{reportId}`
- Kya karta hai: Ek khaas report ki details deta hai, jisme agar available ho to `reportDocumentId` bhi hota hai.
- Kaise kaam karta hai: Path me report ka ID dena hota hai — path parameter ka naam text fetch me poora nahi dikha, isliye docs me detail nahi mila — unverified. Response me `processingStatus` milta hai (`CANCELLED`, `DONE`, `FATAL`, `IN_PROGRESS`, `IN_QUEUE` — ye values `getReports` page se verify hui hain). Poora response shape: docs me detail nahi mila — unverified. Auth/role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota. Rate limit: 2 requests per second, burst 15.
- Seller-ops use case: Mangi hui report taiyaar hui ya nahi, ye status check karna.

### cancelReport
- Method + path: `DELETE /reports/2021-06-30/reports/{reportId}`
- Kya karta hai: Ek khaas report ko cancel karta hai.
- Kaise kaam karta hai: Sirf wahi report cancel ho sakti hai jiska `processingStatus=IN_QUEUE` ho. Cancel ki hui report baad me `getReport` aur `getReports` call me dikhti hai. Path parameter ka naam text fetch me poora nahi dikha — docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified. Auth/role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota. Rate limit: 0.0222 requests per second, burst 10.
- Seller-ops use case: Galat type ya galat date range se mangi hui report ko banne se pehle rokna.

### getReports
- Method + path: `GET /reports/2021-06-30/reports`
- Kya karta hai: Filter ke hisaab se match karne wali reports ki details list karta hai.
- Kaise kaam karta hai: Query params — `reportTypes` (array of strings, 1 se 10 tak — Report Type Values se) ya `nextToken` me se ek dena zaroori hai; `reportTypes` dene par saath me `processingStatuses`, `marketplaceIds`, `createdSince`, `createdUntil` aur `pageSize` bhi de sakte ho. `processingStatuses` (array — `CANCELLED`: khud cancel ya data na hone par automatic cancel; `DONE`: poora ho gaya; `FATAL`: fatal error se abort; `IN_PROGRESS`: ban raha hai; `IN_QUEUE`: abhi shuru nahi hua, kisi aur `IN_PROGRESS` report ka wait kar raha ho sakta hai), `marketplaceIds` (array, 1 se 10 tak), `createdSince` (date-time, ISO 8601 — default 90 din pehle; reports maximum 90 din tak retain hoti hain), `createdUntil` (date-time — default abhi ka time). Pagination: `pageSize` (integer, 1 se 100, default 10); result zyada hone par response me `nextToken` milta hai, aur agle page ke liye `getReports` ko sirf us token ke saath call karo — `nextToken` ke saath koi aur parameter dene par request fail ho jati hai. Response shape: docs me detail nahi mila — unverified. Auth/role: docs me detail nahi mila — unverified. Rate limit: 0.0222 requests per second, burst 10.
- Seller-ops use case: Pichle dino me mangi hui saari reports ka status dekhna aur taiyaar report dhoondhna.

### getReportDocument
- Method + path: `GET /reports/2021-06-30/documents/{reportDocumentId}`
- Kya karta hai: Ek report document ko retrieve karne ke liye zaroori jaankari deta hai (report file download karne ke liye URL).
- Kaise kaam karta hai: Path me required `reportDocumentId` (string — report document ka identifier). Query param optional: `enableContentEncodingUrlHeader` (boolean — `true` hone par, jab `compressionAlgorithm` `GZIP` ho to returned URL par Content-Encoding header `gzip` set hota hai, default `identity` ki jagah, taaki HTTP client apne aap decompress kar sake). Response shape: docs me detail nahi mila — unverified. Auth/role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota. Rate limit: 0.0167 requests per second, burst 15.
- Seller-ops use case: Taiyaar report ki asli file (CSV/XML/JSON) download karna — jaise settlement ya sales data.

## Uploads API (v2020-11-01)

### createUploadDestinationForResource
- Method + path: docs me detail nahi mila — unverified (reference page ka text fetch browser service ke rate limit ki wajah se poora nahi ho paya; path isliye guess karke nahi likha gaya hai)
- Kya karta hai: Ek upload destination banata hai — file upload karne ke liye zaroori jaankari aur us file ko programmatically access karne ka tareeka deta hai. Uploads API se upload ki hui files ko doosri SP-APIs se access kiya ja sakta hai, jaise A+ Content API aur Messaging API.
- Kaise kaam karta hai: Operation ka naam aur version (v2020-11-01) official docs ke Uploads API reference se verify hue hain. Response me `uploadDestinationId` (destination ka unique identifier), `url` (upload destination ka URL) aur `headers` (upload request me bhejne wale headers) hote hain — ye fields official docs ke reference snippet se mile hain, poora request body/params text fetch me verify nahi ho paya, isliye docs me detail nahi mila — unverified. Auth/role aur regions: docs me detail nahi mila — unverified. Pagination: lagu nahi hota (single destination create hota hai). Rate limit: 10 requests per second, burst 10 (official docs ke usage plan table se).
- Seller-ops use case: A+ Content ya buyer message ke liye image/file Amazon par upload karne ki jagah banana, taaki baad me wo file doosri API se use ho sake.

## Uncovered / unverified

- **Reports schedule operations (4) — NOT audited, count me shamil nahi:** `createReportSchedule`, `getReportSchedule`, `cancelReportSchedule`, `getReportSchedules`. Reason: inke reference pages kholte waqt browser text-fetch service ne 429 rate limit diya (upstream unavailable, 3 attempts ke baad bhi fail). Isliye inke method, path, params aur rate limits verify nahi ho paye — dobara try nahi kiya gaya. Inhe agle pass me alag se verify karna hoga; tab tak inke baare me kuch guess karke nahi likha gaya hai.
- **Uploads API ka method/path aur request params — partially unverified:** `createUploadDestinationForResource` ka reference page bhi usi browser 429 ki wajah se poora fetch nahi ho paya. Operation ka naam, version, purpose aur rate limit (10 requests per second, burst 10) official docs snippet se verify hue hain, lekin method/path aur request body unverified reh gaye hain.
- **createReport ka method/path/rate limit — partially unverified:** official reference page ka text fetch upari hisse se kata hua mila (sirf body fields dikhe). Body fields verify hue hain, method/path/rate unverified hain.
- **Sabhi operations ke response shapes — unverified:** reference pages ke response examples text fetch me "Loading…" dikhe, isliye koi bhi poora response JSON yahan copy nahi kiya gaya hai.
- **Roles aur regions — unverified:** Feeds/Reports/Uploads ke guide pages is pass me fetch nahi ho paye (browser rate limit ke baad aage ke fetches roke gaye). Isliye kaunsi SP-API role (jaise Product Listing, Finance, Reports) kis operation ke liye chahiye, aur NA/EU/FE me se kaunsa host India ke liye hai — ye dono unverified hain. Inhe guide pages se alag se verify karna hoga.
- **Feeds/Reports ke alag versions — none found in this pass:** Task me Feeds aur Reports ke liye v2021-06-30 diya gaya tha, aur reference pages me bhi yahi version dikha. Koi doosra version (jaise Feeds ka purana v2020-09-04) is section ke audited list me shamil nahi kiya gaya hai, kyunki task ne sirf v2021-06-30 manga tha.
- **Path parameter names (`feedId`, `reportId`) — partially unverified:** `getFeed`, `cancelFeed`, `getReport`, `cancelReport` pages me URL ke ant me sirf `/` dikha, parameter ka naam text fetch me nahi aaya. Path me `{feedId}`/`{reportId}` likha gaya hai jo URL pattern se banta hai, lekin parameter naam ki official confirmation text fetch me nahi mili — isliye har entry me ye note diya gaya hai.


---

# SP-API Endpoint Audit — Section 05: Finances, Finance Remittance, Seller Wallet, Sales

Source: official Amazon SP-API docs, https://developer-docs.amazon.com/sp-api — guide pages aur operation reference pages (text fetch) se padha gaya. Jahan text fetch me schema/param naam load nahi hua, wahan "docs me detail nahi mila — unverified" likha hai, guess nahi kiya gaya.
Note: Har call me standard SP-API auth lagta hai (Login with Amazon access token); neeche sirf wahi role requirement likhi hai jo guide page par us operation ke liye documented thi.

Endpoints audited: 22

- Finances API v0: listFinancialEventGroups, listFinancialEvents, listFinancialEventsByGroupId, listFinancialEventsByOrderId
- Finances API v2024-06-19: listTransactions, listBalances, listSummary
- Finance Remittance API v2026-03-17: getRemittanceHeaders, getRemittance
- Seller Wallet API v2024-03-01: listAccounts, getAccount, listAccountBalances, getTransferPreview, listAccountTransactions, createTransaction, getTransaction, listTransferSchedules, createTransferSchedule, updateTransferSchedule, getTransferSchedule, deleteScheduleTransaction
- Sales API v1: getOrderMetrics

---

## Finances API

Guide ke mutabiq is API se seller apne business se judi financial information le sakta hai — kisi order ya date range ke financial events, statement period close hone ka wait kiye bina. Availability: Sellers only. Finances v0 legacy hai, v2024-06-19 current version hai.

### Finances API v0

### listFinancialEventGroups
- Method + path: `GET /finances/v0/financialEventGroups`
- Kya karta hai: Diye gaye date range ke financial event groups return karta hai. Last 48 hours ke orders financial events me shamil na bhi ho sakte hain.
- Kaise kaam karta hai: Query params — `FinancialEventGroupStartedAfter` (groups is date-time par ya iske baad khule hon), `FinancialEventGroupStartedBefore` (is date-time se pehle khule hon), `MaxResultsPerPage` (1–100, default 10; response 10 MB ya max transactions se zyada ho to `InvalidInput`), `NextToken` (pagination — next page ke liye wahi arguments ke saath token bhejo, `nextToken` null hone tak repeat karo; empty pages bhi aa sakte hain). Date range 180 din se zyada ho to koi group return nahi hota. Dates ISO 8601 format me, request se 2 minute se zyada pehle ki honi chahiye. Roles: Finance and Accounting, plus EU me Account Information Service Provider (AISP). Regions: NA, EU, FE (jahan noted ho wahan exception). Rate limit: 0.5 requests/sec, burst 30. Response shape: docs me detail nahi mila — unverified (reference page par response schema load nahi hua).
- Seller-ops use case: Settlement/payment groups ki list nikaal kar yeh dekhna ki kaun se period ka paisa kis group me bandha hai.

### listFinancialEvents
- Method + path: `GET /finances/v0/financialEvents`
- Kya karta hai: Diye gaye date range ke financial events return karta hai. Last 48 hours ke orders shamil na bhi ho sakte hain; deferred events tab tak response me nahi dikhte jab tak release na ho jayein.
- Kaise kaam karta hai: Query params — `PostedAfter` (required jaisa documented; is date par ya iske baad posted events; ISO 8601, request se 2 minute se zyada pehle), `PostedBefore` (optional, default request se 2 minute pehle; `PostedAfter` se baad hona chahiye; iske saath `PostedAfter` bhi dena zaroori; range 180 din se zyada ho to response empty), `MaxResultsPerPage` (1–100, default 100; 10 MB/max transactions se zyada ho to `InvalidInput`), `NextToken` (pagination, wahi arguments ke saath). Roles: Finance and Accounting, plus EU me AISP, aur NA/FE me Amazon Fulfillment. Regions: NA, EU, FE (jahan noted ho wahan exception). Rate limit: 0.5 requests/sec, burst 30. Response shape: docs me detail nahi mila — unverified (reference page par response schema load nahi hua).
- Seller-ops use case: Kisi period ki saari sales, fees, refunds aur adjustments ki line-by-line reconciliation karna.

### listFinancialEventsByGroupId
- Method + path: `GET /finances/v0/financialEventGroups//financialEvents` (reference text-fetch me path-param ki jagah blank dikhi, isliye path isi roop me likha hai — path-param ka exact naam docs me detail nahi mila — unverified)
- Kya karta hai: Ek specific financial event group ke saare financial events return karta hai. Deferred events release hone tak nahi dikhte.
- Kaise kaam karta hai: Request flow — ek specific event group ko target karta hai (group ID path me jaati hai, exact param naam unverified); sirf pichhle 2 saal ka group data milta hai, isse zyada purana range maango to response empty hota hai. Query params (page size/token): docs me detail nahi mila — unverified (reference text-fetch me query-param section load nahi hua). Roles: Finance and Accounting, plus EU me AISP. Regions: NA, EU, FE (jahan noted ho wahan exception). Rate limit: 0.5 requests/sec, burst 30. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Ek settlement/payment group ke andar kaun kaun se events (sales, fees, refunds) hain, yeh detail me dekhna.

### listFinancialEventsByOrderId
- Method + path: `GET /finances/v0/orders//financialEvents` (reference text-fetch me path-param ki jagah blank dikhi, isliye path isi roop me likha hai — path-param ka exact naam docs me detail nahi mila — unverified)
- Kya karta hai: Ek specific order ke saare financial events return karta hai. Deferred events release hone tak nahi dikhte.
- Kaise kaam karta hai: Request flow — ek specific order ko target karta hai (order ID path me jaati hai, exact param naam unverified). Query params (page size/token): docs me detail nahi mila — unverified (reference text-fetch me query-param section load nahi hua). Roles: Finance and Accounting. Regions: NA, EU, FE. Rate limit: 0.5 requests/sec, burst 30. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi ek order par kitni sale, fee, refund ya adjustment lagi, yeh audit karna.

### Finances API v2024-06-19

### listTransactions
- Method + path: `GET /finances/2024-06-19/transactions`
- Kya karta hai: Diye gaye parameters ke transactions return karta hai — v0 ke financial events ka naya transaction-level roop. Last 48 hours ke orders shamil na bhi ho sakte hain.
- Kaise kaam karta hai: Query fields — `PostedAfter` (is date par ya iske baad posted events; ISO 8601, request se 2 minute se zyada pehle; related identifier na diya ho to yeh field required hai), `PostedBefore` (is date se pehle, `PostedAfter` se baad; range 180 din se zyada ho to response empty; default request se 2 minute pehle), `marketplaceId` (jis marketplace ke transactions chahiye; US store ke MFN orders ke liye marketplaceId mat do — guide/reference note), transaction `status` filter (`DEFERRED`, `RELEASED`, `DEFERRED_RELEASED`), `relatedIdentifier` naam + value (filter ke liye sirf `FINANCIAL_EVENT_GROUP_ID` aur `ORDER_ID` supported hain; baaki identifiers response me aa sakte hain par filter nahi ban sakte), `nextToken` pagination (same arguments ke saath, null hone tak; empty pages aa sakte hain). Roles: Finance and Accounting. Regions: NA, EU, FE. Rate limit: 0.5 requests/sec, burst 10. Response shape: docs me detail nahi mila — unverified (reference page par hi likha tha ki technical issue ki wajah se response display nahi ho raha).
- Seller-ops use case: Nayi transaction-level finance data se daily reconciliation aur settlement matching karna.

### listBalances
- Method + path: `GET /finances/2024-06-19/balances`
- Kya karta hai: Balance return karta hai — current balance ya kisi specific date ka past balance; sub-balances account type aur marketplace ke hisaab se listed hote hain.
- Kaise kaam karta hai: Query fields — marketplaces (na do to applicable saare marketplaces ke balances aa sakte hain), balance type (na do to saare types aa sakte hain; values: `AVAILABLE`, `RESERVED`, `TOTAL`, `DEFERRED`, `ACCOUNT_LEVEL_RESERVE`), account type, date (ISO 8601 date format; do to us date ka historical balance, na do to point-in-time balance), `nextToken` pagination (500 se zyada results hon to token milta hai, null hone tak repeat karo). Exact query-param naam: docs me detail nahi mila — unverified (reference text-fetch me param naam strip ho gaye the, sirf descriptions dikhi thi). Roles: Finance and Accounting. Regions: NA, EU, FE. Rate limit: 0.5 requests/sec, burst 10. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Abhi kitna paisa available, reserved ya deferred hai, yeh check karke cash-flow plan karna.

### listSummary
- Method + path: `GET /finances/2024-06-19/summary`
- Kya karta hai: Diye gaye time period ya settlement period ka financial summary return karta hai.
- Kaise kaam karta hai: Query fields — marketplaces (na do to applicable saare), account type, `relatedIdentifier` (ek hi possible value: `SETTLEMENT_ID`) + uski value, period start date (is date par ya iske baad ke transactions wale summaries; ISO 8601 date format), period end date (is date par ya isse pehle ke transactions wale summaries), `nextToken` pagination (null hone tak repeat karo). Exact query-param naam: docs me detail nahi mila — unverified (reference text-fetch me param naam strip ho gaye the). Roles: Finance and Accounting. Regions: NA, EU, FE. Rate limit: 0.5 requests/sec, burst 10. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi settlement period ka total summary (kitna aaya, kitna kata) ek jhalak me dekhna.

---

## Finance Remittance API

Guide ke mutabiq yeh API vendor payment remittance data deti hai — Amazon ne kya pay kiya ya deduct kiya, payment kin invoices ko cover karti hai, dates aur identifiers ke saath. Yeh wahi data hai jo Vendor Central me Payments > Remittance view me dikhta hai. Availability: Vendors only (sellers ke liye nahi). Current version: v2026-03-17, koi legacy version nahi.

### getRemittanceHeaders
- Method + path: `GET /finances/remittances/2026-03-17/remittances`
- Kya karta hai: Ek Amazon store aur date range ke liye payment summaries (header-level) ki paginated list return karta hai — cash-flow ka header view.
- Kaise kaam karta hai: Query params — `marketplaceId` (required; kaun sa Amazon store target hai), `startDate` (sabse pehli payment date; ISO 8601 date-time; default request se 30 din pehle; minimum 1 saal pehle tak), `endDate` (aakhri payment date; ISO 8601; default current date-time; `startDate` se `endDate` ka max range 90 din), `nextToken` (agle page ke liye pichhle response ka token). Response me har payment ki date, total paid amount, unique payment ID, payment number, payment method aur status hoti hai (guide ke mutabiq). Roles: Finance and Accounting. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified (reference page par usage plan section nahi dikha). Response ka poora schema: docs me detail nahi mila — unverified (schema load nahi hua).
- Seller-ops use case: Bank statement ko Amazon payments se match karna — kis date ko kitna payment aaya.

### getRemittance
- Method + path: `GET /finances/remittances/2026-03-17/remittances/{uniquePaymentId}`
- Kya karta hai: Ek specific payment ka remittance header aur invoice-level line items return karta hai — detail reconciliation ke liye.
- Kaise kaam karta hai: Path param — `uniquePaymentId` (required; payment ka unique identifier). Query params — `marketplaceId` (required), `nextTokenForLineItems` (line items ke agle page ke liye token). Line items me har invoice ka invoiced amount, paid amount, transaction type, liya gaya terms discount aur per-invoice net transferred amount hota hai (guide ke mutabiq). Roles: Finance and Accounting. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified (reference page par usage plan section nahi dikha). Response ka poora schema: docs me detail nahi mila — unverified.
- Seller-ops use case: Ek payment kin invoices se bana hai, yeh invoice-by-invoice milaan karke ERP me daalna.

---

## Seller Wallet API

Guide ke mutabiq is API se seller apne Seller Wallet account ki financial information le sakta hai — financial events, balances, transfer schedules, aur transactions schedule/initiate bhi kar sakta hai. Availability: Sellers only. Current version: v2024-03-01, koi legacy version nahi. Reference examples me host `sellingpartnerapi-eu.amazon.com` dikha tha; path neeche wahi hai.

### listAccounts
- Method + path: `GET /finances/transfers/wallet/2024-03-01/accounts`
- Kya karta hai: Seller ke Seller Wallet accounts ki list deta hai.
- Kaise kaam karta hai: Query param — `marketplaceId` (required). Uske baad har account ka `accountId` milta hai, jo baaki operations me kaam aata hai. Roles: Account Information Service Provider (AISP). Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified (reference page par usage plan section nahi dikha; docs ka Seller Wallet rate-limits page bhi moved/not-found tha). Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Apne saare Seller Wallet accounts aur unke IDs dekhna, aage ke calls ke liye.

### getAccount
- Method + path: `GET /finances/transfers/wallet/2024-03-01/accounts/{accountId}`
- Kya karta hai: Amazon account identifier se ek Seller Wallet bank account ki detail return karta hai.
- Kaise kaam karta hai: Path param — `accountId` (required; Seller Wallet account ki ID). Query param — `marketplaceId` (required). Dhyaan rahe: docs me isi naam ka ek alag Sellers API operation bhi hai (`GET /sellers/v1/account`) — Wallet wala yeh path hai, woh nahi. Roles: AISP. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi ek Wallet account ki detail khol kar dekhna.

### listAccountBalances
- Method + path: `GET /finances/transfers/wallet/2024-03-01/accounts/{accountId}/balance`
- Kya karta hai: Ek Seller Wallet bank account ka balance return karta hai.
- Kaise kaam karta hai: Path param — `accountId` (required). Query param — `marketplaceId` (required). Roles: AISP. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Wallet me abhi kitna balance pada hai, yeh check karna.

### getTransferPreview
- Method + path: `GET /finances/transfers/wallet/2024-03-01/transferPreview`
- Kya karta hai: Ek transaction par lagne wale potential fees ki list (preview) deta hai.
- Kaise kaam karta hai: Query params (sab required) — `sourceCountryCode` (ISO 3166), `sourceCurrencyCode` (ISO 4217), `destinationCountryCode` (ISO 3166), `destinationCurrencyCode` (ISO 4217), `baseAmount` (number; markup fees ke bina base transaction amount), `marketplaceId`. Roles: AISP. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Transfer karne se pehle fees aur rate ka estimate dekhna, taaki mehenga transfer na ho.

### listAccountTransactions
- Method + path: `GET /finances/transfers/wallet/2024-03-01/transactions`
- Kya karta hai: Ek Seller Wallet bank account ke transactions ki list return karta hai.
- Kaise kaam karta hai: Query params — `accountId` (required; Wallet account ki ID), `marketplaceId` (required), `nextPageToken` (pagination; 100 se zyada results hon to token milta hai, null hone tak same arguments ke saath repeat karo; empty pages aa sakte hain). Use-case guide ke mutabiq ek call me 100 tak transactions milte hain. Roles: AISP. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Wallet account ki transaction history dekhna aur kisi transaction ka ID nikaalna.

### createTransaction
- Method + path: `POST /finances/transfers/wallet/2024-03-01/transactions`
- Kya karta hai: Seller Wallet account se kisi customer-provided account tak transaction request banata hai (paisa bhejne ka write operation).
- Kaise kaam karta hai: Query me `marketplaceId` (description ke mutabiq). Body fields — `sourceAccountId` (required; jis Wallet account se paisa debit hoga), `destinationAccountId` (required; jahan paisa deposit hoga), `destinationTransactionInstrument` (required object; destination bank account ki detail), `transactionDescription` (description), `customerPaymentReference` (VAT payment ho to VAT identification number yahan — 140 characters tak, isme VAT-ID ke alawa sensitive info mat daalo), `payeeContactInformation` (object; jab `bankAccountOwnershipType` = `THIRD_PARTY` ho to required — payee verification/registration ke liye), `sourceAmount` (required object; currency + amount), `transferRateDetails` (object; fees aur FX rates), `requestTime` (required date-time). Roles: AISP ya Payment Initiation Service Provider (PISP) — kam se kam ek chahiye. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Wallet se apne bank account ya supplier ko paisa transfer initiate karna.

### getTransaction
- Method + path: `GET /finances/transfers/wallet/2024-03-01/transactions/{transactionId}`
- Kya karta hai: Amazon transaction identifier se ek transaction dhoondh kar uski detail deta hai.
- Kaise kaam karta hai: Path param — `transactionId` (required; Seller Wallet transaction ki ID). Query param — `marketplaceId` (required). Dhyaan rahe: docs me isi naam ka ek alag Vendor Transactions API operation bhi hai (`GET /vendor/transactions/v1/transactions/`) — Wallet wala yeh path hai, woh nahi. Roles: AISP. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi transfer ka current status aur detail check karna.

### listTransferSchedules
- Method + path: `GET /finances/transfers/wallet/2024-03-01/transferSchedules`
- Kya karta hai: Ek Seller Wallet bank account ke transfer schedules return karta hai.
- Kaise kaam karta hai: Query params — `accountId` (required), `marketplaceId` (required), `nextPageToken` (pagination; page size se zyada results hon to token milta hai, null hone tak same arguments ke saath repeat karo; empty pages aa sakte hain). Roles: AISP. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Kaun kaun se automatic/recurring transfers schedule par lage hain, yeh dekhna.

### createTransferSchedule
- Method + path: `POST /finances/transfers/wallet/2024-03-01/transferSchedules`
- Kya karta hai: Seller Wallet account se kisi customer-provided account tak scheduled transfer request banata hai.
- Kaise kaam karta hai: Query me `marketplaceId`. Body fields — `sourceAccountId` (required), `sourceCurrencyCode` (required, ISO 4217), `destinationAccountId` (required), `destinationTransactionInstrument` (required object), `transactionType` (required enum: `CREDIT` = Wallet account me paisa jama, `DEBIT` = Wallet account se paisa nikalna), `transferScheduleInformation` (required object; schedule transfer ki mandatory jaankari), `paymentPreference` (required object; kis payment preference me transfer schedule hai), `transferScheduleStatus` (enum: `ENABLED`, `DISABLED`, `EXPIRED`, `DELETED`). Roles: AISP ya PISP — kam se kam ek chahiye. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Supplier ko har mahine automatic payment schedule karna.

### updateTransferSchedule
- Method + path: `PUT /finances/transfers/wallet/2024-03-01/transferSchedules`
- Kya karta hai: Transfer schedule ki jaankari update karta hai aur updated scheduled transfer ka transfer return karta hai.
- Kaise kaam karta hai: Query me `marketplaceId`. Body fields — `transferScheduleId` (required; Amazon ka diya hua scheduled transfer ka unique identifier), `transactionType` (required enum: `CREDIT`/`DEBIT`), `transactionSourceAccount` (object; transaction me involved bank account ki detail), `transactionDestinationAccount` (required object), `transferScheduleStatus` (required enum: `ENABLED`/`DISABLED`/`EXPIRED`/`DELETED`), `transferScheduleInformation` (required object), `paymentPreference` (object), `transferScheduleFailures` (required array of objects; transfer schedule failures ki list). Roles: AISP ya PISP — kam se kam ek chahiye. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Pehle se lage transfer schedule ki timing, status ya destination badalna.

### getTransferSchedule
- Method + path: `GET /finances/transfers/wallet/2024-03-01/transferSchedules/{transferScheduleId}`
- Kya karta hai: Ek specific Seller Wallet account transfer schedule dhoondh kar deta hai.
- Kaise kaam karta hai: Path param — `transferScheduleId` (required; transfer schedule ki ID). Query param — `marketplaceId` (required). Roles: AISP. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Ek schedule ki poori detail (status, frequency, destination) check karna.

### deleteScheduleTransaction
- Method + path: `DELETE /finances/transfers/wallet/2024-03-01/transferSchedules/{transferScheduleId}`
- Kya karta hai: Seller Wallet account se kisi customer-provided account tak schedule ki gayi transaction request ko delete karta hai.
- Kaise kaam karta hai: Path param — `transferScheduleId` (required; scheduled transfer ka unique reference ID). Query param — `marketplaceId` (required). Note: operation ka naam `deleteScheduleTransaction` hai, `deleteTransferSchedule` nahi — guide me yahi naam documented hai. Roles: AISP ya PISP — kam se kam ek chahiye. Regions: NA, EU, FE. Rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Galat ya ab zaroori na raha automatic transfer schedule hataana.

---

## Sales API

Guide ke mutabiq is API se sales performance ki jaankari milti hai — ek period ke aggregated order metrics, granularity aur buyer type ke hisaab se toote hue. Availability: Sellers only. Current version: v1, koi legacy version nahi.

### getOrderMetrics
- Method + path: `GET /sales/v1/orderMetrics`
- Kya karta hai: Diye gaye interval ke aggregated order metrics return karta hai, granularity ke hisaab se toote hue, diye gaye buyer type ke liye.
- Kaise kaam karta hai: Query params — `marketplaceIds` (required; jis marketplace me order place hua; sirf ek marketplace specify kar sakte ho; example US marketplace: ATVPDKIKX0DER), `interval` (required; do dates jo do hyphens se judi hon — pehli inclusive, doosri exclusive; ISO 8601 absolute time, Z ya offset notation; example: `2018-09-01T00:00:00-07:00--2018-09-04T00:00:00-07:00`), `granularity` (required; `Hour`, `Day`, `Week`, `Month`, `Year`, `Total` — `Hour` tabhi successful jab interval 30 din se kam/ barabar ho, baaki granularities ke liye interval 2 saal se kam/ barabar hona chahiye; `Total` poore interval ka aggregate deta hai; interval granularity se align na ho to head/tail me partial data aa sakta hai), `granularityTimeZone` (optional; IANA time zone jo day boundary tay karta hai; `Hour` se badi granularity par required; interval ke offset se match karna chahiye), `buyerType` (optional; `B2B`, `B2C`, `All` — default `All`), `fulfillmentNetwork` (optional; `MFN` ya `AFN`; na do to dono), `firstDayOfWeek` (optional; `granularity=Week` par week kis din se shuru — `Monday` default ya `Sunday`), `asin` (optional; ek ASIN par filter — ASIN aur SKU dono ek saath dena error hai), `sku` (optional; ek SKU par filter), `amazonProgram` (optional; example `AmazonHaul` sirf us program ke metrics ke liye). Response me granularity-wise metrics hote hain (jaise interval, unitCount, orderItemCount, orderCount, averageUnitPrice, totalSales). Roles: guide par lambi role list hai — bina region note ke `Inventory and Order Tracking` aur `Product Listing` listed hain, baaki roles (Amazon Fulfillment, Buyer Communication, Buyer Solicitation, Finance and Accounting, Pricing, Professional Services (Restricted), Selling Partner Insights, Direct to Consumer Shipping (Restricted), Tax Invoicing (Restricted), Tax Remittance (Restricted)) FE only noted hain; use-case tutorial me `Pricing` role bataya gaya hai. Regions: NA, EU, FE (jahan noted ho wahan exception). Rate limit: 0.5 requests/sec, burst 15. Pagination: is operation me pagination ka zikr nahi mila — docs me detail nahi mila — unverified.
- Seller-ops use case: Din/hafta/mahina ke hisaab se sales trend dekhna — kitne orders, kitni units, kitni total sale hui.

---

## Uncovered / unverified

- Response schemas (poora field-by-field shape): zyada tar reference pages par response example/schema text-fetch me load nahi hua ("Loading…"), isliye har entry me response shape ko unverified likha hai — sirf wahi response detail likhi hai jo guide ya model example se mili (Sales ke metrics fields, Remittance ke header/line fields).
- Seller Wallet API ke saare 12 operations ka rate limit: reference pages par usage-plan section nahi dikha, aur docs ka Seller Wallet rate-limits page moved/not-found mila — isliye sab unverified hai.
- Finance Remittance ke dono operations ka rate limit: reference pages par usage-plan section nahi dikha — unverified.
- Finances v0 ke `listFinancialEventsByGroupId` aur `listFinancialEventsByOrderId` ke query params aur path-param ke exact naam: reference text-fetch me yeh sections blank/load nahi hue — path ko fetched roop me (`//` ke saath) rakha hai, guess nahi kiya.
- Finances v2024-06-19 ke `listBalances` aur `listSummary` ke exact query-param naam: text-fetch me param naam strip ho gaye the, sirf descriptions mili thi — isliye field descriptions likhi hain, naam unverified rakhe hain.
- Sales `getOrderMetrics` ka reference page text-fetch rate-limit (429) ki wajah se seedha nahi khul paya; is operation ka path, params, rate limit aur response example official guide se linked official Amazon model (`amzn/selling-partner-api-models`, sales.json) se verify karke likha hai — yeh model guide page par "Model" link ke roop me listed hai.
- Sellers API ka `getAccount` (`GET /sellers/v1/account`) aur Vendor Transactions ka `getTransaction` (`GET /vendor/transactions/v1/transactions/`) is audit ka hissa NAHI hain — yeh sirf isliye note kiya hai taaki Wallet ke `getAccount`/`getTransaction` se confuse na hon; inhe endpoint count me nahi gina gaya.
- Kisi bhi operation ke liye sandbox behaviour, error codes ki poori list, aur auth ke alawa koi extra header requirement docs ke in pages se verify nahi hui — unverified.


---

# 06 — FBA APIs (Inventory, Inbound v0 + v2024-03-20, Inbound Eligibility, Small and Light)

Endpoints audited: 69

Source: official Amazon SP-API docs, https://developer-docs.amazon.com/sp-api (reference pages under /sp-api/reference/<operation-slug>, 23 Oct 2026 ko check kiye gaye). Har entry me method + path wahi likha hai jo reference page ya docs se linked API model me mila hai. Jahan detail reference page par nahi mili, wahan "docs me detail nahi mila — unverified" likha hai — koi endpoint, parameter ya limit invent nahi kiya gaya hai.

Verification note (important):
- FBA Inventory v1, FBA Inbound Eligibility v1 aur FBA Inbound v2024-03-20 ke core operations official reference pages par live mile aur unke method, path, description aur rate limit wahi se liye gaye hain.
- FBA Inbound v0 ke individual official reference pages 23 Oct 2026 ko "Page Not Found" de rahe the (v0 deprecated/retired hai) aur FBA Small and Light v1 ke official reference pages bhi usi tarah nahi khule. In dono ke operation naam, method, path aur rate limit published v0/v1 API model se liye gaye hain — isliye inhe legacy/retired samajh kar use karein, live official page se dobara verify kiye bina production me mat daalein.
- v2024-03-20 ke jin operations ke official page khud khole gaye (listInboundPlans, createInboundPlan, getInboundPlan, cancelInboundPlan, listInboundPlanItems, listInboundPlanBoxes, listInboundPlanPallets, generatePackingOptions, listPackingOptions, confirmPackingOption, generatePlacementOptions, listPlacementOptions, confirmPlacementOption, listPrepDetails, setPrepDetails, generateTransportationOptions, confirmTransportationOptions, listTransportationOptions, listShipmentBoxes, listShipmentItems, getShipment, setPackingInformation, updateShipmentSourceAddress, generateSelfShipAppointmentSlots) unke method/path official page se confirmed hain. Baaki v2024 operations ke method/path docs se linked API model ke mutabiq hain; unke rate limit jahan official page par nahi dikhe, wahan unverified likha hai.
- Har operation ke liye required SP-API role aur region: individual reference pages par role/region detail nahi mili — isliye har entry me "docs me detail nahi mila — unverified" likha hai. Reference pages par NA host (sellingpartnerapi-na.amazon.com) dikhta hai; EU/FE host ke baare me yahan koi daava nahi kiya gaya hai.
- Path me `{inboundPlanId}`, `{shipmentId}` jaise placeholders docs ke curl examples wale naam hain. Official text fetch me kabhi-kabhi placeholder blank dikhta tha (double slash), isliye naam curl/model se liye gaye hain.

Poori list (69 operations):
- FBA Inventory API v1 (1): getInventorySummaries
- FBA Inbound API v0 (17): getInboundGuidance, createInboundShipmentPlan, updateInboundShipment, createInboundShipment, getPreorderInfo, confirmPreorder, getPrepInstructions, getTransportDetails, putTransportDetails, voidTransport, estimateTransport, confirmTransport, getLabels, getBillOfLading, getShipments, getShipmentItemsByShipmentId, getShipmentItems
- FBA Inbound API v2024-03-20 (45): listInboundPlans, createInboundPlan, getInboundPlan, cancelInboundPlan, listInboundPlanItems, listInboundPlanBoxes, listInboundPlanPallets, generatePackingOptions, listPackingOptions, confirmPackingOption, setPackingInformation, listPackingGroupBoxes, listPackingGroupItems, generatePlacementOptions, listPlacementOptions, confirmPlacementOption, listPrepDetails, setPrepDetails, listItemComplianceDetails, updateItemComplianceDetails, getInboundOperationStatus, createMarketplaceItemLabels, getShipment, listShipmentBoxes, listShipmentItems, listShipmentPallets, updateShipmentName, updateShipmentSourceAddress, updateShipmentTrackingDetails, generateTransportationOptions, listTransportationOptions, confirmTransportationOptions, generateDeliveryWindowOptions, listDeliveryWindowOptions, confirmDeliveryWindowOptions, generateShipmentContentUpdatePreviews, listShipmentContentUpdatePreviews, getShipmentContentUpdatePreview, confirmShipmentContentUpdatePreview, updateInboundPlanName, generateSelfShipAppointmentSlots, getSelfShipAppointmentSlots, scheduleSelfShipAppointment, cancelSelfShipAppointment, getDeliveryChallanDocument
- FBA Inbound Eligibility API v1 (1): getItemEligibilityPreview
- FBA Small and Light API v1 (5): getSmallAndLightEnrollmentBySellerSKU, putSmallAndLightEnrollmentBySellerSKU, deleteSmallAndLightEnrollmentBySellerSKU, getSmallAndLightEligibilityBySellerSKU, getSmallAndLightFeePreview

---

## FBA Inventory API v1

### getInventorySummaries
- Method + path: `GET /fba/inventory/v1/summaries`
- Kya karta hai: Amazon fulfillment network me seller ke inventory ka summary deta hai — kaunsa SKU, kitna fulfillable, kitna reserved, kitna inbound me hai.
- Kaise kaam karta hai: Query params — `marketplaceIds` (required), `granularityType`, `granularityId`, `details` (true par extra detail/quantities milti hain), `startDateTime` (ISO8601; is date ke baad change hui summaries milti hain, aur ye date call se 18 mahine se zyada purani nahi ho sakti; inboundWorking/Shipped/Receiving quantity ke changes isse detect nahi hote), `sellerSkus` (max 50 SKUs), `sellerSku` (single SKU), `nextToken` (pagination; token banne ke 30 second baad expire ho jata hai). Flow: teeno (startDateTime, sellerSkus, sellerSku) na do to saari available summaries milti hain; startDateTime di to sirf uske baad changed summaries (sellerSkus/sellerSku ignore); sellerSkus di to sirf wahi SKUs. Response me inventorySummaries list milti hai. Rate limit: 2 requests/sec, burst 2. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Daily stock check, reorder planning aur out-of-stock se bachne ke liye FBA stock level dekhna.

---

## FBA Inbound Eligibility API v1

### getItemEligibilityPreview
- Method + path: `GET /fba/inbound/v1/eligibility/itemPreview`
- Kya karta hai: Item bhejne se pehle uska eligibility preview deta hai — ki wo item us marketplace me inbound ke liye eligible hai ya nahi, aur manufacturer barcode (commingling) ke liye eligible hai ya nahi.
- Kaise kaam karta hai: Query params — `asin` (item ka ASIN), `program` (INBOUND ya COMMINGLING), `marketplaceId` (sirf tab required jab program=INBOUND ho). Response me us item ka eligibility preview milta hai; response ke andar ke exact fields docs ke text fetch me poori tarah nahi mile — docs me detail nahi mila — unverified. Rate limit: 1 request/sec, burst 1. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Naya item FBA ko bhejne se pehle check karna ki Amazon use accept karega ya nahi, taaki return/reject ka kharcha bache.

---

## FBA Small and Light API v1

Note: Is API ke official reference pages 23 Oct 2026 ko nahi khule; neeche di gayi details published v1 model se hain. Small and Light program chhote, halki, kam keemat wali FBA items ke liye sasta fulfillment deta hai.

### getSmallAndLightEnrollmentBySellerSKU
- Method + path: `GET /fba/smallAndLight/v1/enrollments/{sellerSKU}`
- Kya karta hai: Batata hai ki di gayi seller SKU us marketplace me Small and Light program me enrolled hai ya nahi.
- Kaise kaam karta hai: Path param `sellerSKU` (required); query param `marketplaceIds` (required, sirf ek marketplace allowed). Response: SmallAndLightEnrollment — marketplaceId, sellerSKU aur status (ENROLLED / NOT_ENROLLED). Rate limit: 2 requests/sec, burst 10. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi SKU ka enrollment status turant check karna.

### putSmallAndLightEnrollmentBySellerSKU
- Method + path: `PUT /fba/smallAndLight/v1/enrollments/{sellerSKU}`
- Kya karta hai: Di gayi seller SKU ko Small and Light program me enroll karta hai.
- Kaise kaam karta hai: Path param `sellerSKU` (required); query param `marketplaceIds` (required, sirf ek marketplace). Agar item eligible nahi hai to ineligibility reasons return hote hain. Response: SmallAndLightEnrollment. Rate limit: 2 requests/sec, burst 5. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Eligible chhote items ko saste fulfillment program me daalna taaki per-order fee kam ho.

### deleteSmallAndLightEnrollmentBySellerSKU
- Method + path: `DELETE /fba/smallAndLight/v1/enrollments/{sellerSKU}`
- Kya karta hai: Di gayi seller SKU ko Small and Light program se hata deta hai.
- Kaise kaam karta hai: Path param `sellerSKU` (required); query param `marketplaceIds` (required, sirf ek marketplace). Agar item disenrollment ke liye eligible nahi hai to reasons return hote hain. Response: 204 No Content. Rate limit: 2 requests/sec, burst 5. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Jab item program ke layak na rahe ya standard FBA par wapas jana ho, tab enrollment hatana.

### getSmallAndLightEligibilityBySellerSKU
- Method + path: `GET /fba/smallAndLight/v1/eligibilities/{sellerSKU}`
- Kya karta hai: Batata hai ki di gayi seller SKU Small and Light program ke liye eligible hai ya nahi, aur nahi hai to kyun nahi.
- Kaise kaam karta hai: Path param `sellerSKU` (required); query param `marketplaceIds` (required, sirf ek marketplace). Response: SmallAndLightEligibility — status ELIGIBLE / NOT_ELIGIBLE, aur not eligible hone par reasons. Rate limit: 2 requests/sec, burst 10. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Enroll karne se pehle eligibility check karna, taaki fail enrollment par time waste na ho.

### getSmallAndLightFeePreview
- Method + path: `POST /fba/smallAndLight/v1/feePreviews`
- Kya karta hai: Enrolled items bechne par lagne wale Small and Light program fees ka estimate deta hai.
- Kaise kaam karta hai: Body (required) — `marketplaceId` aur `items` list (max 25 items; har item me `asin` aur `price` required). Response me fee estimates usi order me milte hain jis order me items bheje gaye the; duplicate ASIN/price combination hata diye jate hain. Rate limit: 1 request/sec, burst 3. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Enroll karne se pehle margin calculate karna — fee kitni lagegi, profit bachega ya nahi.

---
## FBA Inbound API v0 (legacy — deprecated/retired)

Note: v0 ke official reference pages 23 Oct 2026 ko "Page Not Found" de rahe the. Neeche di gayi details published v0 model se hain. Naya kaam v2024-03-20 par karein; v0 ko sirf purane integration samajhne ke liye rakha gaya hai. v0 ke sabhi operations ka default usage plan (jahan dikha) 2 requests/sec, burst 30 hai.

### getInboundGuidance
- Method + path: `GET /fba/inbound/v0/itemsGuidance`
- Kya karta hai: Batata hai ki Amazon kisi item ko us marketplace me bhejne ki salah deta hai ya nahi, aur na bhejne ki salah ho to wajah bhi deta hai (seller phir bhi apni marzi se bhej sakta hai).
- Kaise kaam karta hai: Query params — `MarketplaceId` (required), `SellerSKUList` (optional, max 50; variation parent ASIN wali SKU par error), `ASINList` (optional, max 50). Response me guidance aur invalid SKU/ASIN lists milti hain. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Item bhejne se pehle Amazon ki recommendation check karna.

### createInboundShipmentPlan
- Method + path: `POST /fba/inbound/v0/plans`
- Kya karta hai: Items ke set ke liye ek ya zyada inbound shipment plans banata hai — Amazon batata hai ki kaunsa maal kis fulfillment center (FC) bhejna hai, taaki inventory customer ke kareeb optimally placed ho.
- Kaise kaam karta hai: Body (required) — `InboundShipmentPlanRequestItems` (SKU + quantity), `LabelPrepPreference` (SELLER_LABEL / AMAZON_LABEL_ONLY / AMAZON_LABEL_PREFERRED), `ShipFromAddress` (required), `ShipToCountryCode` (optional; ShipToCountrySubdivisionCode ke saath dono dena error hai). Response me har plan ke liye ShipmentId, DestinationFulfillmentCenterId, ShipToAddress, LabelPrepType aur Items milte hain. Multiple plans isliye ban sakte hain kyunki alag FC ya alag processing (label wale vs stickerless/commingled) chahiye ho. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: FBA shipment ki planning — kaunsa maal kahan bhejna hai, ye decide karna.

### updateInboundShipment
- Method + path: `PUT /fba/inbound/v0/shipments/{shipmentId}`
- Kya karta hai: Pehle se bani inbound shipment ke items update karta hai ya items hata deta hai.
- Kaise kaam karta hai: Path param `shipmentId` (required, createInboundShipmentPlan se mila hua); body (required) InboundShipmentRequest. Dhyan rahe: naye items add karna supported nahi hai — sirf maujooda items ki quantity/status badli ja sakti hai. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Shipment bhejne se pehle quantity ya item details me sudhaar karna.

### createInboundShipment
- Method + path: `POST /fba/inbound/v0/shipments/{shipmentId}`
- Kya karta hai: Shipment plan se mile shipmentId ke basis par asli inbound shipment banata hai.
- Kaise kaam karta hai: Path param `shipmentId` (required, plan se mila hua); body (required) InboundShipmentRequest (shipment details + items). Response me bani hui shipment ki jaankari milti hai. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Plan approve hone ke baad shipment ko final banana, jiske baad transport/labels ka kaam shuru hota hai.

### getPreorderInfo
- Method + path: `GET /fba/inbound/v0/shipments/{shipmentId}/preorder`
- Kya karta hai: Pre-order wali shipment ko confirm karne se pehle zaroori dates aur jaankari deta hai.
- Kaise kaam karta hai: Path param `shipmentId` (required); query param `MarketplaceId` (required). Response me ShipmentContainsPreorderableItems, ShipmentConfirmedForPreorder, NeedByDate (YYYY-MM-DD; is date tak maal FC pahunchna chahiye warna pre-order promise tootega) aur ConfirmedFulfillableDate milte hain. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Pre-order item ki shipment kab tak pahunchani hai, ye jaan kar delivery promise bachana.

### confirmPreorder
- Method + path: `PUT /fba/inbound/v0/shipments/{shipmentId}/preorder/confirm`
- Kya karta hai: Shipment ko pre-order ke liye confirm karta hai, taaki pre-order Buy Box dikhe.
- Kaise kaam karta hai: Path param `shipmentId` (required); query params `NeedByDate` (required, YYYY-MM-DD, getPreorderInfo se mili hui) aur `MarketplaceId` (required). Isse pehle getPreorderInfo call karna zaroori hai. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Release se pehle pre-order sales kholna.

### getPrepInstructions
- Method + path: `GET /fba/inbound/v0/prepInstructions`
- Kya karta hai: Items ko Amazon FC bhejne ke liye labeling aur preparation instructions deta hai (polybagging, labeling, taping waghera, aur kaun karega — seller ya Amazon).
- Kaise kaam karta hai: Query params — `ShipToCountryCode` (required, kyunki country ke hisaab se rules badalte hain), `SellerSKUList` (optional, max 50), `ASINList` (optional, max 50). Response me SKUPrepInstructionsList, ASINPrepInstructionsList, InvalidSKUList aur InvalidASINList milte hain. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Packing/prep se pehle jaan lena ki har item par kya label/prep chahiye, taaki FC par reject ya extra fee na lage.

### getTransportDetails
- Method + path: `GET /fba/inbound/v0/shipments/{shipmentId}/transport`
- Kya karta hai: Kisi inbound shipment ki current transportation jaankari deta hai — partnered carrier estimate, status, void deadline waghera.
- Kaise kaam karta hai: Path param `shipmentId` (required). Response me transport status aur (partnered shipment ke liye) estimate aur VoidDeadline milta hai. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Partnered carrier ka shipping estimate aur status dekhna, confirm karne se pehle.

### putTransportDetails
- Method + path: `PUT /fba/inbound/v0/shipments/{shipmentId}/transport`
- Kya karta hai: Amazon ko shipment ki transportation jaankari deta hai (partnered ya non-partnered, shipment type SP/LTL waghera).
- Kaise kaam karta hai: Path param `shipmentId` (required); body (required) PutTransportDetailsRequest. Iske baad hi estimateTransport call kiya ja sakta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Carrier aur shipment type batana, taaki Amazon estimate bana sake.

### voidTransport
- Method + path: `POST /fba/inbound/v0/shipments/{shipmentId}/transport/void`
- Kya karta hai: Pehle confirm ki gayi Amazon-partnered transport request ko cancel karta hai.
- Kaise kaam karta hai: Path param `shipmentId` (required). Sirf VoidDeadline se pehle kaam karta hai — Small Parcel ke liye confirm ke 24 ghante tak, LTL/FTL ke liye 1 ghante tak; deadline ke baad account se shipping cost charge ho jati hai. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Galat carrier/estimate confirm ho gaya ho to time par cancel karke charge bachana.

### estimateTransport
- Method + path: `POST /fba/inbound/v0/shipments/{shipmentId}/transport/estimate`
- Kya karta hai: Amazon-partnered carrier se shipment ki shipping cost ka estimate banane ki process shuru karta hai.
- Kaise kaam karta hai: Path param `shipmentId` (required). Isse pehle putTransportDetails call karna zaroori hai. Estimate banne ke baad getTransportDetails se dekha jata hai. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Partnered carrier ka kharcha jaan kar confirm/void ka faisla karna.

### confirmTransport
- Method + path: `POST /fba/inbound/v0/shipments/{shipmentId}/transport/confirm`
- Kya karta hai: Seller Amazon-partnered shipping estimate ko accept karta hai, account se shipping cost charge karne ki permission deta hai, aur partnered carrier se shipment bhejne ki request karta hai.
- Kaise kaam karta hai: Path param `shipmentId` (required). Isse pehle getTransportDetails se estimate dekh lena chahiye. Confirm ke baad void sirf deadline tak possible hai (SP 24 ghante, LTL/FTL 1 ghanta). Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Partnered carrier booking final karna.

### getLabels
- Method + path: `GET /fba/inbound/v0/shipments/{shipmentId}/labels`
- Kya karta hai: Shipment ke packages/pallets ke labels deta hai, taaki FC par shipment jaldi aur sahi tareeke se process ho.
- Kaise kaam karta hai: Path param `shipmentId` (required); query params — `PageType` (required), `LabelType` (required), `NumberOfPackages` (optional), `PackageLabelsToPrint` (optional, max 999; FBA Inbound Shipment Carton Information Feed se diye gaye CartonId se match hona chahiye warna IncorrectPackageIdentifier error), `NumberOfPallets` (optional; har pallet ke liye 4 identical labels), `PageSize` (optional, max 1000; Non-Partnered LTL ke liye required), `PageStartIndex` (optional; Non-Partnered LTL ke liye required). Response me label download URL milta hai (sirf 15 second valid). Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Box/pallet labels print karke shipment par lagana.

### getBillOfLading
- Method + path: `GET /fba/inbound/v0/shipments/{shipmentId}/billOfLading`
- Kya karta hai: Amazon-partnered LTL/FTL shipment ke liye bill of lading (PDF document data) deta hai.
- Kaise kaam karta hai: Path param `shipmentId` (required). Response me bill of lading download URL milta hai (sirf 15 second valid). Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Truck/freight shipment ke liye zaroori transport document print karna.

### getShipments
- Method + path: `GET /fba/inbound/v0/shipments`
- Kya karta hai: Criteria ke hisaab se inbound shipments ki list deta hai.
- Kaise kaam karta hai: Query params — `MarketplaceId` (required), `QueryType` (required: status/ID se, date range se, ya NextToken se), `ShipmentStatusList` (optional), `ShipmentIdList` (optional; dono diye to dono se match hone wali shipments milti hain), `LastUpdatedAfter` / `LastUpdatedBefore` (optional, date range), `NextToken` (optional, agle page ke liye). Response me ShipmentData list aur NextToken milta hai. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Saari inbound shipments ka status ek jagah dekhna aur tracking karna.

### getShipmentItemsByShipmentId
- Method + path: `GET /fba/inbound/v0/shipments/{shipmentId}/items`
- Kya karta hai: Kisi ek inbound shipment ke andar ke items ki list deta hai.
- Kaise kaam karta hai: Path param `shipmentId` (required); query param `MarketplaceId` (optional). Response me ItemData — har item ka SellerSKU, FulfillmentNetworkSKU, QuantityShipped, QuantityReceived, PrepDetailsList waghera — milta hai. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi shipment me kya bheja aur FC ne kitna receive kiya, ye milaan karna.

### getShipmentItems
- Method + path: `GET /fba/inbound/v0/shipmentItems`
- Kya karta hai: Ya to kisi ek shipment ke items deta hai, ya kisi time frame me update huye items ki list deta hai.
- Kaise kaam karta hai: Query params — `MarketplaceId` (required), `QueryType` (required), `LastUpdatedAfter` / `LastUpdatedBefore` (optional), `NextToken` (optional, pagination). Response me ItemData list aur NextToken milta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Haal me update hui shipments ke items ka bulk sync karna (reconciliation ke liye).

---
## FBA Inbound API v2024-03-20 (current)

Workflow samajh: pehle createInboundPlan → (zaroorat ho to setPackingInformation / listPrepDetails / setPrepDetails) → generatePackingOptions → listPackingOptions → confirmPackingOption → generatePlacementOptions → listPlacementOptions → confirmPlacementOption (is se shipments bante hain) → generateTransportationOptions → listTransportationOptions → confirmTransportationOptions → labels (createMarketplaceItemLabels) → shipment tracking update. Kai operations asynchronous hain — response me `operationId` milta hai, jiska status getInboundOperationStatus se check hota hai. Base path: `/inbound/fba/2024-03-20`. Rate limit jahan official page par dikha, wahi likha hai; baaki par unverified.

### listInboundPlans
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans`
- Kya karta hai: Inbound plans ki list deta hai, har plan ki sirf minimal jaankari ke saath.
- Kaise kaam karta hai: Query params — `pageSize`, `paginationToken` (pagination; response ke `pagination` object se agla token milta hai), `status` (plan status se filter), `sortBy`, `sortOrder`. Response me plans ki list + pagination milti hai. Rate limit: 2 requests/sec, burst 6. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Apne saare chal rahe/khatam inbound plans ek jagah dekhna.

### createInboundPlan
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans`
- Kya karta hai: Naya inbound plan banata hai — isme wo sab kuch hota hai jo Amazon FC ko shipment bhejne ke liye chahiye.
- Kaise kaam karta hai: Body (required) — `destinationMarketplaces` (required, abhi sirf 1 marketplace allowed), `items` (required, 1 se 2000 items tak; har item me `msku`, `quantity`, `labelOwner` — AMAZON/SELLER/NONE, US marketplace me AMAZON allowed nahi — `prepOwner` — AMAZON/SELLER/NONE — `expiration` (YYYY-MM-DD; same MSKU alag expiration ke saath ek box me nahi ja sakta), `manufacturingLotCode`), `sourceAddress` (required, bhejne wali jagah ka address), `name` (optional, 1–40 characters; na di to default naam milta hai). Response me plan ki jaankari milti hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Send to Amazon workflow shuru karna — kya bhejna hai, kahan se bhejna hai, ye plan banana.

### getInboundPlan
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}`
- Kya karta hai: Kisi ek inbound plan ki top-level jaankari deta hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required, 38 characters ka identifier). Response me plan ka status, naam, source address, items ka summary waghera milta hai; andar ke exact fields docs ke text fetch me poori tarah nahi mile — docs me detail nahi mila — unverified. Rate limit: 2 requests/sec, burst 6. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi plan ki current halat dekhna.

### cancelInboundPlan
- Method + path: `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/cancellation`
- Kya karta hai: Inbound plan ko cancel karta hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required). Dhyan rahe: void window ke bahar cancel karne par charges lag sakte hain — Amazon Partnered Carriers ke liye window SPD me 24 ghante aur LTL me 1 ghanta hai. Rate limit: 2 requests/sec, burst 2. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Galat ya ab na chahiye wale plan ko time par cancel karke charge bachana.

### updateInboundPlanName
- Method + path: `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/name`
- Kya karta hai: Pehle se bane inbound plan ka naam badalta hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); body me naya naam. Response ke exact fields docs me detail nahi mila — unverified. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Plans ko pehchanne layak naam dena (jaise supplier ya date ke hisaab se).

### listInboundPlanItems
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/items`
- Kya karta hai: Inbound plan ke andar ke item packages ki paginated list deta hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); query params `pageSize`, `paginationToken`. Rate limit: 2 requests/sec, burst 6. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Plan me kaunse SKUs aur kitni quantity hai, ye verify karna.

### listInboundPlanBoxes
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/boxes`
- Kya karta hai: Inbound plan ke box packages ki paginated list deta hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); query params `pageSize`, `paginationToken`. Rate limit: 2 requests/sec, burst 6. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Plan ke boxes, unke dimensions/weight aur andar ke items dekhna.

### listInboundPlanPallets
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/pallets`
- Kya karta hai: Inbound plan ke pallet packages ki paginated list deta hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); query params `pageSize`, `paginationToken`. Plan me pallets tabhi hote hain jab LTL carrier shipment ki details di gayi hon. Response me har pallet ka packageId, dimensions, weight, quantity aur stackability milta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: LTL/freight shipment ke pallets ki jaankari dekhna.

### generatePackingOptions
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingOptions`
- Kya karta hai: Inbound plan ke liye available packing options banata hai (boxes vs individual units, kaunsa SKU kis box me).
- Kaise kaam karta hai: Path param `inboundPlanId` (required). Asynchronous hai — response me `operationId` milta hai; status getInboundOperationStatus se check hota hai. Uske baad listPackingOptions se options dekhe jate hain. Rate limit: 2 requests/sec, burst 2. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Amazon se optimized packing suggestion lena, khud guess karke galat packing se bachna.

### listPackingOptions
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingOptions`
- Kya karta hai: Plan ke saare packing options ki list deta hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); query params `pageSize`, `paginationToken`. Options tabhi dikhte hain jab pehle generatePackingOptions call ho chuka ho. Rate limit: 2 requests/sec, burst 6. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Packing options compare karke sabse sahi wali chunna.

### confirmPackingOption
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingOptions/{packingOptionId}/confirmation`
- Kya karta hai: Chuni hui packing option ko plan ke liye confirm karta hai.
- Kaise kaam karta hai: Path params `inboundPlanId` aur `packingOptionId` (dono required). Response me `operationId` milta hai. Rate limit: 2 requests/sec, burst 2. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Packing ka faisla lock karna, taaki placement step aage badh sake.

### setPackingInformation
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingInformation`
- Kya karta hai: Inbound plan ke liye box-level packing jaankari set karta hai — planning aur transport estimate ke liye zaroori hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); body me `packageGroupings` — har grouping me `boxes` (har box me `contentInformationSource` — BOX_CONTENT_PROVIDED / MANUAL_PROCESS / BARCODE_2D — dimensions, weight, quantity, aur items; BARCODE_2D ya MANUAL_PROCESS ho to items khaali hone chahiye) aur ya to `packingGroupId` (placement confirm se pehle, confirmed PackingOption ka hona chahiye) ya `shipmentId` (placement confirm ke baad, confirmed placement option ki shipment honi chahiye) — har request me inme se ek dena zaroori hai. Plan banne ke baad call karna chahiye. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Apne boxes ki asli jaankari (size, weight, andar ka maal) Amazon ko dena, taaki sahi estimate aur FC allocation mile.

### listPackingGroupBoxes
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingGroups/{packingGroupId}/boxes`
- Kya karta hai: Kisi packing group ke boxes ka ek page deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `packingGroupId` (dono required); query params `pageSize`, `paginationToken`. Ye boxes wahi hote hain jo setPackingInformation se diye gaye the; ye workflow un cases ke liye hai jahan Amazon ke shipment split batane se pehle hi boxes pack kar liye gaye hon. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Pehle se pack kiye boxes ki list verify karna.

### listPackingGroupItems
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/packingGroups/{packingGroupId}/items`
- Kya karta hai: Kisi packing group ke items ka ek page deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `packingGroupId` (dono required); query params `pageSize`, `paginationToken`. Packing group items tabhi list hote hain jab pehle packing options generate ho chuke hon. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Packing group ke andar kaunse items hain, ye check karna.

### generatePlacementOptions
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/placementOptions`
- Kya karta hai: Inbound plan ke liye placement options banata hai — matlab maal kis FC ya kin FCs me jayega, aur iski fees kya hogi.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); body me optional `customPlacement` (sirf India marketplace IN - A21TJRUUN4KGV ke liye custom placement options). Asynchronous hai — response me `operationId` milta hai. Uske baad listPlacementOptions se options dekhe jate hain. Rate limit: 2 requests/sec, burst 2. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Single FC vs multiple FCs (placement fee bachane) ke options aur unki fees compare karna.

### listPlacementOptions
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/placementOptions`
- Kya karta hai: Plan ke saare placement options ki list deta hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); query params `pageSize`, `paginationToken`. Options tabhi dikhte hain jab pehle generatePlacementOptions call ho chuka ho. Har option me placementOptionId, shipmentIds, status (OFFERED / ACCEPTED / EXPIRED), expiration, fees aur discounts milte hain. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Placement fees aur shipment splits dekh kar sabse sasta/behtar option chunna.

### confirmPlacementOption
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/placementOptions/{placementOptionId}/confirmation`
- Kya karta hai: Chuni hui placement option ko confirm karta hai — is se plan ki shipments ban jati hain.
- Kaise kaam karta hai: Path params `inboundPlanId`, `placementOptionId` (dono required). Confirm hone ke baad ise badla nahi ja sakta. Response me `operationId` milta hai. Rate limit: 2 requests/sec, burst 2. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: FC allocation final karna, taaki shipments aur transport ka kaam shuru ho.

### listPrepDetails
- Method + path: `GET /inbound/fba/2024-03-20/items/prepDetails`
- Kya karta hai: MSKUs ki list ke liye preparation details deta hai — kaunsa prepCategory aur prepType, aur label/prep owner par kya constraint hai.
- Kaise kaam karta hai: Query params — `marketplaceId` (required), `mskus` (required, MSKU list; `%`, `+`, `,` wale MSKU double percent-encoded hone chahiye, jaise `test%msku` → `test%2525msku`). Response me har MSKU ka prepCategory, prepTypes (jaise ITEM_POLYBAGGING, ITEM_LABELING, ITEM_BUBBLEWRAP, ITEM_TAPING, ITEM_NO_PREP waghera), labelOwnerConstraint aur prepOwnerConstraint milte hain. Rate limit: official page par "n / n" dikha — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: MSKU bhej ne se pehle prep rules jaan lena (v0 ke getPrepInstructions ka naya version).

### setPrepDetails
- Method + path: `POST /inbound/fba/2024-03-20/items/prepDetails`
- Kya karta hai: MSKUs ki list ke liye preparation details set karta hai, jo Amazon aage ki shipments ke liye save karke rakhta hai.
- Kaise kaam karta hai: Body (required) — `marketplaceId` (required) aur `mskuPrepDetails` (required, 1–100 entries; har entry me `msku`, `prepCategory` — ADULT, BABY, FRAGILE, GRANULAR, HANGER, LIQUID, PERFORATED, SET, SHARP, SMALL, TEXTILE, NONE waghera — aur `prepTypes` list). Response me `operationId` milta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Har MSKU ka prep type ek baar set karke baar-baar wahi prep dobara na batana.

### listItemComplianceDetails
- Method + path: `GET /inbound/fba/2024-03-20/items/compliance`
- Kya karta hai: Diye gaye marketplace me MSKUs ki inbound compliance details ki list deta hai.
- Kaise kaam karta hai: Query params — `mskus` (required), `marketplaceId` (required). MSKU encoding ka wahi double percent-encoding rule lagta hai jo listPrepDetails me hai. Response ke exact fields docs me detail nahi mila — unverified. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Compliance validation se pehle check karna ki MSKU ki details poori hain ya nahi.

### updateItemComplianceDetails
- Method + path: `PUT /inbound/fba/2024-03-20/items/compliance`
- Kya karta hai: MSKUs ki list ke compliance details update karta hai.
- Kaise kaam karta hai: Query param `marketplaceId` (required); body me compliance details. Di gayi details sirf India marketplace (IN - A21TJRUUN4KGV) ki compliance validation me use hoti hain. Response ke exact fields docs me detail nahi mila — unverified. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: India marketplace ke liye compliance details (jaise tax/GST se judi jaankari) update karna.

### getInboundOperationStatus
- Method + path: `GET /inbound/fba/2024-03-20/operations/{operationId}`
- Kya karta hai: Kisi asynchronous API call ki processing ka status deta hai.
- Kaise kaam karta hai: Path param `operationId` (required — wahi UUID jo generate/confirm wale operations ke response me milta hai). Response me operation ka status milta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Packing/placement/transport jaise async steps poore hue ya nahi, ye poll karke aage ka step chalana.

### createMarketplaceItemLabels
- Method + path: `POST /inbound/fba/2024-03-20/items/labels`
- Kya karta hai: Diye gaye marketplace ke liye MSKUs ki list ke item labels banata hai.
- Kaise kaam karta hai: Body me marketplace aur MSKU list (exact body fields docs ke text fetch me poori tarah nahi mile — docs me detail nahi mila — unverified). Response me `operationId` milta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: FNSKU/item labels print karne ke liye banana.

---
### getShipment
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}`
- Kya karta hai: Inbound plan ke andar kisi ek shipment ki poori jaankari deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required). Response me shipment ka destination, source, status (UNCONFIRMED se shuru hokar placement confirm par WORKING, labels banne par READY_TO_SHIP, phir SHIPPED / IN_TRANSIT / DELIVERED / RECEIVING / CLOSED waghera), naam, aur `acceptedTransportationSelection` ke andar `transportationOptionId` milta hai (jisse transport details nikali ja sakti hain). Rate limit: 2 requests/sec, burst 6. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi shipment ki live halat aur destination dekhna.

### listShipmentBoxes
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/boxes`
- Kya karta hai: Kisi shipment ke box packages ki paginated list deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); query params `pageSize`, `paginationToken`. Har box me boxId, packageId, contentInformationSource, destinationRegion, dimensions, weight, quantity, templateName aur items (ASIN, FNSKU, MSKU, quantity, labelOwner, prepInstructions) milte hain. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Shipment ke boxes aur unke andar ka maal verify karna, label/box content ke liye.

### listShipmentItems
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/items`
- Kya karta hai: Kisi shipment ke item packages ki paginated list deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); query params `pageSize`, `paginationToken`. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Shipment me kaunse items aur kitni quantity hai, ye check karna.

### listShipmentPallets
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/pallets`
- Kya karta hai: Kisi shipment ke pallet packages ki paginated list deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); query params `pageSize`, `paginationToken`. Palletized shipment me hi pallets hote hain (LTL details dene ke baad). Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Freight shipment ke pallets ki jaankari dekhna.

### updateShipmentName
- Method + path: `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/name`
- Kya karta hai: Pehle se bani shipment ka naam badalta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); body me naya naam. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Shipments ko pehchanne layak naam dena.

### updateShipmentSourceAddress
- Method + path: `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/sourceAddress`
- Kya karta hai: Kisi shipment ka source address (bhejne wali jagah) update karta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); body me naya address object. Sirf shipment carriers confirm hone se pehle update ho sakta hai; address badalne par pehle wale transportation options invalid ho jate hain aur unhe dobara generate karna padta hai (naye quotes ke liye). Response me `operationId` milta hai. Rate limit: 2 requests/sec, burst 30. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Warehouse/address badal gaya ho to shipment ka pickup address sudhaarna.

### updateShipmentTrackingDetails
- Method + path: `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/trackingDetails`
- Kya karta hai: Kisi shipment ki tracking details update karta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); body me tracking details — SPD ke liye spdTrackingItems, LTL ke liye billOfLadingNumber / freightBillNumber jaise inputs (exact body fields docs me detail nahi mila — unverified). Response me `operationId` milta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Non-partnered carrier se bheji shipment ka tracking Amazon ko batana.

### generateTransportationOptions
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/transportationOptions`
- Kya karta hai: Diye gaye placement option ke liye available transportation options banata hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); body (required) — `placementOptionId` (required, 38 characters), `shipmentTransportationConfigurations` (required, kam se kam 1; har configuration me shipmentId, seller contact information, freight information — freight info dene par hi freight carrier options/quotes milte hain — pallet configuration inputs, aur ready-to-ship window). Asynchronous hai — response me `operationId` milta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: SPD vs LTL, partnered vs apna carrier — sabke quotes nikal kar sabse sasta option chunna.

### listTransportationOptions
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/transportationOptions`
- Kya karta hai: Kisi shipment ke saare transportation options deta hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); query params `pageSize`, `paginationToken`, `placementOptionId`, `shipmentId`. Options tabhi dikhte hain jab pehle generateTransportationOptions call ho chuka ho. Har option me transportationOptionId, shipmentId, carrier, shippingMode (GROUND_SMALL_PARCEL, FREIGHT_LTL, FREIGHT_FTL_PALLET, FREIGHT_FTL_NONPALLET, OCEAN_LCL, OCEAN_FCL, AIR_SMALL_PARCEL, AIR_SMALL_PARCEL_EXPRESS), shippingSolution (AMAZON_PARTNERED_CARRIER / USE_YOUR_OWN_CARRIER), estimated cost (quote, expiry aur voidableUntil ke saath), carrier appointment aur preconditions (jaise CONFIRMED_DELIVERY_WINDOW) milte hain. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Transport quotes compare karke carrier aur mode final karna.

### confirmTransportationOptions
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/transportationOptions/confirmation`
- Kya karta hai: Inbound plan ke saare transportation options ko ek saath confirm karta hai.
- Kaise kaam karta hai: Path param `inboundPlanId` (required); body (required) — `transportationSelections` (kam se kam 1; har selection me `shipmentId`, `transportationOptionId` aur seller `contactInformation`). Isse pehle placement option confirm hona zaroori hai; confirm hone ke baad naye transportation options generate ya confirm nahi kiye ja sakte. Response me `operationId` milta hai. Rate limit: 2 requests/sec, burst 2. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Transport booking final karna, taaki shipment READY_TO_SHIP stage par pahunche.

### generateDeliveryWindowOptions
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryWindowOptions`
- Kya karta hai: Kisi shipment ke liye available delivery window options banata hai (maal FC kab pahunchega, iska time window).
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required). Asynchronous hai — response me `operationId` milta hai. Uske baad listDeliveryWindowOptions se options dekhe jate hain. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: FC delivery ka time window chunna, khaas kar jab transport option ko confirmed delivery window chahiye ho.

### listDeliveryWindowOptions
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryWindowOptions`
- Kya karta hai: Kisi shipment ke saare delivery window options deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); query params `pageSize`, `paginationToken`. Options tabhi dikhte hain jab pehle generateDeliveryWindowOptions call ho chuka ho. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Available delivery slots dekh kar apni pickup/delivery planning karna.

### confirmDeliveryWindowOptions
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryWindowOptions/{deliveryWindowOptionId}/confirmation`
- Kya karta hai: Kisi shipment ke liye chuna hua delivery window option confirm karta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId`, `deliveryWindowOptionId` (sab required). Isse pehle placement option confirm hona zaroori hai. Confirm hone ke baad naye delivery window options generate nahi ho sakte, lekin chuna hua window shipment close hone se pehle update kiya ja sakta hai. CONFIRMED_DELIVERY_WINDOW program wale transportation options ko confirm karne se pehle delivery window confirm hona zaroori hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: FC ko maal pahunchne ka expected time pakka karna.

### generateShipmentContentUpdatePreviews
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews`
- Kya karta hai: Confirmed carrier wali shipment ke content me badlaav (naye boxes/items) ka preview banata hai — badlaav ke baad updated cost ke saath, confirm karne se pehle dekhne ke liye.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); body me update ke baad shipment me rahne wale `boxes` aur `items` ki list. Response me `operationId` milta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Carrier confirm hone ke baad bhi shipment content badalna ho to pehle cost impact dekhna.

### listShipmentContentUpdatePreviews
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews`
- Kya karta hai: Kisi shipment ke shipment content update previews ki paginated list deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); query params `pageSize`, `paginationToken`. Har preview me maange gaye content changes aur transport cost par unka asar hota hai, jo sirf preview ki expiry date se pehle confirm kiya ja sakta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Pending content changes aur unki cost dekh kar confirm/cancel ka faisla karna.

### getShipmentContentUpdatePreview
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews/{contentUpdatePreviewId}`
- Kya karta hai: Kisi ek shipment content update preview ki jaankari deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId`, `contentUpdatePreviewId` (sab required). Preview me maange gaye changes ka summary aur transport cost par asar hota hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Ek khaas content change ka cost impact detail me dekhna.

### confirmShipmentContentUpdatePreview
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/contentUpdatePreviews/{contentUpdatePreviewId}/confirmation`
- Kya karta hai: Kisi shipment content update preview ko confirm karta hai aur transport cost me badlaav ko accept karta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId`, `contentUpdatePreviewId` (sab required). Response me `operationId` milta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Content change aur uski nayi cost ko final karna.

### generateSelfShipAppointmentSlots
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentSlots`
- Kya karta hai: Self-ship shipment ko warehouse par drop off karne ke liye appointment slots banane ki process shuru karta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); body me `desiredStartDate` aur `desiredEndDate` (ISO8601 datetime). Sirf in marketplaces me available hai: MX, BR, EG, SA, AE, IN. Asynchronous hai — response me `operationId` milta hai. Rate limit: official page par "n / n" dikha — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: India jaise marketplaces me khud shipment warehouse tak pahuncha kar drop-off slot lena.

### getSelfShipAppointmentSlots
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentSlots`
- Kya karta hai: Self-ship shipment ke liye available appointment slots ki list deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); query params `pageSize`, `paginationToken`. Sirf MX, BR, EG, SA, AE, IN marketplaces me available hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Drop-off ke liye khaali slot dekh kar chunna.

### scheduleSelfShipAppointment
- Method + path: `POST /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentSlots/{slotId}/schedule`
- Kya karta hai: Self-ship shipment ke liye appointment slot confirm ya reschedule karta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId`, `slotId` (sab required); body me scheduling jaankari (exact body fields docs me detail nahi mila — unverified). Sirf MX, BR, EG, SA, AE, IN marketplaces me available hai. Response me `operationId` milta hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Drop-off appointment pakki karna ya badalna.

### cancelSelfShipAppointment
- Method + path: `PUT /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/selfShipAppointmentCancellation`
- Kya karta hai: Kisi shipment ke khilaaf self-ship appointment slot ko cancel karta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required); body me cancellation jaankari (exact body fields docs me detail nahi mila — unverified). Sirf MX, BR, EG, SA, AE, IN marketplaces me available hai. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: Drop-off appointment cancel karna jab plan badal jaye.

### getDeliveryChallanDocument
- Method + path: `GET /inbound/fba/2024-03-20/inboundPlans/{inboundPlanId}/shipments/{shipmentId}/deliveryChallanDocument`
- Kya karta hai: IN marketplace me PCP transportation ke liye delivery challan document deta hai.
- Kaise kaam karta hai: Path params `inboundPlanId`, `shipmentId` (dono required). Response ke exact fields docs me detail nahi mila — unverified. Rate limit: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified.
- Seller-ops use case: India me PCP shipment ke liye delivery challan nikalna (transport ke waqt zaroori document).

---

## Uncovered / unverified

- FBA Inbound v0 (17 operations): official reference pages 23 Oct 2026 ko developer-docs.amazon.com par "Page Not Found" de rahe the, isliye v0 ki live official verification nahi ho payi. Operation naam, method, path aur (putTransportDetails aur getShipmentItems ke rate ko chhod kar) 2 requests/sec, burst 30 wale rate limits published v0 API model se liye gaye hain. v0 deprecated/retired hai — naya integration v2024-03-20 par banayein.
- FBA Small and Light v1 (5 operations): official reference pages usi tarah nahi khule; method, path aur rate limits published v1 API model se liye gaye hain. Program ki current availability (Small and Light ko standard FBA me milaye jaane ki khabrein hain) official docs se live verify nahi ho payi — isliye is API par kaam shuru karne se pehle Seller Central / current docs se availability dobara check karein.
- Har operation ke liye required SP-API role aur region: individual reference pages par ye detail nahi mili, isliye har entry me unverified likha hai. Guide pages par roles/regions ki poori table text fetch me nahi mili.
- v2024-03-20 ke jin operations ke official page khud nahi khole gaye, unke rate limits unverified hain (list me har jagah alag se likha hai). Unke method/path docs se linked API model ke mutabiq hain, lekin production use se pehle un operation ke official reference page par ek baar rate limit zaroor verify kar lein.
- listPrepDetails aur generateSelfShipAppointmentSlots ke official pages par rate limit "n / n" dikha — iska matlab dynamic ya seller-specific plan ho sakta hai; isliye inhe unverified likha hai, koi number guess nahi kiya gaya hai.
- FBA Inventory v1 me getInventorySummaries ke alawa koi aur production operation reference par nahi mila. Dynamic sandbox ke control operations (sandbox items banana/hatana) is audit ke scope se bahar hain aur yahan cover nahi kiye gaye hain.
- getItemEligibilityPreview, createMarketplaceItemLabels, getDeliveryChallanDocument aur kuch v2024 operations ke response ke andar ke poore fields official text fetch me nahi mile — isliye wahan "docs me detail nahi mila — unverified" likha hai.
- Koi sign-in, purchase ya live-browser action is audit me nahi kiya gaya hai; sab kuch search aur text fetch se padha gaya hai.


---

Endpoints audited: 43

Counting rule: Har operation ko ek baar count kiya gaya hai. Do version me same naam wale alag paths wale operations alag endpoints hain. `getTracking` ko Shipping v2 me count kiya gaya hai — Tracking section me wohi entry cross-reference ke roop me repeat hoti hai, dobara count nahi hui. Delivery by Amazon API ke 0 operations verify hue, isliye woh count me 0 hai. Naam takraar (collision) note: Merchant Fulfillment ka `cancelShipment` aur Shipping v2 ka `cancelShipment` alag APIs ke alag endpoints hain — dono alag-alag count hue hain.

Poori list (43):
Fulfillment Outbound v2026-07-04 (10): getOrderPreview, getOffers, getInvoiceHeaders, cancelOrder, updateOrderStatus, updatePackage, updateOrder, getOrder, listOrders, createOrder
Fulfillment Outbound v2020-07-01 (14): cancelFulfillmentOrder, createFulfillmentOrder, createFulfillmentReturn, deliveryOffers, getFeatureInventory, getFeatures, getFeatureSKU, getFulfillmentOrder, getFulfillmentPreview, getPackageTrackingDetails, listAllFulfillmentOrders, listReturnReasonCodes, submitFulfillmentOrderStatusUpdate, updateFulfillmentOrder
Merchant Fulfillment v0 (5): cancelShipment, createShipment, getAdditionalSellerInputs, getEligibleShipmentServices, getShipment
Easy Ship v2022-03-23 (5): createScheduledPackage, createScheduledPackageBulk, getScheduledPackage, listHandoverSlots, updateScheduledPackages
Shipping API v2 (9): getRates, purchaseShipment, oneClickShipment, getTracking, getShipmentDocuments, cancelShipment, getAccessPoints, submitNdrFeedback, getAdditionalInputs
Delivery by Amazon API (0 verify hue): koi operation verify nahi hua — neeche Uncovered section dekho.
Tracking API: alag standalone guide nahi mili; `getTracking` (Shipping v2) hi verified tracking operation hai — Tracking section me cross-reference hai.

Source: official Amazon SP-API docs (developer-docs.amazon.com/sp-api) aur official Amazon Shipping docs (developer-docs.shipping.amazon.com). Jahan docs me detail nahi mili, wahan likha hai: docs me detail nahi mila — unverified. Koi endpoint, parameter ya limit guess nahi kiya gaya hai.

---

# 1. Fulfillment Outbound API

Guide ka maksad: Multi-Channel Fulfillment (MCF) orders ke baare me jaankari nikalna — seller apne Amazon fulfillment network me rakhe inventory se MCF orders fulfill kar sake. Availability: Sellers only. Sandbox: v2026 ke liye Dynamic, v2020 ke liye bhi Dynamic sandbox guide hai.

## 1a. Fulfillment Outbound v2026-07-04 (current version)

Regions: NA, EU, FE (sab operations). Required role (kam se kam ek): Amazon Fulfillment.

### getOrderPreview
- Method + path: `POST /fulfillment/outbound/2026-07-04/previews`
- Kya karta hai: Order create karne se pehle uska preview deta hai — planned shipments, delivery offers aur constraints dikhata hai.
- Kaise kaam karta hai: Optional header `x-amzn-fulfillment-service-id` (max 40 chars). Required body `GetOrderPreviewRequest` — example me channel SHOPIFY, fulfillmentConfiguration me serviceTiers STANDARD, origin countryCode US, destination deliveryAddress, lineItems me amazonSku aur amount. Response `GetOrderPreviewResponse` — plannedShipments, offers (serviceTier, deliveryInterval, shipInterval, estimatedPrice/totalPrice), constraints. Rate: 2/sec, burst 30.
- Seller-ops use case: MCF order bhejne se pehle cost aur delivery option ka estimate nikalna.

### getOffers
- Method + path: `POST /fulfillment/outbound/2026-07-04/offers`
- Kya karta hai: Kisi order ke liye delivery options (offers) deta hai — estimated delivery date aur offer expiry ke saath.
- Kaise kaam karta hai: Optional header `x-amzn-fulfillment-service-id`. Required body `GetOffersRequest`. Response `GetOffersResponse` — delivery options, estimated delivery date, offer expiration. Rate: 5/sec, burst 30.
- Seller-ops use case: Customer ko delivery speed aur date ke options dikhane se pehle Amazon ke offers check karna.

### getInvoiceHeaders
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: MCF order se judi invoice headers ki jaankari deta hai (naam se samajh — detail verify nahi hui).
- Kaise kaam karta hai: Guide me naam, regions NA/EU/FE aur role Amazon Fulfillment verify hua hai. Method, path, parameters, response aur rate: docs me detail nahi mila — unverified.
- Seller-ops use case: MCF order ke invoice se judi jaankari nikalna.

### cancelOrder
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: Ek MCF order ko cancel karta hai (naam se samajh — detail verify nahi hui).
- Kaise kaam karta hai: Guide me naam, regions NA/EU/FE aur role Amazon Fulfillment verify hua hai. Method, path, parameters, response aur rate: docs me detail nahi mila — unverified.
- Seller-ops use case: Galat ya duplicate MCF order ko cancel karna.

### updateOrderStatus
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: Ek MCF order ka status update karta hai (naam se samajh — detail verify nahi hui).
- Kaise kaam karta hai: Guide me naam, regions NA/EU/FE aur role Amazon Fulfillment verify hua hai. Method, path, parameters, response aur rate: docs me detail nahi mila — unverified.
- Seller-ops use case: MCF order ka status apne system ke hisaab se sync karna.

### updatePackage
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: Ek MCF order ke package ki jaankari update karta hai (naam se samajh — detail verify nahi hui).
- Kaise kaam karta hai: Guide me naam, regions NA/EU/FE aur role Amazon Fulfillment verify hua hai. Method, path, parameters, response aur rate: docs me detail nahi mila — unverified.
- Seller-ops use case: Package ki details (jaise dimensions ya contents) sudharna.

### updateOrder
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: Ek existing MCF order ko update karta hai (naam se samajh — detail verify nahi hui).
- Kaise kaam karta hai: Guide me naam, regions NA/EU/FE aur role Amazon Fulfillment verify hua hai. Method, path, parameters, response aur rate: docs me detail nahi mila — unverified.
- Seller-ops use case: Bheje hue MCF order me badlav karna.

### getOrder
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: Ek MCF order ki poori detail nikalta hai (naam se samajh — detail verify nahi hui).
- Kaise kaam karta hai: Guide me naam, regions NA/EU/FE aur role Amazon Fulfillment verify hua hai. Method, path, parameters, response aur rate: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi ek MCF order ka status aur detail dekhna.

### listOrders
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: MCF orders ki list deta hai (naam se samajh — detail verify nahi hui).
- Kaise kaam karta hai: Guide me naam, regions NA/EU/FE aur role Amazon Fulfillment verify hua hai. Method, path, parameters, response, pagination aur rate: docs me detail nahi mila — unverified.
- Seller-ops use case: Apne MCF orders ki list nikalna aur unka status track karna.

### createOrder
- Method + path: docs me detail nahi mila — unverified
- Kya karta hai: Ek naya MCF order banata hai (naam se samajh — detail verify nahi hui).
- Kaise kaam karta hai: Guide me naam, regions NA/EU/FE aur role Amazon Fulfillment verify hua hai. Method, path, body fields, response aur rate: docs me detail nahi mila — unverified.
- Seller-ops use case: Amazon ke fulfillment network se customer ko order bhejna.

## 1b. Fulfillment Outbound v2020-07-01 (legacy version)

Regions: NA, EU, FE (sab operations). Required role: Amazon Fulfillment; sirf `cancelFulfillmentOrder` Product Listing role bhi accept karta hai. Rate limits per account-application pair hain.

### cancelFulfillmentOrder
- Method + path: `PUT /fba/outbound/2020-07-01/fulfillmentOrders/{sellerFulfillmentOrderId}/cancel`
- Kya karta hai: Amazon se kehta hai ki us fulfillment order ko fulfill karna band kar de.
- Kaise kaam karta hai: Path me sellerFulfillmentOrderId (seller ka banaya order identifier). Role: Amazon Fulfillment ya Product Listing. Rate: 2/sec, burst 30. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Galat MCF order ko fulfill hone se pehle rokna.

### createFulfillmentOrder
- Method + path: docs ke text extraction me method/path header nahi dikha — unverified (sibling operations se base path `/fba/outbound/2020-07-01/fulfillmentOrders` confirm hai).
- Kya karta hai: Amazon ke fulfillment network se ek naya MCF fulfillment order banata hai.
- Kaise kaam karta hai: Required body fields: sellerFulfillmentOrderId (unique, max 40 chars), displayableOrderId (recipient ko dikhne wala ID, max 40 chars), displayableOrderDate, displayableOrderComment (max 750 chars), shippingSpeedCategory (Standard / Expedited / Priority / ScheduledDelivery — ScheduledDelivery sirf JP marketplace), destinationAddress (required), fulfillmentAction (Ship ya Hold), items (required array), marketplaceId; optional: fulfillmentPolicy (FillOrKill / FillAll / FillAllAvailable), codSettings, shipFromCountryCode (ISO 3166-1 alpha-2), notificationEmails, featureConstraints, deliveryWindow (ScheduledDelivery ke liye, JP only), deliveryPreferences (JP only). Rate: 2/sec, burst 30.
- Seller-ops use case: Apne channel (jaise apni website) se aaye order ko Amazon warehouse se ship karwana.

### createFulfillmentReturn
- Method + path: `PUT /fba/outbound/2020-07-01/fulfillmentOrders/{sellerFulfillmentOrderId}/return`
- Kya karta hai: Ek fulfillment return banata hai — pehle `createFulfillmentOrder` se fulfill hue items ki wapasi.
- Kaise kaam karta hai: Path me sellerFulfillmentOrderId. Body me items array required hai; `returnReasonCode` values pehle `listReturnReasonCodes` call se leni hoti hain. Rate: 2/sec, burst 30.
- Seller-ops use case: MCF order ke returned items ka return process shuru karna.

### deliveryOffers
- Method + path: `POST /fba/outbound/2020-07-01/deliveryOffers`
- Kya karta hai: Aapke bataye criteria ke hisaab se delivery options deta hai — estimated delivery date aur offer expiry ke saath.
- Kaise kaam karta hai: Body `GetDeliveryOffersRequest` — required: product (product details) aur terms (delivery terms). Rate: operation reference page par 5/sec, burst 30 hai; note karo ki rate-limits page par iska rate 10/sec dikha tha — kaunsa current hai, yeh discrepancy unverified hai.
- Seller-ops use case: Order bhejne se pehle customer ko delivery date ke options batana.

### getFeatureInventory
- Method + path: `GET /fba/outbound/2020-07-01/features/inventory/{featureName}`
- Kya karta hai: Us fulfillment feature ke liye eligible inventory items ki list deta hai.
- Kaise kaam karta hai: Path me feature ka naam. Role: Amazon Fulfillment. Rate: 2/sec, burst 30. Query params aur response fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi khaas feature (jaise koi special handling) ke liye kaunsa stock eligible hai, yeh check karna.

### getFeatures
- Method + path: `GET /fba/outbound/2020-07-01/features`
- Kya karta hai: Marketplace me MCF orders ke liye available features ki list deta hai, aur batata hai ki seller har feature ke liye enrolled hai ya nahi.
- Kaise kaam karta hai: Query me marketplace specify hota hai (exact param naam docs ke text extraction me nahi dikha — unverified). Role: Amazon Fulfillment. Rate: 2/sec, burst 30.
- Seller-ops use case: Apne MCF account par kaunse features on hain, yeh dekhna.

### getFeatureSKU
- Method + path: `GET /fba/outbound/2020-07-01/features/inventory/{featureName}/{sellerSku}`
- Kya karta hai: Batata hai ki diye gaye sellerSku ke kitne items us feature se fulfill ho sakte hain; agar SKU eligible nahi hai to response me khaali `skuInfo` object aata hai.
- Kaise kaam karta hai: Path params me feature aur sellerSku; SKU me special characters ho to URL encoding zaroori hai (docs me URL Encoding guide ka reference hai). Role: Amazon Fulfillment. Rate: 2/sec, burst 30.
- Seller-ops use case: Kisi ek SKU ke liye feature eligibility check karna.

### getFulfillmentOrder
- Method + path: `GET /fba/outbound/2020-07-01/fulfillmentOrders/{sellerFulfillmentOrderId}`
- Kya karta hai: Diye gaye order identifier wale fulfillment order ki detail deta hai.
- Kaise kaam karta hai: Path me sellerFulfillmentOrderId. Role: Amazon Fulfillment. Rate: 2/sec, burst 30. Response fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi ek MCF order ka status, shipments aur items dekhna.

### getFulfillmentPreview
- Method + path: docs ke text extraction me method/path header nahi dikha — unverified (sibling operations se base path `/fba/outbound/2020-07-01` confirm hai).
- Kya karta hai: Order banane se pehle fulfillment ka preview deta hai — estimated cost aur delivery ke saath.
- Kaise kaam karta hai: Body fields: marketplaceId, address (required object), items (required array), shippingSpeedCategories (array), includeCODFulfillmentPreview (boolean — true par COD aur non-COD dono previews aate hain), includeDeliveryWindows (boolean — true par ScheduledDelivery ke liye ScheduledDeliveryInfo milta hai), featureConstraints (array). Rate: 2/sec, burst 30.
- Seller-ops use case: MCF order ka kharcha aur delivery andaza lagana, order bhejne se pehle.

### getPackageTrackingDetails
- Method + path: `GET /fba/outbound/2020-07-01/tracking`
- Kya karta hai: MCF order ke outbound shipment me kisi ek package ki delivery tracking jaankari deta hai.
- Kaise kaam karta hai: Package identifier query se diya jaata hai (exact param naam docs ke text extraction me nahi dikha — unverified). Role: Amazon Fulfillment. Rate: 2/sec, burst 30. Response me tracking number, carrier, current status aur tracking events hote hain (detail fields docs ke text extraction me nahi dikhe — unverified).
- Seller-ops use case: Customer ko MCF package ka live delivery status batana.

### listAllFulfillmentOrders
- Method + path: `GET /fba/outbound/2020-07-01/fulfillmentOrders`
- Kya karta hai: Kisi date-time ke baad (ya us par) fulfill hue fulfillment orders ki list deta hai, ya `nextToken` se aage ki list.
- Kaise kaam karta hai: Pagination `nextToken` se hoti hai. Role: Amazon Fulfillment. Rate: 2/sec, burst 30. Date filter ka exact param naam docs ke text extraction me nahi dikha — unverified.
- Seller-ops use case: Apne saare MCF orders ka record nikalna aur status sync karna.

### listReturnReasonCodes
- Method + path: `GET /fba/outbound/2020-07-01/returnReasonCodes`
- Kya karta hai: Kisi seller SKU ke liye, diye gaye marketplace me, return reason codes ki list deta hai.
- Kaise kaam karta hai: Seller SKU aur marketplace ke liye codes aate hain; SKU me special characters ho to URL encoding zaroori hai. Exact query param naam docs ke text extraction me nahi dikhe — unverified. Role: Amazon Fulfillment. Rate: 2/sec, burst 30.
- Seller-ops use case: Return banane se pehle sahi return reason code chunna.

### submitFulfillmentOrderStatusUpdate
- Method + path: `PUT /fba/outbound/2020-07-01/fulfillmentOrders/{sellerFulfillmentOrderId}/status`
- Kya karta hai: Sandbox testing environment me order ka status update karne ki request karta hai.
- Kaise kaam karta hai: SANDBOX-ONLY operation hai — isko sandbox endpoint par hi bhejna hota hai. Body me fulfillmentOrderStatus enum hota hai (New, Received, Planning, Processing, Cancelled, Complete, CompletePartialled, Unfulfillable, Invalid). Rate-limits page par iska koi rate nahi diya gaya tha — rate: docs me detail nahi mila — unverified.
- Seller-ops use case: Sirf sandbox testing me order status flow ko test karna — production me iska koi kaam nahi hai.

### updateFulfillmentOrder
- Method + path: `PUT /fba/outbound/2020-07-01/fulfillmentOrders/{sellerFulfillmentOrderId}`
- Kya karta hai: Order hold par rakhe fulfillment order ko update karta hai aur/ya uski shipment ki request karta hai.
- Kaise kaam karta hai: Path me sellerFulfillmentOrderId. Body fields: marketplaceId, displayableOrderId (max 40), displayableOrderDate, displayableOrderComment (max 750), shippingSpeedCategory (Standard / Expedited / Priority / ScheduledDelivery, JP only), destinationAddress, fulfillmentAction (Ship / Hold), fulfillmentPolicy (FillOrKill / FillAll / FillAllAvailable), shipFromCountryCode, notificationEmails, featureConstraints, items. Rate: 2/sec, burst 30.
- Seller-ops use case: Hold par rakhe MCF order ko release karke ship karwana, ya uski details sudharna.

---

# 2. Merchant Fulfillment API (v0 only)

Guide ka maksad: Sellers ke liye Amazon Buy Shipping services se shipping khareedna — non-Prime aur Prime orders ke liye. Current version: sirf v0, koi legacy version nahi. Availability: Sellers only. Sandbox: Static. Guide me note hai: naye integrations ke liye Shipping API v2 use karo. Regions: NA, EU, FE (sab operations, jahan note hai wahan chhodkar).

### getEligibleShipmentServices
- Method + path: `POST /mfn/v0/eligibleShippingServices`
- Kya karta hai: Diye gaye shipment request ko poora karne wale shipping service offers ki list deta hai.
- Kaise kaam karta hai: Required body `GetEligibleShipmentServicesRequest` — ShipmentRequestDetails me AmazonOrderId, ItemList (OrderItemId, Quantity), ShipFromAddress, PackageDimensions, Weight, ShippingServiceOptions. Response me ShippingServiceList hota hai — ShippingServiceName, CarrierName, ShippingServiceId, ShippingServiceOfferId, ShipDate, delivery date range, Rate, RateWithAdjustments, AvailableLabelFormats (ZPL203 / PDF / PNG / ShippingServiceDefault), RequiresAdditionalSellerInputs, Benefits. Role: Direct to Consumer Shipping (Restricted). Rate: model ke hisaab se 6/sec, burst 12. (Ek teesri-party snippet me 5/sec, burst 10 dikha tha — official model ka 6/12 hi liya gaya hai.)
- Seller-ops use case: Order ship karne se pehle sabse sasta ya tez shipping option chunna.

### getShipment
- Method + path: `GET /mfn/v0/shipments/{shipmentId}`
- Kya karta hai: Diye gaye shipmentId wale shipment ki detail deta hai.
- Kaise kaam karta hai: Path param shipmentId (UUID pattern). Response me ShipmentId, AmazonOrderId, SellerOrderId, ItemList, ShipFromAddress, ShipToAddress, PackageDimensions, Weight, ShippingService, Label (Dimensions, FileContents, FileType, Checksum), Status (example: Purchased), TrackingId, CreatedDate, LastUpdatedDate. Role: Direct to Consumer Shipping (Restricted). Rate: 1/sec, burst 1.
- Seller-ops use case: Khareede hue shipment ka label, tracking aur status dekhna.

### cancelShipment
- Method + path: `DELETE /mfn/v0/shipments/{shipmentId}`
- Kya karta hai: Diye gaye shipment identifier wale shipment ko cancel karta hai.
- Kaise kaam karta hai: Path param shipmentId. Response me wahi shipment fields aate hain, example me Status RefundPending. Role: Direct to Consumer Shipping (Restricted). Rate: 1/sec, burst 1.
- Seller-ops use case: Galat se khareeda shipment cancel karke refund lena.

### createShipment
- Method + path: `POST /mfn/v0/shipments`
- Kya karta hai: Di gayi jaankari se ek naya shipment banata hai (Buy Shipping se label khareedna).
- Kaise kaam karta hai: Required body `CreateShipmentRequest`. Body ke detail fields docs ke text extraction me nahi dikhe — unverified. Role: Direct to Consumer Shipping (Restricted). Rate: 2/sec, burst 2.
- Seller-ops use case: Order ke liye Amazon se shipping label khareedna aur shipment banana.

### getAdditionalSellerInputs
- Method + path: `POST /mfn/v0/additionalSellerInputs`
- Kya karta hai: Kisi ship method ke liye zaroori additional seller inputs ki list deta hai — aam taur par international shipping ke liye.
- Kaise kaam karta hai: Required body fields: ShippingServiceId, ShipFromAddress, OrderId (Amazon-defined order identifier, 3-7-7 format). Roles: Buyer Communication (NA, FE only) AUR Direct to Consumer Shipping (Restricted) — dono chahiye. Rate: 1/sec, burst 1. Response ke detail fields (ItemLevelFieldsList, ShipmentLevelFields) is page ke text extraction me nahi dikhe — unverified.
- Seller-ops use case: International shipment se pehle customs ya doosri zaroori jaankari kya chahiye, yeh pata karna.

---

# 3. Easy Ship API (v2022-03-23 only)

Guide ka maksad: Amazon Easy Ship orders ko manage aur ship karna — packages schedule/reschedule karna, scheduled orders ke invoice, shipping label aur warranty nikalna. Current version: sirf v2022-03-23, koi legacy version nahi. Availability: Sellers only. Sandbox: Static. Sab operations: Regions NA, EU, FE; required role: Direct to Consumer Shipping (Restricted).

Flow (guide ke hisaab se): naya order ORDER_CHANGE notification ya batch se pata chalta hai, phir Orders API ke `getOrder`/`getOrderItems` se detail nikalte hain, phir Easy Ship operations call hote hain.

Marketplace support (guide ki table — operation support store ke hisaab se badalta hai):
- Mexico (NA): Pickup aur Dropoff; time slots sirf unscheduled orders ke liye; create supported, update NOT supported, get supported, label supported, invoice NOT supported, warranty NOT supported, bulk NOT supported.
- India (EU): Sirf Pickup; scheduled aur unscheduled dono; create, update, get, label, invoice, warranty sab supported; bulk NOT supported.
- Turkey (EU): Pickup aur Dropoff; sirf unscheduled; Mexico jaisa support pattern.
- Australia (FE): Sirf Pickup; sirf unscheduled; Mexico jaisa support pattern.
- Singapore (FE): Sirf Pickup; sirf unscheduled; Mexico jaisa support pattern.
- Japan (FE): Sirf Pickup; sirf unscheduled; Mexico jaisa support pattern.
- Netherlands (EU): Sirf Dropoff; time slots NOT supported; create/update/get/label/invoice/warranty NOT supported; bulk supported.
- Poland (EU): Sirf Pickup; time slots NOT supported; create/update/get/label/invoice/warranty NOT supported; bulk supported.

### listHandoverSlots
- Method + path: `POST /easyShip/2022-03-23/timeSlot`
- Kya karta hai: Package handover (pickup ya dropoff) ke liye available time slots ki list deta hai.
- Kaise kaam karta hai: Body me amazonOrderId, marketplaceId, packageDimensions (length/width/height/unit), packageWeight (value/unit). Response me timeSlots — handoverMethod (PICKUP/Dropoff), slotId, startTime, endTime. Scheduled aur unscheduled orders ke liye availability marketplace support par depend karti hai (table upar dekho). Rate: 1/sec, burst 5.
- Seller-ops use case: Easy Ship pickup ke liye khaali slot chunna.

### getScheduledPackage
- Method + path: `GET /easyShip/2022-03-23/package`
- Kya karta hai: Scheduled Easy Ship package ki detail deta hai.
- Kaise kaam karta hai: Required query params: amazonOrderId, marketplaceId. Response me scheduledPackageId (amazonOrderId + packageId), packageDimensions, packageWeight, packageTimeSlot, invoice/item info, status. Rate: 1/sec, burst 5.
- Seller-ops use case: Schedule hue package ka slot, label aur status dekhna.

### createScheduledPackage
- Method + path: `POST /easyShip/2022-03-23/package`
- Kya karta hai: Ek Easy Ship order ke liye package schedule karta hai — time slot aur handover method fix karta hai, aur label/invoice banata hai.
- Kaise kaam karta hai: Required body: amazonOrderId, marketplaceId, packageDetails (dimensions, weight, timeSlot — slotId/startTime/endTime). Effect: time slot aur handover method set hota hai, Easy Ship order ka status update hota hai, shipping label aur invoice generate hote hain, aur agar SerialNumber diya ho to warranty document bhi banta hai. Orders API ke `getOrders` me EasyShipShipmentStatus se status dikhta hai. Example response me packageStatus ReadyForPickup. Rate: 1/sec, burst 5.
- Seller-ops use case: Naye Easy Ship order ka pickup schedule karke label nikalna.

### updateScheduledPackages
- Method + path: `PATCH /easyShip/2022-03-23/package`
- Kya karta hai: Pehle se schedule hue packages ko update karta hai (naya time slot waghera).
- Kaise kaam karta hai: Body me marketplaceId aur updatePackageDetailsList (scheduledPackageId + naya packageTimeSlot; naya slotId pehle `listHandoverSlots` se lena hota hai). Response me Packages — updated dimensions/weight/timeSlot/status. Marketplace support badalta hai (India me supported, Mexico/Turkey me NOT supported — table upar dekho). Rate: 1/sec, burst 5.
- Seller-ops use case: Pickup slot badalna jab pehle wala slot suit na kare.

### createScheduledPackageBulk
- Method + path: `POST /easyShip/2022-03-23/packages/bulk`
- Kya karta hai: Diye gaye saare amazonOrderIds ke liye automatically time slot schedule karta hai, aur har marketplace ke hisaab se shipping labels aur doosre compliance documents banata hai.
- Kaise kaam karta hai: Required body: marketplaceId, orderScheduleDetailsList (kam se kam 1 entry; har entry me sirf amazonOrderId required hai), labelFormat (PDF ya ZPL — required). Optional packageDetails se har order ke liye preferred time slot diya ja sakta hai; slot na diya ho to Amazon sabse jaldi wala slot chun leta hai. Response: scheduled packages ka array, labels/documents wali zip file ka short-lived URL, aur agar koi order schedule na ho paya to `rejectedOrders` list — har entry me failure ka error message. Rate: 1/sec, burst 5.
- Seller-ops use case: Ek saath bahut saare Easy Ship orders schedule karke saare labels ek zip me download karna (Netherlands/Poland jaise bulk-supported marketplaces me).

---

# 4. Shipping API (Amazon Shipping API v2)

Note — v1 vs v2: Is section me jo verify hua hai woh Amazon Shipping API **v2** hai (official Amazon Shipping docs site se). SP-API Shipping API **v1** ka alag operation list aur paths is session me official docs search me nahi mile — woh Uncovered section me hai, aur v1 ke koi paths yahan guess karke nahi likhe gaye hain. v2 model ka title "Amazon Shipping APIs" hai; description: Amazon-owned marketplaces aur external channels/marketplaces se aaye orders ke liye outbound shipping — rates nikalna, shipments banana, cancel karna aur track karna.

Common baatein (v2 model se):
- Servers: sandbox aur production, NA (`sellingpartnerapi-na.amazon.com`) aur EU (`sellingpartnerapi-eu.amazon.com`).
- Common headers: `x-amz-access-token` (Amazon shipping request token, required) aur `x-amzn-shipping-business-id` (enum: AmazonShipping_US, AmazonShipping_IN, AmazonShipping_UK, AmazonShipping_IT, AmazonShipping_ES, AmazonShipping_FR; model examples me default AmazonShipping_UK).
- v2 me rate "Default Quota" ke roop me requests per second me diya jaata hai, rate+burst ke roop me nahi — isliye v2 operations ke liye burst figure: docs me detail nahi mila — unverified.
- Role: Amazon Shipping docs ke hisaab se Amazon Logistics role prerequisite hai (Solution Provider / SP-API application ke through). Region-wise availability v2 model me alag se list nahi mili — unverified.
- Workflow: getRates → (zaroorat par) getAdditionalInputs → purchaseShipment; ya ek step me oneClickShipment (smart purchase). Uske baad manage karna: getTracking, getShipmentDocuments, cancelShipment. Ye manage-shipment operations Direct Fulfillment shipments ke liye available nahi hain.
- Rate note (official Shipping FAQ): onboarding par default 5 TPS milta hai — GetRates, PurchaseShipment, CancelShipment, GetShipmentDocument isme aate hain, aur Tracking API ke liye alag dedicated 5 TPS hai. Limit cross karne par HTTP 429 milta hai aur access kuch seconds me wapas mil jaata hai.

### getRates
- Method + path: `POST /shipping/v2/shipments/rates`
- Kya karta hai: Ek package ke liye eligible shipping rates (carrier + service options, charges, delivery/pickup windows) deta hai.
- Kaise kaam karta hai: Required headers: `x-amz-access-token`, business-id header. Required body `GetRatesRequest`. Response `GetRatesResponse` — requestToken, rates (rateId, carrierId, carrierName, serviceId, serviceName, billedWeight, totalCharge, totalChargeWithAdjustments, promise deliveryWindow/pickupWindow, supportedDocumentSpecifications, requiresAdditionalInputs, rateItemList, adjustmentItemList, paymentType, benefits), ineligibleRates. Ek getRates request ek package ke liye hoti hai (FAQ). Dimensions normalize ho jaati hain taaki length ≥ width ≥ height rahe. Rate: 5 requests/sec.
- Seller-ops use case: Shipment bhejne se pehle sabse behtar rate aur delivery promise compare karna.

### purchaseShipment
- Method + path: `POST /shipping/v2/shipments`
- Kya karta hai: Chune hue rate par shipment khareedta hai — label aur tracking ke saath shipment banata hai.
- Kaise kaam karta hai: Required headers: `x-amz-access-token`, business-id header. Required body `PurchaseShipmentRequest` — requestToken, rateId, requestedDocumentSpecification (format/size/dpi/pageLayout/requestedDocumentTypes/requestedValueAddedServices). Response: shipmentId, packageDocumentDetails (packageClientReferenceId, packageDocuments — type LABEL, format, contents base64, trackingId), promise pickup/delivery windows, benefits, totalChargeWithAdjustments. ZAROORI: rate banne ke 10 minute ke andar purchase poora karna hota hai, warna TOKEN_EXPIRED error aata hai aur rates dobara nikalne padte hain. Rate: 5 requests/sec.
- Seller-ops use case: Rate chunne ke baad label khareedna aur shipment confirm karna.

### oneClickShipment
- Method + path: `POST /shipping/v2/oneClickShipment`
- Kya karta hai: Smart purchase shipment API — ek hi step me rates wali jaankari + purchase wali jaankari lekar shipment banata hai, aur purchase response ka superset lautata hai.
- Kaise kaam karta hai: Body me GetRates schema + purchase schema dono ki fields aati hain — shipTo, shipFrom (required), returnTo, shipDate (requested pickup; default abhi ka time), goodsOwner, packages (required array), valueAddedServices (COD wala valueAddedServicesDetails deprecated hai), taxDetails, channelDetails (required), labelSpecifications (required — purchase fail ho jaata hai agar specifications getRates response me na hon), serviceSelection (required), shipperInstruction, destinationAccessPointDetails. Rate: model block me rate nahi khula — docs me detail nahi mila — unverified (FAQ ki 5 TPS grouping me oneClickShipment ka naam nahi hai).
- Seller-ops use case: Vendor own-carrier Direct Fulfillment ke liye ek call me best-fit ship option khareedna.

### getTracking
- Method + path: `GET /shipping/v2/tracking`
- Kya karta hai: Khareede hue shipment ki current status aur tracking history deta hai.
- Kaise kaam karta hai: Required query params: trackingId (purchaseShipment se mila carrier-generated tracking identifier) aur carrierId (getRates se mila carrier identifier). Required header `x-amz-access-token`. Response me eventHistory hota hai (eventCode, eventTime, location, shipmentType FORWARD/reverse, trackingDetailCodes). Cross-border change: FR/IT/ES cross-border shipments ke liye carrierId AMZN_INTL ho gaya hai (27 April 2026 se; domestic pehle jaisa); tracking response body me carrierId nahi aata. Rate: 5 requests/sec (Tracking API ki dedicated quota).
- Seller-ops use case: Customer ko shipment ka live tracking status aur delivery events dikhana. (Tracking section me bhi cross-reference hai — count sirf yahan hua hai.)

### getShipmentDocuments
- Method + path: `GET /shipping/v2/shipments/{shipmentId}/documents`
- Kya karta hai: Shipment ke kisi package se jude shipping documents (jaise label) wapas deta hai.
- Kaise kaam karta hai: Path me shipmentId; query me packageClientReferenceId (FAQ ke endpoint table se). Required header `x-amz-access-token` (model ke common headers se). Rate: 5 requests/sec. Response ke detail fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Pehle khareede shipment ka label ya document dobara nikalna.

### cancelShipment
- Method + path: `PUT /shipping/v2/shipments/{shipmentId}/cancel`
- Kya karta hai: Ek khareeda hua shipment cancel karta hai — jo abhi pickup ke liye nahi uthaya gaya ho; agar pickup ho chuka hai to cancel nahi ho sakta.
- Kaise kaam karta hai: Path me shipmentId. Guide ke hisaab se: "cancels a shipment that has not been picked up for delivery; if already picked up, you cannot cancel it." Rate: FAQ grouping ke hisaab se 5 TPS (onboarding default). Response shape aur body fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Pickup se pehle galat shipment ko cancel karna.

### getAccessPoints
- Method + path: `GET /shipping/v2/accessPoints`
- Kya karta hai: Input postal code ke aas-paas ke delivery counter / access-point locations ki list deta hai.
- Kaise kaam karta hai: Query me country code aur postal code hote hain (exact param naam model extraction me nahi dikhe — unverified). Response me accessPointTypes hote hain — HELIX (Counter, assisted access point), CAMPUS_LOCKER, OMNI_LOCKER, ODIN_LOCKER (Bluetooth wale locker), DOBBY_LOCKER (apartment complexes ke residents ke liye), CORE_LOCKER (traditional locker — screen, keypad, scanner), 3P (carrier-owned networks — DHL, UPS, DPD, postal organizations), CAMPUS_ROOM (Locker+ stores). Rate: 5 requests/sec.
- Seller-ops use case: Customer ko paas ka pickup/drop counter ya locker dhoondhna.

### submitNdrFeedback
- Method + path: `POST /shipping/v2/ndrFeedback`
- Kya karta hai: Kisi eligible shipment ke liye NDR (Non-delivery Report) feedback submit karta hai.
- Kaise kaam karta hai: Body `SubmitNdrFeedbackRequest`; error example: RescheduleDate missing hona. Business-id header sirf AmazonShipping_IN ke liye available hai. Success par response 204 hota hai. Rate: 5 requests/sec.
- Seller-ops use case: India me delivery fail hone par NDR feedback bhejna (jaise reschedule date ke saath).

### getAdditionalInputs
- Method + path: `GET /shipping/v2/shipments/additionalInputs/schema`
- Kya karta hai: Jab kisi rate ko khareedne ke liye additional inputs zaroori hon, to un inputs ka JSON schema deta hai.
- Kaise kaam karta hai: Required query params: requestToken (getRates response se) aur rateId. Jab getRates response bataye ki rate ke liye additional inputs chahiye (international shipments ke liye required hota hai), tab isko call karo. Rate: 5 requests/sec.
- Seller-ops use case: International shipment khareedne se pehle kaunsi extra jaankari chahiye, yeh pata karke woh dena.

---

# 5. Delivery by Amazon API

Is API ka koi operation is session me verify nahi hua — isliye is section me koi endpoint entry nahi hai, aur count me iska yogdaan 0 hai.

Jo mila: sirf ek news aggregation note (29 August 2025) jisme likha tha ki "Delivery by Amazon API documentation is now available on the global Selling Partner API website." Lekin official docs (developer-docs.amazon.com/sp-api) par search karne par iska koi guide page, model, operation list, method/path, role ya region nahi mila.

Galti se confuse na hon: yeh Buy with Prime ke delivery offers, Amazon SEND (Seller Export & Delivery), ya Fulfillment Outbound ke `deliveryOffers` se alag surface hai — unko "Delivery by Amazon API" kehkar yahan count nahi kiya gaya hai, kyunki woh is naam ke API ke roop me verify nahi hue.

Seller-ops use case: docs me detail nahi mila — unverified.

---

# 6. Tracking API

Alag standalone "Tracking API" guide developer-docs.amazon.com/sp-api par nahi mili — isliye is section me koi alag se count hone wala operation nahi hai. Verified tracking operations doosri APIs ke andar mile hain:

**getTracking (Shipping v2 se cross-reference)** — isko ### heading nahi banaya gaya hai taaki endpoint count (43) operation headings se match kare; yeh sirf cross-reference hai.
- Method + path: `GET /shipping/v2/tracking`
- Kya karta hai: Khareede hue shipment ki current status aur tracking history deta hai.
- Kaise kaam karta hai: Poori detail Shipping API v2 wale `getTracking` entry me hai — required query params trackingId aur carrierId, header `x-amz-access-token`, response me eventHistory (eventCode, eventTime, location, shipmentType, trackingDetailCodes). Rate: 5 requests/sec. Count: Shipping v2 me count hua hai, yahan dobara count nahi hua.
- Seller-ops use case: Customer ko shipment ka live tracking status dikhana.

Related (doosri APIs me count hue, yahan repeat nahi):
- Fulfillment Outbound v2020 ka `getPackageTrackingDetails` (`GET /fba/outbound/2020-07-01/tracking`, 2/sec, burst 30) — MCF package ki tracking ke liye; poori entry section 1b me hai.
- Shipping changelogs me tracking enhancements mile hain (background only, alag operations nahi): trackingDetailCodes (forward/reverse), naya event PackageReceivedByCarrier (01 August 2025 se, status PreTransit se InTransit karta hai), India Customer Returns (CRET) tracking detail codes PickupRejectedByCustomer aur QualityChecksFailed (July 2026 se, GetRates/OneClickShipment me SWA-CRET service ke through).

---

# Uncovered / unverified

1. Fulfillment Outbound v2026-07-04 — 8 operations ke method/path/params/rates verify nahi hue: `getInvoiceHeaders`, `cancelOrder`, `updateOrderStatus`, `updatePackage`, `updateOrder`, `getOrder`, `listOrders`, `createOrder`. Reason: guide page par inke naam, regions (NA/EU/FE) aur role (Amazon Fulfillment) verify hue, lekin docs-linked v2026 model ka aage ka hissa is session me kholne par rate-limit (429) aaya tha, aur woh specific failed request dobara nahi kholi ja sakti thi. Inki entries me sirf naam se samajh likhi gayi hai, method/path ke liye "docs me detail nahi mila — unverified" likha hai.
2. Fulfillment Outbound v2020-07-01 — 2 operations ke method/path header docs ke text extraction me nahi dikhe: `createFulfillmentOrder` aur `getFulfillmentPreview`. Reason: unke reference pages par sirf body/params extract hue, method+URL header nahi. Inke body fields aur rates verify hue hain; method/path ke liye "docs me detail nahi mila — unverified" likha hai (sibling operations se base path confirm hai, lekin woh inke apne path ka saboot nahi hai).
3. Fulfillment Outbound v2020 — `deliveryOffers` ki rate me discrepancy: operation reference page par 5/sec, burst 30 hai, jabki rate-limits page par 10/sec dikha tha. Kaunsa current hai, yeh verify nahi hua — entry me dono note kiye gaye hain.
4. Merchant Fulfillment — `getEligibleShipmentServices` ki rate me discrepancy: official docs-linked model me 6/sec, burst 12 hai, jabki ek teesri-party snippet me 5/sec, burst 10 tha. Official model ka figure liya gaya hai; teesri-party figure verified nahi hai.
5. Shipping API v1 — poora operation list, paths aur rates verify nahi hue. Reason: official Amazon Shipping docs site par v1 model nahi mila, aur SP-API site par "Shipping API v1" ke liye guide/model search me nahi aaya. v1 ke koi paths guess karke nahi likhe gaye hain. (Sirf yeh pata hai ki v1 alag version tha — uske operations v2 se kaise alag hain, yeh unverified hai.)
6. Shipping API v2 — burst figures verify nahi hue (model rate ko "Default Quota" requests/sec me deta hai, burst alag se nahi). `oneClickShipment` ki rate bhi verify nahi hui (FAQ ki 5 TPS grouping me iska naam nahi hai). `getAccessPoints` ke exact query param naam, `getShipmentDocuments` ke response fields, aur `cancelShipment` ke body/response fields bhi verify nahi hue — in jagahon par "docs me detail nahi mila — unverified" likha hai.
7. Delivery by Amazon API — poora API unverified hai: koi guide page, model, operation list, method/path, role ya region official docs search me nahi mila. Sirf ek August 2025 ka news note mila hai ki iski documentation global SP-API site par aa gayi hai — woh operation-level saboot nahi hai, isliye koi endpoint yahan invent nahi kiya gaya hai.
8. Tracking API (standalone) — alag guide/model nahi mila. Verified tracking coverage sirf Shipping v2 ke `getTracking` aur Fulfillment Outbound v2020 ke `getPackageTrackingDetails` se aayi hai; koi alag standalone Tracking API operation list verify nahi hui.
9. Easy Ship aur Merchant Fulfillment ke kuch response detail fields (jaise MF `createShipment` ke body fields, MF `getAdditionalSellerInputs` ke response fields) docs ke text extraction me nahi dikhe — un jagahon par "docs me detail nahi mila — unverified" likha hai.
10. Browser rate-limit note: is session me `browser.open` par do baar upstream 429 aaya tha (ek Easy Ship reference page aur ek Fulfillment Outbound v2026 model paging par). Woh do specific failed requests dobara nahi kholi gayin — unke outcomes unknown hain, aur unko kisi source ke fail hone ya kisi option ke na hone ka saboot nahi maana gaya hai.


---

# 08 — Platform APIs (Notifications, Tokens, Sellers, Application Management, App Integrations, Support)

Source of truth: official Amazon SP-API docs, https://developer-docs.amazon.com/sp-api (guide pages + reference pages, text fetch se padhe gaye). Jo detail official docs ke text fetch me nahi mili, wahan "docs me detail nahi mila — unverified" likha hai — koi endpoint, parameter ya limit guess nahi ki gayi hai.

Endpoints audited: 15

- Notifications API v1: createDestination, createSubscription, deleteDestination, deleteSubscriptionById, getDestination, getDestinations, getSubscription, getSubscriptionById
- Tokens API v2021-03-01: createRestrictedDataToken
- Sellers API v1: getAccount, getMarketplaceParticipations
- Application Management API v2023-11-30: rotateApplicationClientSecret
- Support API v2025-02-01: getCase, listCases, listContacts
- App Integrations API: is section me official docs se koi operation verify nahi ho paya (neeche "Uncovered / unverified" dekho) — isliye count me 0 hai.

---

## 1. Notifications API (v1)

Guide ke hisab se: is API se seller/vendor apne business se judi notifications ke liye subscribe kar sakta hai, bina baar-baar poll kiye — event hote hi Amazon notification bhejta hai. Ek application, notification type aur party (seller/vendor) ke liye alag-alag payload versions ke multiple subscriptions allowed hain. Availability: Sellers and Vendors. Sandbox: Static. Saare operations ke regions guide me NA, EU, FE diye gaye hain. Reference pages par saare Notifications operations ka default usage plan 1 request/second, burst 5 dikha (jab tak neeche alag se na likha ho).

### createDestination
- Method + path: `POST /notifications/v1/destinations`
- Kya karta hai: Notifications receive karne ke liye ek destination resource banata hai (SQS ya EventBridge).
- Kaise kaam karta hai: Grantless operation hai (seller authorization ke bina, grantless scope se call hota hai). Body me do required fields hain: `resourceSpecification` (object — ek destination me sirf ek resource type use karo, sqs ya eventBridge) aur `name` (string — developer-defined naam, destination pehchanne ke liye). Rate limit: 1 req/sec, burst 5. Response shape: docs me detail nahi mila — unverified (reference page ka schema text fetch me load nahi hua).
- Seller-ops use case: Order/inventory/report jaise events ki live updates apne SQS queue ya EventBridge me lene ke liye pehla setup step.

### createSubscription
- Method + path: docs me detail nahi mila — unverified (is operation ka reference page text fetch me sirf schema ka ek tukda dikha, method/path render nahi hua — isliye method/path yahan guess karke nahi likha gaya).
- Kya karta hai: Kisi notification type ke liye subscription banata hai, taaki us type ka event hote hi destination par notification aaye.
- Kaise kaam karta hai: Regions NA, EU, FE. Required role: us notification type se judi role (guide me "the role that is associated with the notification type" likha hai — kaunsi exact role, ye notification type par depend karta hai). Request flow ke baare me reference page se ye mila: subscription ko control karne ke liye extra details di ja sakti hain — jaise `eventFilter` se sirf chune hue `marketplaceId`s ke liye notification lena, aggregation time period set karna (jaise high-frequency notifications ke liye har 5 minute me ek), aur `filterExpression` se payload ke aadhar par events filter karna; kaunsi feature milegi ye `notificationType` par depend karta hai. Required body fields, response shape aur rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Jaise hi naya order aaye, listing change ho ya report ready ho, turant apne system me alert/sync trigger karna.

### deleteDestination
- Method + path: `DELETE /notifications/v1/destinations/` (text fetch me path ke aakhir me path-parameter placeholder render nahi hua — parameter ka exact naam docs me detail nahi mila — unverified; base path itna hi fetch me dikha).
- Kya karta hai: Bataye hue destination ko delete karta hai.
- Kaise kaam karta hai: Grantless operation hai. Regions NA, EU, FE. Rate limit: 1 req/sec, burst 5. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Band ho chuki queue/EventBridge destination ko saaf karna taaki galat jagah notification na jaaye.

### deleteSubscriptionById
- Method + path: `DELETE /notifications/v1/subscriptions/` (text fetch me path ke aakhir me subscription identifier + notification type ke placeholders render nahi hue — exact path-parameter naam docs me detail nahi mila — unverified; base path itna hi fetch me dikha).
- Kya karta hai: Subscription identifier aur notification type se batayi hui subscription delete karta hai; iske baad us subscription ke liye notifications bhejna band ho jaata hai.
- Kaise kaam karta hai: Grantless operation hai, aur subscription identifier aapki application se judi kisi bhi subscription ka ho sakta hai. Regions NA, EU, FE. Rate limit: 1 req/sec, burst 5. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi event ki notification ab nahi chahiye to us subscription ko band karna.

### getDestination
- Method + path: `GET /notifications/v1/destinations/` (text fetch me path-parameter placeholder render nahi hua — exact parameter naam docs me detail nahi mila — unverified; base path itna hi fetch me dikha).
- Kya karta hai: Bataye hue destination ki jaankari deta hai.
- Kaise kaam karta hai: Grantless operation hai. Regions NA, EU, FE. Rate limit: 1 req/sec, burst 5. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Apni destination sahi bani hai ya nahi, aur uska SQS/EventBridge target kya hai, ye check karna.

### getDestinations
- Method + path: `GET /notifications/v1/destinations`
- Kya karta hai: Saare destinations ki jaankari deta hai.
- Kaise kaam karta hai: Grantless operation hai. Regions NA, EU, FE. Rate limit: 1 req/sec, burst 5. Pagination: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Apni saari notification destinations ka ek saath review karna.

### getSubscription
- Method + path: `GET /notifications/v1/subscriptions/` (text fetch me notification-type path-parameter placeholder render nahi hua — exact parameter naam docs me detail nahi mila — unverified; base path itna hi fetch me dikha).
- Kya karta hai: Bataye hue notification type aur payload version ki subscription ki jaankari deta hai.
- Kaise kaam karta hai: Regions NA, EU, FE. Required role: us notification type se judi role. `payloadVersion` optional parameter hai — na dene par latest payload version wali subscription ki jaankari milti hai. Ye tab kaam aata hai jab aapke paas subscription identifier nahi hai. Rate limit: 1 req/sec, burst 5. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Subscription ID yaad nahi ho to bhi notification type se check karna ki subscription active hai ya nahi.

### getSubscriptionById
- Method + path: `GET /notifications/v1/subscriptions/` (text fetch me path ke aakhir me placeholders render nahi hue — exact path-parameter naam docs me detail nahi mila — unverified; base path itna hi fetch me dikha).
- Kya karta hai: Bataye hue notification type ke liye ek subscription ki jaankari deta hai.
- Kaise kaam karta hai: Grantless operation hai. Regions NA, EU, FE. Rate limit: 1 req/sec, burst 5. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi khaas subscription ID ki detail dekhna, jaise debugging ke waqt.

---

## 2. Tokens API (v2021-03-01)

Guide ke hisab se: is API se Restricted Data Token (RDT) milta hai, jo customer ki PII (Personally Identifiable Information) wale restricted operations ko call karne ke liye chahiye. RDT un restricted resources ke liye banta hai jo aap specify karte ho, aur baad me wahi RDT unhi restricted operations me access token ki tarah use hota hai. Availability: Sellers and Vendors. Sandbox: Static. Legacy versions: None.

### createRestrictedDataToken
- Method + path: `POST /tokens/2021-03-01/restrictedDataToken`
- Kya karta hai: Ek ya zyada restricted resources ke liye Restricted Data Token (RDT) banata hai, taaki PII wale restricted operations call kiye ja sakein.
- Kaise kaam karta hai: Regions NA, EU, FE. Required roles (inme se kam se kam ek chahiye): Amazon Fulfillment, Buyer Communication, Buyer Solicitation, Finance and Accounting, Inventory and Order Tracking, Pricing, Product Listing, Professional Services (Restricted), Selling Partner Insights, Direct to Consumer Shipping (Restricted), Tax Invoicing (Restricted), Tax Remittance (Restricted). Body me `restrictedResources` required hai — array of objects, maximum 50 entries; har entry ek restricted resource hoti hai, yani restricted operation ka HTTP method + path, saath me `dataElements` value jo batati hai kis type ki PII chahiye. `targetApplication` optional string hai — wo application ID jisko access delegate karna hai (delegatee application ke case me). Rate limit: 1 req/sec, burst 10. Response shape: response me RDT milta hai jo baad ke restricted calls me access token ki tarah use hota hai; token expiry aur baaki response fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Buyer ka naam/address wale order ya shipment calls karne se pehle RDT lena, bina iske PII nahi milegi.

---

## 3. Sellers API (v1)

Guide ke hisab se: is API se seller account aur marketplaces ki zaroori jaankari milti hai — seller kin marketplaces me list kar sakta hai, marketplace ki default language/currency kya hai, seller ke listings suspended hain ya nahi, aur seller ki business information. Availability: Sellers only. Sandbox: Static. Legacy versions: None. Note: is API ke reference pages is session me rate limit (429) ki wajah se text fetch se nahi khul paye, isliye neeche method/path/rate limit ko unverified likha gaya hai — guess karke nahi likha gaya.

### getAccount
- Method + path: docs me detail nahi mila — unverified (reference page text fetch nahi ho paya, reason neeche "Uncovered / unverified" me hai).
- Kya karta hai: Seller account ki jaankari deta hai, saath me uske marketplaces ki detail.
- Kaise kaam karta hai: Regions: sirf EU (guide ke hisab se). Required roles (inme se kam se kam ek): Account Information Service Provider (AISP), Finance and Accounting. Guide ke hisab se response me seller account aur uske marketplaces ki jaankari hoti hai; recent update ke mutabik response me root level par `sellingPlan` parameter aur `MarketplaceParticipationList` array aata hai (purane `MarketplaceLevelAttributes` ki jagah). Request parameters, response shape, pagination aur rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Apne seller account ka profile, selling plan aur EU stores ki participation ek call me dekhna.

### getMarketplaceParticipations
- Method + path: docs me detail nahi mila — unverified (reference page text fetch nahi ho paya, reason neeche "Uncovered / unverified" me hai).
- Kya karta hai: Un marketplaces ki list deta hai jahan seller items list kar sakta hai, saath me har marketplace me seller ki participation ki jaankari.
- Kaise kaam karta hai: Regions: NA, EU, FE (jahan noted ho wahan exception ke saath). Required roles (guide ke hisab se): Product Listing aur Selling Partner Insights (saare regions me); FE ke liye extra roles: Amazon Fulfillment, Buyer Communication, Finance and Accounting, Inventory and Order Tracking, Pricing, Direct to Consumer Shipping (Restricted) — guide me in roles ke saath "(FE only)" likha hai. Response me har marketplace ka id, country code, naam, default currency/language, domain, aur participation flags (participating hai ya nahi, listings suspended hain ya nahi) hote hain; recent update ke mutabik response me seller ke store ka naam (`storeName`) bhi aata hai. Request parameters, response shape, pagination aur rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Seller kin-kin countries/stores me active hai aur kahan listings suspended hain, ye ek jhalak me dekhna.

---

## 4. Application Management API (v2023-11-30)

Guide ke hisab se: is API se registered applications ka client secret programmatically rotate (badla) ja sakta hai. Availability: Sellers and Vendors. Sandbox: Static. Legacy versions: None. Note: is operation ka reference page bhi is session me rate limit (429) ki wajah se text fetch se nahi khul paya, isliye method/path/rate limit unverified hai.

### rotateApplicationClientSecret
- Method + path: docs me detail nahi mila — unverified (reference page text fetch nahi ho paya, reason neeche "Uncovered / unverified" me hai).
- Kya karta hai: Application ka naya client secret banata hai (purane secret ko rotate karta hai).
- Kaise kaam karta hai: Regions: N/A (guide me regions ke liye "N/A" likha hai). Required roles: None — grantless operation hai. Flow (guide ke hisab se): call karne se pehle credentials receive karne ke liye ek Amazon SQS queue register karni hoti hai; call par us application ke liye naya client secret banta hai aur naya credential, purane credential ki expiry time ke saath, pehle se registered SQS queue par bheja jaata hai; purana credential expire hone se pehle application ko naya credential use karna shuru karna hota hai. Guide ki salah: expiry notification ko rotation ka trigger banao, SQS par server-side encryption enable karo aur Amazon ko queue par likhne ka access do, credentials ko application ke credential vault (jaise KMS) me rakho bina encryption ke secret pass na karo, aur production se pehle draft application par test karo. Request body fields, response shape aur rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Client secret leak ho jaaye ya routine security ke liye, bina manual console kaam ke secret badalna aur naya secret apne vault me lena.

---

## 5. App Integrations API

Is API ka official guide page is session me developer-docs.amazon.com/sp-api par locate nahi ho paya: `/sp-api/docs/app-integrations-api` aur `/sp-api/docs/app-integrations-api-v2024-04-01` dono par "Page Not Found" mila, aur site search se bhi iska official guide/reference page haath nahi laga. Isliye is API ka koi operation official docs se verify karke yahan count nahi kiya gaya hai. (Note: ek third-party Go client listing me is API (v2024-04-01) ke liye CreateNotification aur DeleteNotifications naam dikhe, lekin wo official docs nahi hai, isliye unhe audited endpoints me shamil nahi kiya gaya — ye sirf aage ki khoj ke liye hint hai, verification nahi.)

- Seller-ops use case (general, guide se unverified): docs me detail nahi mila — unverified.

---

## 6. Support API (v2025-02-01)

Guide ke hisab se: is API se selling partner apne Amazon support cases ki jaankari programmatically le sakta hai — cases list karna, kisi ek case ki detail aur status dekhna, aur Amazon support ke saath hui poori contact history (email, phone, chat communications) dekhna, jisme scheduled callback appointments aur attachments bhi shamil hain. Ye API saare Amazon stores me available hai. Availability: Sellers only. Sandbox: Static. Legacy versions: None. Note: is API ke reference pages bhi is session me rate limit (429) ki wajah se text fetch se nahi khul paye, isliye method/path/rate limit unverified hai.

### getCase
- Method + path: docs me detail nahi mila — unverified (reference page text fetch nahi ho paya, reason neeche "Uncovered / unverified" me hai).
- Kya karta hai: Kisi ek support case ki detail aur status deta hai.
- Kaise kaam karta hai: Regions NA, EU, FE. Required role: Selling Partner Support (Restricted). Request parameters, response shape aur rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Apne kisi khaas support case ki current status aur detail dekhna bina Seller Central khole.

### listCases
- Method + path: docs me detail nahi mila — unverified (reference page text fetch nahi ho paya, reason neeche "Uncovered / unverified" me hai).
- Kya karta hai: Selling partner ke support cases ki list deta hai.
- Kaise kaam karta hai: Regions NA, EU, FE. Required role: Selling Partner Support (Restricted). Filter parameters, pagination aur rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Apne saare open/pending support cases ka ek saath review karna aur follow-up decide karna.

### listContacts
- Method + path: docs me detail nahi mila — unverified (reference page text fetch nahi ho paya, reason neeche "Uncovered / unverified" me hai).
- Kya karta hai: Kisi support case ki poori contact history deta hai — Amazon support ke saath hui email, phone aur chat communications, scheduled callback appointments aur attachments ke saath.
- Kaise kaam karta hai: Regions NA, EU, FE. Required role: Selling Partner Support (Restricted). Request parameters, pagination aur rate limit: docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi case me support se kya-kya baat hui, kaunsa callback scheduled hai aur kaunse attachments lage, ye poora record dekhna.

---

## Uncovered / unverified

- Sellers API v1 (getAccount, getMarketplaceParticipations), Application Management API v2023-11-30 (rotateApplicationClientSecret) aur Support API v2025-02-01 (getCase, listCases, listContacts) ke reference pages text fetch se nahi khul paye: browser service ne 429 (rate limit) diya aur retry ke baad bhi page nahi mila. Isliye in 6 operations ke method, exact path, request parameters, response shape, pagination aur rate limits is file me unverified chhode gaye hain — inhe dobara fetch karke verify karna baaki hai. Inke guide pages (operation naam, regions, required roles, purpose) official docs se verify ho gaye hain aur upar likhe hain.
- Notifications API v1 ke createSubscription ka reference page text fetch me poora render nahi hua (sirf schema ka ek tukda dikha), isliye iska method, path, required fields, response shape aur rate limit unverified hai. Baaki 7 Notifications operations ke method/path/rate limit reference pages se verify ho gaye, lekin single-resource operations (deleteDestination, deleteSubscriptionById, getDestination, getSubscription, getSubscriptionById) me path-parameter placeholder text fetch me render nahi hua, isliye exact parameter naam unverified hai.
- Notifications, Tokens, Sellers, Application Management aur Support ke reference pages par response schemas text fetch me "Loading…" par atak gaye, isliye zyadatar operations ki poori response shape unverified hai — sirf wahi response detail likhi gayi hai jo guide/reference prose me saaf dikhi (jaise Tokens me RDT milna).
- App Integrations API: official guide/reference page is session me developer-docs.amazon.com/sp-api par nahi mila (do guessed guide slugs par "Page Not Found" aaya, site search se bhi official page haath nahi laga). Isliye is API ke operations, version, method/path, roles aur rate limits — sab unverified hain aur count me shamil nahi hain. Aage is API ko docs index ya use-case guide se dhoondhkar alag se verify karna hoga; third-party client listings ko source of truth nahi mana gaya hai.
- Kisi bhi API ke liye sandbox behaviour ki detail (static sandbox ke aage) guide pages se aage verify nahi hui — isliye sandbox ke baare me sirf guide me di hui "Static" availability likhi gayi hai.


---

# 09 — Buyer Comms: Messaging, Solicitations, Customer Feedback, Services, Promotions, Shipment Invoicing

Endpoints audited: 45

Poori list (operation names, official docs ke guide pages se):
- Messaging API v1 (13): getMessagingActionsForOrder, confirmCustomizationDetails, CreateAmazonMotors, createConfirmDeliveryDetails, createConfirmOrderDetails, createConfirmServiceDetails, createDigitalAccessKey, createLegalDisclosure, createUnexpectedProblem, CreateWarranty, GetAttributes, sendInvoice, createNegativeFeedbackRemoval
- Solicitations API v1 (2): getSolicitationActionsForOrder, createProductReviewAndSellerFeedbackSolicitation
- Customer Feedback API v2024-06-01 (7): getItemReviewTopics, getItemBrowseNode, getBrowseNodeReviewTopics, getItemReviewTrends, getBrowseNodeReviewTrends, getBrowseNodeReturnTopics, getBrowseNodeReturnTrends
- Services API v1 (17): getServiceJobs, getServiceJobByServiceJobId, addAppointmentForServiceJobByServiceJobId, rescheduleAppointmentForServiceJobByServiceJobId, assignAppointmentResources, setAppointmentFulfillmentData, createServiceDocumentUploadDestination, completeServiceJobByServiceJobId, cancelServiceJobByServiceJobId, updateSchedule, createReservation, updateReservation, cancelReservation, getAppointmentSlots, getAppointmmentSlotsByJobId, getFixedSlotCapacity, getRangeSlotCapacity
- Promotions API 2025-12-01 (3): searchPromotions, getPromotion, getSelection
- Shipment Invoicing API v0 (3): getShipmentDetails, submitInvoice, getInvoiceStatus

Source: sirf official Amazon SP-API docs, https://developer-docs.amazon.com/sp-api — har API ka guide page, uska rate-limits page (jahan mila), aur har operation ka reference page. Jo detail reference fetch me load nahi hui ya fetch fail hui, wahan "docs me detail nahi mila — unverified" likha hai. Koi endpoint, parameter ya limit guess karke nahi likha gaya hai.
Note: paths me jo `{...}` placeholder hai, woh reference page me blank/double-slash dikha tha, usko path-param description se poora kiya gaya hai. Response ke poore field lists aksar fetch me "Loading…" reh gaye, isliye response shape ko sirf utna hi likha gaya hai jitna fetch me dikha.
Auth ke baare me general note: har operation ke liye guide page me "Required roles (need at least one)" diya hai, wohi is file me role requirement hai. Uske alawa token/auth flow ka detail in guide/reference fetches me nahi mila — docs me detail nahi mila — unverified.

## Messaging API (v1)

Guide ke hisaab se: sellers only, sandbox Static, response HAL (JSON Hypertext Application Language) format me aata hai. Workflow: pehle `getMessagingActionsForOrder` se us order ke liye available message types nikalo, phir us type ke hisaab se wala operation call karo. Attachment ho to pehle Uploads API se upload destination banana padta hai (ye file us flow ka detail nahi deti — Uploads API is section ke scope me nahi hai). Har operation ka default rate limit Messaging rate-limits page ke hisaab se 1 request/sec, burst 5 hai, jab tak kisi operation ke reference page me alag na likha ho (yahan sab me 1/5 hi mila).

### getMessagingActionsForOrder
- Method + path: `GET /messaging/v1/orders/{amazonOrderId}` — poora suffix docs me detail nahi mila — unverified (reference page me base ke baad suffix render nahi hua)
- Kya karta hai: Ek order ke liye kaun-kaun se message types available hain, unki list deta hai.
- Kaise kaam karta hai: Required path param `amazonOrderId` (Amazon order identifier); required query param `marketplaceIds` (sirf ek marketplace). Response me har message type ek `actions` object me milta hai, jisme path aur query parameter(s) hote hain — usi path/param se phir message bhejne wala operation call karte hain. Response HAL format me hai. Regions: NA, EU, FE. Required role: Buyer Communication. Rate limit: 1/sec, burst 5. Pagination: docs me detail nahi mila — unverified.
- Seller-ops use case: Seller pehle ye check kare ki is order par buyer ko kaunsa message bheja ja sakta hai, phir wahi type chune.

### confirmCustomizationDetails
- Method + path: docs me detail nahi mila — unverified (reference page ka fetch rate-limit ki wajah se fail hua, isliye dobara try nahi kiya gaya)
- Kya karta hai: Messaging API v1 ka ek buyer message type hai — isse zyada purpose detail docs me detail nahi mila — unverified.
- Kaise kaam karta hai: Regions: NA, EU, FE. Required role: Buyer Communication. Rate limit (Messaging rate-limits page se): 1/sec, burst 5. Required parameters, body fields aur response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Buyer ko customization se judi baat confirm karne ke liye message bhejna (name se itna hi pata chalta hai, detail unverified hai).

### CreateAmazonMotors
- Method + path: docs me detail nahi mila — unverified (reference slug fetch Messaging v1 overview par redirect hua, operation page nahi khula)
- Kya karta hai: Messaging API v1 ka ek buyer message type hai — isse zyada purpose detail docs me detail nahi mila — unverified.
- Kaise kaam karta hai: Regions: NA, EU, FE. Required roles (kam se kam ek): Amazon Fulfillment ya Buyer Communication. Rate limit (Messaging rate-limits page se): 1/sec, burst 5. Required parameters, body fields aur response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Amazon Motors se jude order par buyer ko message bhejna (detail unverified hai).

### createConfirmDeliveryDetails
- Method + path: docs me detail nahi mila — unverified (reference page ka fetch rate-limit ki wajah se fail hua, isliye dobara try nahi kiya gaya)
- Kya karta hai: Messaging API v1 ka ek buyer message type hai — isse zyada purpose detail docs me detail nahi mila — unverified.
- Kaise kaam karta hai: Regions: NA, EU, FE. Required role: Buyer Communication. Rate limit (Messaging rate-limits page se): 1/sec, burst 5. Required parameters, body fields aur response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Buyer ko delivery details confirm karne ke liye message bhejna (detail unverified hai).

### createConfirmOrderDetails
- Method + path: `POST /messaging/v1/orders/{amazonOrderId}/messages/confirmOrderDetails`
- Kya karta hai: Order ship hone se pehle buyer se order se judi koi baat poochne ke liye message bhejta hai.
- Kaise kaam karta hai: Required path param order identifier; required query param `marketplaceIds` (sirf ek marketplace). Body me `text` string hai, length 1 se 2000 tak, sirf order completion se jude links allowed hain, HTML ya email address nahi, aur text buyer ki preferred language me hona chahiye (woh language `GetAttributes` se milti hai). Regions: NA, EU, FE. Required role: Buyer Communication. Rate limit: 1/sec, burst 5. Response HAL format me hai, poore fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Shipping se pehle buyer se order ka koi doubt clear karna, jaise address ya item se judi baat.

### createConfirmServiceDetails
- Method + path: docs me detail nahi mila — unverified (reference page ka fetch rate-limit ki wajah se fail hua, isliye dobara try nahi kiya gaya)
- Kya karta hai: Messaging API v1 ka ek buyer message type hai — isse zyada purpose detail docs me detail nahi mila — unverified.
- Kaise kaam karta hai: Regions: NA, EU, FE. Required role: Buyer Communication. Rate limit (Messaging rate-limits page se): 1/sec, burst 5. Required parameters, body fields aur response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Buyer ko service details confirm karne ke liye message bhejna (detail unverified hai).

### createDigitalAccessKey
- Method + path: `POST /messaging/v1/orders/{amazonOrderId}/messages/digitalAccessKey`
- Kya karta hai: Buyer ko woh digital access key share karne ke liye message bhejta hai jo uske order ke digital content ko use karne ke liye chahiye.
- Kaise kaam karta hai: Required path param order identifier; required query param `marketplaceIds` (sirf ek marketplace). Body me `text` string hai, length 1 se 400 tak, sirf digital access key se jude links allowed hain, HTML ya email address nahi, text buyer ki preferred language me hona chahiye (language `GetAttributes` se milti hai). Body me `attachments` array bhi ho sakta hai. Regions: NA, EU, FE. Required role: Buyer Communication. Rate limit: 1/sec, burst 5. Response shape ke poore fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Digital product/content ka access key buyer tak pahunchana.

### createLegalDisclosure
- Method + path: docs me detail nahi mila — unverified (reference page ka fetch rate-limit ki wajah se fail hua, isliye dobara try nahi kiya gaya)
- Kya karta hai: Messaging API v1 ka ek buyer message type hai — isse zyada purpose detail docs me detail nahi mila — unverified.
- Kaise kaam karta hai: Regions: NA, EU, FE. Required role: Buyer Communication. Rate limit (Messaging rate-limits page se): 1/sec, burst 5. Required parameters, body fields aur response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Buyer ko legal disclosure se juda message bhejna (detail unverified hai).

### createUnexpectedProblem
- Method + path: docs me detail nahi mila — unverified (reference page ka fetch rate-limit ki wajah se fail hua, isliye dobara try nahi kiya gaya)
- Kya karta hai: Messaging API v1 ka ek buyer message type hai — isse zyada purpose detail docs me detail nahi mila — unverified.
- Kaise kaam karta hai: Regions: NA, FE (guide me EU nahi hai — is operation me EU missing hai, baaki Messaging operations me NA, EU, FE hain). Required roles (kam se kam ek): Buyer Communication ya Product Listing. Rate limit (Messaging rate-limits page se): 1/sec, burst 5. Required parameters, body fields aur response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Order me koi unexpected problem aane par buyer ko message bhejna (detail unverified hai).

### CreateWarranty
- Method + path: `POST /messaging/v1/orders/{amazonOrderId}/messages/warranty`
- Kya karta hai: Buyer ko uske order ke purchase ki warranty information batane ke liye message bhejta hai.
- Kaise kaam karta hai: Required path param `amazonOrderId`; required query param `marketplaceIds` (array, length 1 tak, sirf ek marketplace). Body me `attachments` array ho sakta hai (attachment me text ho to buyer ki preferred language me hona chahiye, language `GetAttributes` se milti hai), `coverageStartDate` (date-time) aur `coverageEndDate` (date-time) warranty coverage ki dates ke liye. Regions: NA, EU, FE. Required role: Buyer Communication. Rate limit: 1/sec, burst 5. Response HAL format me hai, poore fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Buyer ko warranty ki coverage dates aur details bhejna.

### GetAttributes
- Method + path: `GET /messaging/v1/orders/{amazonOrderId}/attributes`
- Kya karta hai: Ek order se judi attributes wapas deta hai, jisme buyer preferences bhi shamil hain.
- Kaise kaam karta hai: Required path param `amazonOrderId`; required query param `marketplaceIds` (array, length 1 tak, sirf ek marketplace). Iska use doosre message operations me buyer ki preferred language jaanne ke liye hota hai. Regions: NA, EU, FE. Required role: Buyer Communication. Rate limit: 1/sec, burst 5. Response HAL format me hai, poore attribute fields fetch me load nahi hue — docs me detail nahi mila — unverified.
- Seller-ops use case: Message bhejne se pehle buyer ki language/preference check karna taaki message sahi language me jaye.

### sendInvoice
- Method + path: `POST /messaging/v1/orders/{amazonOrderId}/messages/invoice`
- Kya karta hai: Buyer ko invoice dene wala message bhejta hai.
- Kaise kaam karta hai: Required path param order identifier; required query param `marketplaceIds` (sirf ek marketplace). Body me `attachments` array ho sakta hai (invoice attachment ke liye). Regions: NA, EU, FE. Required role: Buyer Communication. Rate limit (Messaging rate-limits page se): 1/sec, burst 5 — is operation ke reference fetch me Usage Plan section nahi dikha, isliye rate limit rate-limits page se liya gaya hai. Response shape ke poore fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Buyer ko order ka invoice message ke through bhejna.

### createNegativeFeedbackRemoval
- Method + path: docs me detail nahi mila — unverified (reference slug fetch par "Page Not Found" mila)
- Kya karta hai: Naam se lagta hai ki negative feedback removal se juda message hai, lekin purpose detail docs me detail nahi mila — unverified.
- Kaise kaam karta hai: Ye operation Messaging API ke guide page ki operation list me NAHI hai — sirf Messaging rate-limits page ki table me iska naam aur limit milta hai. Regions aur required role: docs me detail nahi mila — unverified. Rate limit (rate-limits page se): 1/sec, burst 5. Required parameters, body fields aur response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: docs me detail nahi mila — unverified (guide list me na hone ki wajah se isko seller-ops me use karne se pehle official docs me dobara verify karna chahiye).

## Solicitations API (v1)

Guide ke hisaab se: sellers only, sandbox Static, response HAL format me hai. Solicitations non-critical hoti hain — buyer inka jawab nahi de sakta, aur ye na Seller Central ke Messaging section me dikhti hain, na buyer ke Message Center me. Ek hi call se product review aur seller feedback dono maanga ja sakta hai, template-based email ke through.

### getSolicitationActionsForOrder
- Method + path: `GET /solicitations/v1/orders/{amazonOrderId}` — poora suffix docs me detail nahi mila — unverified (reference page me base ke baad suffix render nahi hua)
- Kya karta hai: Ek order ke liye kaun-kaun se solicitation types available hain, unki list deta hai.
- Kaise kaam karta hai: Required path param order identifier; required query param `marketplaceIds` (sirf ek marketplace). Response me har solicitation type ek `actions` object me milta hai, jisme path aur query parameter(s) hote hain — usi se solicitation bhejne wala operation call karte hain. Docs ke hisaab se is waqt sirf `productReviewAndSellerFeedback` solicitation type available hai. Regions: NA, EU, FE. Required roles (kam se kam ek): Buyer Solicitation ya Product Listing. Rate limit: 1/sec, burst 5. Pagination: docs me detail nahi mila — unverified.
- Seller-ops use case: Pehle check karna ki is order par review/feedback request bheji ja sakti hai ya nahi, phir wahi request bhejna.

### createProductReviewAndSellerFeedbackSolicitation
- Method + path: `POST /solicitations/v1/orders/{amazonOrderId}/solicitations/productReviewAndSellerFeedback`
- Kya karta hai: Buyer ko ek solicitation bhejta hai jisme ek hi template email se seller feedback aur product review dono maanga jata hai.
- Kaise kaam karta hai: Required path param order identifier; required query param `marketplaceIds` (sirf ek marketplace). Docs me ye rule hai: ek order par sirf ek `productReviewAndSellerFeedback` ya ek free-form proactive message bhejo (doosri baar nahi). Body fields aur response shape fetch me load nahi hue — docs me detail nahi mila — unverified. Regions: NA, EU, FE. Required roles (kam se kam ek): Buyer Solicitation ya Product Listing. Rate limit: 1/sec, burst 5.
- Seller-ops use case: Delivered order ke baad buyer se Amazon ke template se review + seller feedback maangna, bina khud email likhe.

## Customer Feedback API (v2024-06-01)

Guide ke hisaab se: sellers aur vendors dono ke liye, sandbox Static, sirf English me available hai, data weekly refresh hota hai. Ye wahi information deta hai jo Seller Central/Vendor Central me Product Opportunity Explorer (OX) me milti hai. Review insights ASIN level aur browse node level dono par milte hain; return insights sirf browse node level par milte hain. Available stores: United States, United Kingdom, France, Italy, Germany, Spain, Japan. Guide me regions: US, ES, UK, FR, DE, IT, JP. Har operation ke liye required roles (kam se kam ek): Brand Analytics ya Selling Partner Insights.
In operations ke reference fetches me Usage Plan section nahi dikha, isliye rate limits: docs me detail nahi mila — unverified. Pagination ke params bhi fetches me nahi dikhe: docs me detail nahi mila — unverified.

### getItemReviewTopics
- Method + path: `GET /customerFeedback/2024-06-01/items/{asin}/reviews/topics`
- Kya karta hai: Ek item (ASIN) ke 10 sabse positive aur 10 sabse negative review topics wapas deta hai.
- Kaise kaam karta hai: Required path param `asin` — child ASIN hona chahiye. Required query params: `marketplaceId` aur `sortBy` — `sortBy` me `MENTIONS` (review me mention ki ginti se top topics) ya `STAR_RATING_IMPACT` (star rating par asar se top topics) hota hai. Response JSON me hai, poore fields: docs me detail nahi mila — unverified. Regions: US, ES, UK, FR, DE, IT, JP. Required roles: Brand Analytics ya Selling Partner Insights. Rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Apne product ke reviews me customers sabse zyada kis baat ki tareef ya shikayat kar rahe hain, woh jaanna aur listing/product sudharna.

### getItemBrowseNode
- Method + path: `GET /customerFeedback/2024-06-01/items/{asin}/browseNode`
- Kya karta hai: Diye gaye ASIN se juda browse node wapas deta hai.
- Kaise kaam karta hai: Required path param `asin`. Required query param `marketplaceId`. Browse node matlab browse tree me woh jagah jo navigation, product classification aur website content ke liye use hoti hai. Is browse node ko phir browse-node wale operations me use karte hain. Response JSON me hai, poore fields: docs me detail nahi mila — unverified. Regions: US, ES, UK, FR, DE, IT, JP. Required roles: Brand Analytics ya Selling Partner Insights. Rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Apne ASIN ka category/browse node nikalna taaki us category ke review/return trends dekhe ja saken.

### getBrowseNodeReviewTopics
- Method + path: `GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/reviews/topics`
- Kya karta hai: Ek browse node ke 10 sabse positive aur 10 sabse negative review topics wapas deta hai.
- Kaise kaam karta hai: Required path param `browseNodeId`. Required query params: `marketplaceId` aur `sortBy` — `sortBy` me `MENTIONS` (us browse node ke ASINs ke reviews me occurrence percentage se) ya `STAR_RATING_IMPACT` (star rating par asar se) hota hai. Response JSON me hai, poore fields: docs me detail nahi mila — unverified. Regions: US, ES, UK, FR, DE, IT, JP. Required roles: Brand Analytics ya Selling Partner Insights. Rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Poori category me customers kis baat se khush ya naraaz hain, woh dekhna aur apne product ko category trend se compare karna.

### getItemReviewTrends
- Method + path: `GET /customerFeedback/2024-06-01/items/{asin}/reviews/trends`
- Kya karta hai: Ek item ke positive aur negative review trends pichle 6 mahine ke liye wapas deta hai.
- Kaise kaam karta hai: Required path param `asin` — child ASIN input me lena hai. Required query param `marketplaceId`. Response JSON me hai, poore fields: docs me detail nahi mila — unverified. Regions: US, ES, UK, FR, DE, IT, JP. Required roles: Brand Analytics ya Selling Partner Insights. Rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Apne product ke review sentiment ka 6 mahine ka trend dekhna — sudhaar ho raha hai ya bigaad.

### getBrowseNodeReviewTrends
- Method + path: `GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/reviews/trends`
- Kya karta hai: Ek browse node ke items ke positive aur negative review trends pichle 6 mahine ke liye wapas deta hai.
- Kaise kaam karta hai: Required path param `browseNodeId`. Required query param `marketplaceId`. Response JSON me hai, poore fields: docs me detail nahi mila — unverified. Regions: US, ES, UK, FR, DE, IT, JP. Required roles: Brand Analytics ya Selling Partner Insights. Rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Category level par 6 mahine ka review trend dekhna aur apne product ka trend usse milana.

### getBrowseNodeReturnTopics
- Method + path: `GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/returns/topics`
- Kya karta hai: Ek browse node me items return karte waqt customers jo topics mention karte hain, woh wapas deta hai.
- Kaise kaam karta hai: Required path param `browseNodeId`. Required query param `marketplaceId`. Note: return insights sirf browse node level par hain, ASIN level par nahi. Response JSON me hai, poore fields: docs me detail nahi mila — unverified. Regions: US, ES, UK, FR, DE, IT, JP. Required roles: Brand Analytics ya Selling Partner Insights. Rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Category me returns ki asli wajah jaanna — size, quality, damage, galat item — aur us hisaab se listing ya quality sudharna.

### getBrowseNodeReturnTrends
- Method + path: `GET /customerFeedback/2024-06-01/browseNodes/{browseNodeId}/returns/trends`
- Kya karta hai: Ek browse node me items return karte waqt customers jo topics mention karte hain, unke trends wapas deta hai.
- Kaise kaam karta hai: Required path param `browseNodeId`. Required query param `marketplaceId`. Response JSON me hai, poore fields: docs me detail nahi mila — unverified. Regions: US, ES, UK, FR, DE, IT, JP. Required roles: Brand Analytics ya Selling Partner Insights. Rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Return reasons ka trend dekhna taaki baar-baar wapas aane wali problem ko pehle pakda ja sake.

## Services API (v1)

Guide ke hisaab se: sellers only, sandbox Static. Isse service orders lena/modify karna aur resources manage karna hota hai — service job details dekhna, appointment confirm/reschedule karna, appointment par resource assign karna, job fulfillment data set karna, resource capacity schedule set karna (jisse customer ko appointment availability dikhti hai), aur fulfillment ke baad resource performance audit karna (on-time start, appointment window me completion, no-show, fulfillment break). Har operation ke liye regions NA, EU, FE aur required role: Professional Services (Restricted) — ye restricted role hai, isliye normal seller role se nahi chalega. Guide me operations 4 categories me batte hain: Getting Service Job Data; Setting Service Job Appointments and Assigning Appointment Resources; Closing Service Jobs; Setting Service Job Resource Capacity Schedules. Guide ki category list me 13 operations hain, role list me uske alawa 4 aur operations hain (`getAppointmentSlots`, `getAppointmmentSlotsByJobId`, `getFixedSlotCapacity`, `getRangeSlotCapacity`) — is file me total 17 isi wajah se hain. Note: `getAppointmmentSlotsByJobId` ki spelling guide/reference me double-m ke saath hi hai, wahi exact rakhi gayi hai.

### getServiceJobs
- Method + path: `GET /service/v1/serviceJobs`
- Kya karta hai: Filter query ke hisaab se service jobs ki details deta hai.
- Kaise kaam karta hai: Query filters: `serviceOrderIds` (1-20), `productOrderIds` (1-20), `trackingIds` (1-20), `asins` (1-20), `requiredSkills` (1-20), `storeIds` (1-50), `serviceJobStatus` (values: NOT_SERVICED, CANCELLED, COMPLETED, PENDING_SCHEDULE, NOT_FULFILLABLE, HOLD, PAYMENT_DECLINED). Date filters: `createdAfter`/`createdBefore`, `lastUpdatedAfter`/`lastUpdatedBefore`, `scheduleStartDate`/`scheduleEndDate` (ISO 8601) — `createdAfter` aur `lastUpdatedAfter` dono ek saath dene par error aata hai, ek hi dena hai. Required query param: `marketplaceIds` (1 tak). Pagination/sorting: `pageToken` (pichli response se), `pageSize` 1-20, default 20, `sortField` aur `sortOrder`. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 10/sec, burst 40. Response JSON me hai, poore fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Kaunsi service jobs action maang rahi hain (pending schedule, hold, payment declined) woh list nikalna.

### getServiceJobByServiceJobId
- Method + path: `GET /service/v1/serviceJobs/{serviceJobId}`
- Kya karta hai: Diye gaye service job ID ki poori detail deta hai.
- Kaise kaam karta hai: Path me service job identifier hota hai (fetch me placeholder blank dikha tha). Baaki path/query params fetch me load nahi hue — docs me detail nahi mila — unverified. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 20/sec, burst 40. Response JSON me hai, poore fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Ek khaas service job ka status, appointment aur customer detail dekhna.

### addAppointmentForServiceJobByServiceJobId
- Method + path: `POST /service/v1/serviceJobs/{serviceJobId}/appointments`
- Kya karta hai: Diye gaye service job me ek appointment add karta hai.
- Kaise kaam karta hai: Path param service job identifier hai. Body me `appointmentTime` object required hai (appointment time details). Baaki body fields fetch me load nahi hue — docs me detail nahi mila — unverified. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20.
- Seller-ops use case: Service job ke liye customer ke saath naya appointment lagana.

### rescheduleAppointmentForServiceJobByServiceJobId
- Method + path: `POST /service/v1/serviceJobs/{serviceJobId}/appointments/{appointmentId}`
- Kya karta hai: Diye gaye service job ka appointment dobara schedule (reschedule) karta hai.
- Kaise kaam karta hai: Path params: service job identifier aur existing appointment identifier. Body me `appointmentTime` object required hai aur `rescheduleReasonCode` string required hai (reschedule ki wajah ka code). Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Customer ya technician ki wajah se appointment ki date/time badalni ho to use reschedule karna.

### assignAppointmentResources
- Method + path: `PUT /service/v1/serviceJobs/{serviceJobId}/appointments/{appointmentId}/resources`
- Kya karta hai: Ek service job appointment par naya resource (jaise technician) assign karta hai, ya pehle wale ko overwrite/update karta hai.
- Kaise kaam karta hai: Path params: service job identifier (ye value `getServiceJobs` se milti hai) aur active appointment identifier. Body me `resources` array of objects required hai — resources matlab woh log jo appointment fulfillment karte hain ya kar chuke hain. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 1/sec, burst 2 — Services me sabse sakht limit me se ek hai. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Kisi appointment par sahi technician assign karna ya technician badalna.

### setAppointmentFulfillmentData
- Method + path: `PUT /service/v1/serviceJobs/{serviceJobId}/appointments/{appointmentId}/fulfillment`
- Kya karta hai: Diye gaye job ID aur appointment ID se judi appointment fulfillment data update karta hai.
- Kaise kaam karta hai: Path params: service job identifier (`getServiceJobs` se) aur active appointment identifier. Body me `estimatedArrivalTime` (time range object), `fulfillmentTime` (fulfillment time details object), `appointmentResources` (array) aur `fulfillmentDocuments` (service appointment ke dauran capture kiye gaye documents ki list) ho sakte hain. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20.
- Seller-ops use case: Technician ke pahunchne ka time, kaam ka time aur kaam ke documents appointment par darj karna.

### createServiceDocumentUploadDestination
- Method + path: `POST /service/v1/documents`
- Kya karta hai: Ek document upload karne ke liye upload destination banata hai.
- Kaise kaam karta hai: Body me `contentType` string enum required hai (values: TIFF, JPG, PNG, JPEG, GIF, PDF — matlab image/tiff, image/jpg, image/png, image/jpeg, image/gif, application/pdf), `contentLength` number required hai (1 se 5242880 tak), aur `contentMD5` string hai (file ka MD5 hash, jisse transit me corruption/tampering pakdi ja sake). Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20. Response me upload destination milta hai, poore fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Service job se juda document (jaise proof of work photo ya PDF) upload karne se pehle destination banana.

### completeServiceJobByServiceJobId
- Method + path: `PUT /service/v1/serviceJobs/{serviceJobId}/completions`
- Kya karta hai: Diye gaye service job identifier wale service job ko complete karta hai.
- Kaise kaam karta hai: Path param service job identifier hai. Body/query params fetch me load nahi hue — docs me detail nahi mila — unverified. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20.
- Seller-ops use case: Kaam poora hone ke baad service job ko system me complete mark karna.

### cancelServiceJobByServiceJobId
- Method + path: `PUT /service/v1/serviceJobs/{serviceJobId}/cancellations`
- Kya karta hai: Diye gaye service job identifier wale service job ko cancel karta hai.
- Kaise kaam karta hai: Path param service job identifier hai. Body/query params fetch me load nahi hue — docs me detail nahi mila — unverified. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20.
- Seller-ops use case: Jo service job nahi ho payegi, use cancel karna.

### updateSchedule
- Method + path: `PUT /service/v1/serviceResources/{resourceId}/schedules`
- Kya karta hai: Diye gaye resource ka schedule update karta hai.
- Kaise kaam karta hai: Path param resource (store) identifier hai. Required query param `marketplaceIds` (resource jis marketplace me kaam karta hai). Body me `schedules` array of objects required hai — har entry ek `AvailabilityRecord` hai jo ek time range me resource ki capacity batata hai. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20.
- Seller-ops use case: Technician/store ki availability schedule badalna taaki customers ko sahi appointment slots dikhen.

### createReservation
- Method + path: `POST /service/v1/reservation`
- Kya karta hai: Ek reservation banata hai.
- Kaise kaam karta hai: Required query param `marketplaceIds` (resource jis marketplace me kaam karta hai). Body me `resourceId` string required hai (resource/store identifier) aur `reservation` object required hai — reservation object resource ki capacity kam karta hai (us time ko appointment availability se hata deta hai). Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20.
- Seller-ops use case: Kisi resource ka time block karna, jaise chhutti ya personal kaam ke liye, taaki us time par appointment na book ho.

### updateReservation
- Method + path: `PUT /service/v1/reservation/{reservationId}`
- Kya karta hai: Ek reservation update karta hai.
- Kaise kaam karta hai: Path param reservation identifier hai. Required query param `marketplaceIds`. Body me `resourceId` string required hai aur `reservation` object required hai. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20.
- Seller-ops use case: Pehle se banayi gayi reservation ki timing ya resource badalna.

### cancelReservation
- Method + path: `DELETE /service/v1/reservation/{reservationId}`
- Kya karta hai: Ek reservation cancel karta hai.
- Kaise kaam karta hai: Path param reservation identifier hai. Required query param `marketplaceIds`. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Block kiya gaya time wapas kholna taaki us time par appointment book ho sake.

### getAppointmentSlots
- Method + path: `GET /service/v1/appointmentSlots`
- Kya karta hai: Diye gaye service context ke hisaab se appointment slots deta hai.
- Kaise kaam karta hai: Query/body params fetch me load nahi hue — docs me detail nahi mila — unverified. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 20/sec, burst 40.
- Seller-ops use case: Customer ko dikhane ke liye khaali appointment slots nikalna.

### getAppointmmentSlotsByJobId
- Method + path: `GET /service/v1/serviceJobs/{serviceJobId}/appointmentSlots`
- Kya karta hai: Diye gaye service job ID se judi service ke liye appointment slots deta hai.
- Kaise kaam karta hai: Path param service job identifier hai. Baaki params fetch me load nahi hue — docs me detail nahi mila — unverified. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20. Note: operation naam ki spelling guide/reference me double-m (`Appointmment`) ke saath hai.
- Seller-ops use case: Ek khaas job ke liye kaunse slots available hain, woh dekhna aur customer ko slot dena.

### getFixedSlotCapacity
- Method + path: `POST /service/v1/serviceResources/{resourceId}/capacity/fixed`
- Kya karta hai: Fixed-size slots me capacity deta hai.
- Kaise kaam karta hai: Path param resource identifier hai. Required query param `marketplaceIds`. Query me `next page token` bhi hota hai (pichli response se agla page lene ke liye). Body me `capacityTypes` array (default `[SCHEDULED_CAPACITY]`), `slotDuration` number (5 ka multiple, 5 se 360 ke beech), `startDateTime` date-time required (ISO 8601) aur `endDateTime` date-time required (ISO 8601) hote hain. Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20.
- Seller-ops use case: Fixed duration ke slots (jaise 30 minute ke) me technician ki capacity dekhna aur appointment planning karna.

### getRangeSlotCapacity
- Method + path: `POST /service/v1/serviceResources/{resourceId}/capacity/range`
- Kya karta hai: Availability records jaisi format me capacity slots deta hai.
- Kaise kaam karta hai: Path param resource identifier hai. Required query param `marketplaceIds`. Query me `next page token` bhi hota hai. Body me `capacityTypes` array (default `[SCHEDULED_CAPACITY]`), `startDateTime` date-time required (ISO 8601) aur `endDateTime` date-time required (ISO 8601) hote hain — isme `slotDuration` nahi hota (fixed wale se yehi farq hai). Regions: NA, EU, FE. Required role: Professional Services (Restricted). Rate limit: 5/sec, burst 20.
- Seller-ops use case: Ek time range me resource ki capacity availability-record format me dekhna.

## Promotions API (2025-12-01)

Guide ke hisaab se: sellers ke liye, sandbox Static. Isse promotions search, retrieve aur manage karte hain — deals, coupons, price discounts aur basket-building promotions. Isse promotion status monitor karna, item selections dekhna aur validation issues pehchanna hota hai. Har operation ke liye regions NA, EU, FE aur required roles (kam se kam ek): Pricing ya Product Listing.

### searchPromotions
- Method + path: `GET /promotions/2025-12-01/promotions`
- Kya karta hai: Alag-alag criteria se promotions search aur filter karta hai, aur promotion summaries ki paginated list deta hai.
- Kaise kaam karta hai: Search/filter query params reference fetch me "Loading…" reh gaye — docs me detail nahi mila — unverified. Response paginated list hai, poore fields aur pagination token ka naam: docs me detail nahi mila — unverified. Regions: NA, EU, FE. Required roles: Pricing ya Product Listing. Rate limit: 0.1/sec, burst 4 — bahut slow hai, isliye search ko kam baar aur soch-samajh kar call karna chahiye.
- Seller-ops use case: Apni saari promotions ki list nikalna aur status ke hisaab se filter karke dekhna ki kaunsi deal/coupon chal rahi hai.

### getPromotion
- Method + path: docs me detail nahi mila — unverified (reference page ka fetch 403 access-denied se fail hua, isliye dobara try nahi kiya gaya)
- Kya karta hai: Ek khaas promotion ki comprehensive details deta hai — guide ke use-case se itna hi pata chalta hai, baaki detail docs me detail nahi mila — unverified.
- Kaise kaam karta hai: Regions: NA, EU, FE. Required roles: Pricing ya Product Listing. Path param, query params, response fields aur rate limit: docs me detail nahi mila — unverified. Note: `getSelection` ke reference me likha hai ki `revisionId` `getPromotion` ki response se milta hai, isse itna confirm hota hai ki `getPromotion` selection revisions ke saath kaam karta hai.
- Seller-ops use case: Ek promotion ki poori detail dekhna — uske items, status aur validation issues check karna (detail unverified hai).

### getSelection
- Method + path: `GET /promotions/2025-12-01/promotions/{promotionId}/selections/{selectionId}`
- Kya karta hai: Ek khaas promotion se jude 100 tak product items wapas deta hai.
- Kaise kaam karta hai: Path params: promotion ka ID aur selection ka ID. Query params: `revisionId` (getPromotion ki response se — ek promotion ke kai selection revisions ho sakte hain jab update chal raha ho, sahi revisionId dene se sahi data milta hai), `locale` (ISO 639 language code + underscore + ISO 3166-1 alpha-2 country code), `paginationToken` (agla page lene ke liye token — response me `paginationToken` tab aata hai jab results `limit` se zyada hon; poori list ke liye tab tak call karo jab tak `paginationToken` null na ho jaye; khaali pages bhi aa sakte hain), `limit` (ek page me max results), `includedData` (comma-delimited list, kaunse datasets include karne hain). Sirf `SelectionType.ITEMS` wale items supported hain, `SelectionType.CATALOG` wale nahi. Selection objects me hamesha `selectionDetails` ke saath item information hoti hai. Regions: NA, EU, FE. Required roles: Pricing ya Product Listing. Rate limit: 0.1/sec, burst 2.
- Seller-ops use case: Ek promotion me kaunse products shamil hain, woh list dekhna aur galat item ko pakadna.

## Shipment Invoicing API (v0)

Guide ke hisaab se: sellers only, sandbox Static. Ye sirf Brazil marketplace ke Fulfillment by Amazon (FBA) orders ke liye shipment invoice information retrieve karne ke kaam aata hai. Guide me saaf warning hai: ye API sirf Brazilian FBA Onsite Orders ke liye invoice submit kar sakti hai — doosre Amazon stores ya doosre fulfillment programs ke saath use nahi kar sakte. Har operation ke liye guide me regions NA aur required role: Tax Invoicing (Restricted) — ye restricted role hai. Use cases: shipment information retrieve karna, aur FBA Onsite ke liye shipment invoice submit karna. FBAOutboundShipmentStatus notification se shipment ID milta hai (Notifications API ke through).

### getShipmentDetails
- Method + path: docs me detail nahi mila — unverified (official reference slug fetch par vendor shipping wala operation khula, Brazil Shipment Invoicing wala nahi — slug collision ki wajah se is operation ka Brazil path official fetch se verify nahi ho paya; vendor wala path is file me jaanboojh kar NAHI likha gaya hai taaki galat path na phail jaye)
- Kya karta hai: Guide ke use-case se: FBA order ke liye shipment invoice information retrieve karna, jisme invoice banane ke liye chahiye wali shipment details hoti hain — baaki detail docs me detail nahi mila — unverified.
- Kaise kaam karta hai: Regions (guide se): NA. Required role: Tax Invoicing (Restricted). Scope: sirf Brazil marketplace, FBA Onsite Orders. Path param, body/query params, response shape aur rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Brazil FBA order ke liye invoice banane se pehle shipment ki zaroori details nikalna.

### submitInvoice
- Method + path: docs me detail nahi mila — unverified (official reference slug fetch par vendor Direct Fulfillment wala operation khula, Brazil Shipment Invoicing wala nahi — slug collision ki wajah se is operation ka Brazil path official fetch se verify nahi ho paya; vendor wala path is file me jaanboojh kar NAHI likha gaya hai)
- Kya karta hai: Guide ke use-case se: Brazil store me FBA Onsite ke liye ek shipment invoice submit karna — baaki detail docs me detail nahi mila — unverified.
- Kaise kaam karta hai: Regions (guide se): NA. Required role: Tax Invoicing (Restricted). Scope: sirf Brazil marketplace, FBA Onsite Orders. Body fields, response shape aur rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Brazil FBA Onsite order ka invoice Amazon ko submit karna taaki shipment process aage badhe.

### getInvoiceStatus
- Method + path: `GET /fba/outbound/brazil/v0/shipments/{shipmentId}/invoice/status`
- Kya karta hai: Diye gaye shipment ke liye invoice ka status wapas deta hai.
- Kaise kaam karta hai: Path me shipment identifier ki jagah hoti hai (reference fetch me placeholder blank dikha tha). Baaki path/query params fetch me load nahi hue — docs me detail nahi mila — unverified. Regions (guide se): NA. Required role: Tax Invoicing (Restricted). Scope: sirf Brazil marketplace, FBA Onsite Orders. Rate limit: 1.133/sec, burst 25. Response shape ke poore fields: docs me detail nahi mila — unverified.
- Seller-ops use case: Submit ki gayi invoice ka status check karna — accept hui, pending hai ya reject hui.

## Uncovered / unverified

- Messaging — `confirmCustomizationDetails`, `createConfirmDeliveryDetails`, `createConfirmServiceDetails`, `createLegalDisclosure`, `createUnexpectedProblem`: inke reference pages ka fetch browser rate-limit (429) se fail hua. Developer instruction ke hisaab se in requests ko dobara try nahi kiya gaya. Inke liye guide se regions/roles aur rate-limits page se 1/sec, burst 5 hi verified hai; method, path, params, body aur response unverified hain. `createUnexpectedProblem` me EU region guide me nahi hai, ye verified farq hai.
- Messaging — `CreateAmazonMotors`: reference slug fetch Messaging v1 overview par redirect hua, operation page nahi mila. Guide se regions/roles aur rate-limits page se limit verified hai; path/body/response unverified hain.
- Messaging — `createNegativeFeedbackRemoval`: reference slug par "Page Not Found" mila, aur ye operation guide ki operation list me bhi nahi hai — sirf rate-limits table me naam + 1/sec, burst 5 milta hai. Isliye iska hona, role, region, path — sab unverified/disputed hai. Ho sakta hai ye purana/hataya gaya operation ho; isko implement karne se pehle official docs me dobara verify karna zaroori hai.
- Messaging — `getMessagingActionsForOrder` aur Solicitations — `getSolicitationActionsForOrder`: reference page me base path ke baad ka suffix render nahi hua, isliye poora path unverified rakha gaya hai (sirf base likha hai).
- Messaging — `sendInvoice`: reference fetch me Usage Plan section nahi dikha, isliye iska 1/sec, burst 5 rate-limits page se liya gaya hai, operation page se nahi.
- Promotions — `getPromotion`: reference page ka fetch 403 access-denied se fail hua, dobara try nahi kiya gaya. Sirf guide se regions/roles verified hain; path, params, rate limit unverified hain. `searchPromotions` ke search/filter params bhi fetch me load nahi hue.
- Customer Feedback — saare 7 operations: reference fetches me Usage Plan section nahi dikha, isliye kisi ka rate limit verified nahi hai. Pagination params bhi nahi dikhe. Response ke poore field lists fetch me "Loading…" reh gaye.
- Shipment Invoicing — `getShipmentDetails` aur `submitInvoice` (Brazil wale): official reference slugs (`getshipmentdetails`, `submitinvoice`) vendor operations (Vendor Shipping / Vendor Direct Fulfillment) par khulte hain, Brazil operations par nahi. Isliye inke Brazil paths official fetch se verify nahi ho paye aur vendor paths ko galat attribution se bachane ke liye is file me likha hi nahi gaya hai. `getInvoiceStatus` ka Brazil path verified hai (1.133/sec, burst 25), jo is baat ka saboot hai ki Brazil family ka base `/fba/outbound/brazil/v0/shipments/` hai, lekin baaki do operations ke exact suffix guess karke nahi likhe gaye hain.
- Services — `getServiceJobByServiceJobId`, `getAppointmentSlots` jaise kuch operations ke params fetch me load nahi hue; wahan params unverified likhe hain. `getAppointmmentSlotsByJobId` ki spelling guide me double-m hai, wahi rakhi gayi hai — ye typo nahi, docs ki exact spelling hai.
- General — har API ke liye auth/token flow (LWA/IAM jaise steps) in guide/reference fetches me nahi mila, isliye sirf required roles likhe hain; auth detail unverified hai. Kai operations ke response schemas fetch me "Loading…" reh gaye, isliye response shape ko poora claim nahi kiya gaya hai. Koi bhi unverified field implement karne se pehle official reference page ko dobara khol kar verify karna chahiye.
- Note on counting: Messaging ko 13 gina gaya hai kyunki rate-limits page me `createNegativeFeedbackRemoval` bhi listed hai, jabki guide list me 12 hain. Agar sirf guide list gini jaye to total 44 hota hai; is file me disputed operation ko alag se flag karke total 45 rakha gaya hai.


---

Endpoints audited: 42

- Amazon Warehousing and Distribution (AWD) API (v2024-05-09): createInbound, getInbound, updateInbound, confirmInbound, cancelInbound, checkInboundEligibility, listInboundShipments, getInboundShipment, getInboundShipmentLabels, listInventory
- Replenishment API (v2022-11-07): getSellingPartnerMetrics, listOffers, listOfferMetrics
- Supply Sources API (v2020-07-01): getSupplySources, createSupplySource, getSupplySource, updateSupplySource, archiveSupplySource, updateSupplySourceStatus
- Data Kiosk API (v2023-11-15): createQuery, getQueries, getQuery, cancelQuery, getDocument
- Invoices API (v2024-06-19): getInvoicesAttributes, getInvoices, getInvoice, createInvoicesExport, getInvoicesExports, getInvoicesExport, getInvoicesDocument
- A+ Content API (v2020-11-01): searchContentDocuments, createContentDocument, getContentDocument, updateContentDocument, listContentDocumentAsinRelations, postContentDocumentAsinRelations, validateContentDocumentAsinRelations, searchContentPublishRecords, postContentDocumentApprovalSubmission, postContentDocumentSuspendSubmission
- Vehicles API (v2024-11-01): getVehicles

Source of truth: official Amazon SP-API docs, https://developer-docs.amazon.com/sp-api — har operation ka reference page https://developer-docs.amazon.com/sp-api/reference/<operation-slug> se verify kiya gaya hai. Notes Roman Hinglish me hain; operation naam, HTTP method aur path exact rakhe gaye hain.

Do notes jo saari entries par lagu hote hain:
- Path placeholders: official docs ke text fetch me kuch paths me `{id}` placeholder render nahi hua aur double slash dikha (jaise `/inboundShipments//labels`). Neeche aisi jagah placeholder usi documented path parameter ke naam se likha gaya hai (jaise `{shipmentId}`, `{orderId}`, `{contentReferenceKey}`).
- Auth / role / region: reference pages ke text fetch me per-operation role aur region tables render nahi hue, isliye har entry me role/region ke liye "docs me detail nahi mila — unverified" likha gaya hai, jab tak kisi entry me alag se guide se mili hui baat na likhi ho.
- Host: fetched reference paths me host `sellingpartnerapi-na.amazon.com` dikha. EU/FE host ke baare me is file me koi daava nahi kiya gaya hai — docs me detail nahi mila — unverified.
- Rate limit: jahan reference page par Usage Plan table mili, wahi rate/burst likha gaya hai. Jahan sirf rate-limit guide page ka snippet mila, wahan wahi likha gaya hai aur source alag se note kiya gaya hai.

---

## Amazon Warehousing and Distribution (AWD) API (v2024-05-09)

### createInbound
- Method + path: `POST /awd/2024-05-09/inboundOrders`
- Kya karta hai: Ek draft AWD inbound order banata hai, usme inbound karne wale packages ki list ke saath. Ek order se ek shipment banti hai.
- Kaise kaam karta hai: Body me `originAddress` (required, origin ya destination location ka shipping address) aur `packagesToInbound` (required, array, length ≥ 1, inbound karne wale packages ki list) dena zaroori hai. `externalReferenceId` (optional, apne system se correlate karne ke liye reference ID) aur `preferences` (optional, inbound order ke context me preferences) bhi bheje ja sakte hain. Response 201 hoti hai; response ka poora shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 1.
- Seller-ops use case: AWD warehouse me bulk stock bhejne ke liye draft inbound order banana.

### getInbound
- Method + path: `GET /awd/2024-05-09/inboundOrders/{orderId}`
- Kya karta hai: Ek AWD inbound order ki detail return karta hai.
- Kaise kaam karta hai: Path me inbound order ka ID (`orderId`) lagta hai. Reference page par note hai ki technical issues ki wajah se is operation ka response schema reference me display nahi ho sakta — isliye response shape: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 2 requests/second, burst 2.
- Seller-ops use case: Kisi AWD inbound order ki current status aur detail check karna.

### updateInbound
- Method + path: `PUT /awd/2024-05-09/inboundOrders/{orderId}`
- Kya karta hai: `DRAFT` status wale, abhi confirm na hue AWD inbound order ko update karta hai.
- Kaise kaam karta hai: Path me update karne wale order ka ID lagta hai. Update sirf `packagesToInbound`, `originAddress` aur `preferences` attributes par hota hai. Body me `orderId` aur `orderStatus` required dikhe, saath me `createdAt`, `externalReferenceId`, `destinationDetails`, `updatedAt` fields hain. Order statuses: DRAFT (naya order isi state se start hota hai), VALIDATING (update ke dauraan), CONFIRMED (confirm hote hi), CLOSED (saare associated shipments close hone par), EXPIRED (time limit me confirm na hone par), CANCELLED (cancel hone par). Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 1.
- Seller-ops use case: Confirm karne se pehle draft order ke packages ya origin address sudharna.

### confirmInbound
- Method + path: `POST /awd/2024-05-09/inboundOrders/{orderId}/confirmation`
- Kya karta hai: `DRAFT` status wale AWD inbound order ko confirm karta hai.
- Kaise kaam karta hai: Path me confirm karne wale order ka ID lagta hai. Body fields ya response shape text fetch me nahi dikhe — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 1.
- Seller-ops use case: Draft order ko final karke AWD inbound process aage badhana.

### cancelInbound
- Method + path: `POST /awd/2024-05-09/inboundOrders/{orderId}/cancellation`
- Kya karta hai: Ek AWD inbound order aur usse juda shipment cancel karta hai.
- Kaise kaam karta hai: Path me cancel karne wale order ka ID lagta hai. Body fields ya response shape text fetch me nahi dikhe — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 1.
- Seller-ops use case: Galat ya ab zaroori na raha AWD inbound order rokna.

### checkInboundEligibility
- Method + path: `POST /awd/2024-05-09/inboundEligibility`
- Kya karta hai: Batata hai ki diye gaye packages AWD inbound order ke liye eligible hain ya nahi, aur ineligible packages ke liye error detail deta hai.
- Kaise kaam karta hai: Body me `packagesToInbound` (required, array, length ≥ 1) bhejna hota hai. Reference page par note hai ki technical issues ki wajah se response schema display nahi ho sakta — isliye response shape: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 1.
- Seller-ops use case: Order banane se pehle check karna ki packages AWD me ja sakte hain ya nahi.

### listInboundShipments
- Method + path: `GET /awd/2024-05-09/inboundShipments`
- Kya karta hai: Merchant se jude saare AWD inbound shipments ka summary return karta hai, optional filters ke saath.
- Kaise kaam karta hai: Saare query parameters optional hain: `sortBy` (default UPDATED_AT), `sortOrder` (default DESCENDING, ASCENDING/DESCENDING), `shipmentStatus` se filter, `updatedAfter` / `updatedBefore` (ISO 8601, inclusive), `maxResults`, aur `nextToken` se pagination — response me `nextToken` aaye to usi arguments ke saath dobara call karo, jab tak `nextToken` null na ho jaye; khaali pages bhi aa sakte hain. Response me inbound shipment summaries ki list hoti hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 1.
- Seller-ops use case: AWD me aa rahe saare shipments ki status list dekhna aur track karna.

### getInboundShipment
- Method + path: `GET /awd/2024-05-09/inboundShipments/{shipmentId}`
- Kya karta hai: Ek AWD inbound shipment ki detail return karta hai.
- Kaise kaam karta hai: Path me shipment ka ID (`shipmentId`) lagta hai; shipment me inbound hone wale cases hote hain. Query parameter `skuQuantities`: `SHOW` par response me shipment SKU quantity detail aati hai, default `HIDE` par nahi aati. Reference page par note hai ki technical issues ki wajah se response schema display nahi ho sakta — isliye response shape: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 2 requests/second, burst 2.
- Seller-ops use case: Kisi ek AWD shipment ke andar kya aa raha hai, wo detail me dekhna.

### getInboundShipmentLabels
- Method + path: `GET /awd/2024-05-09/inboundShipments/{shipmentId}/labels`
- Kya karta hai: Diye gaye shipment ID ke box labels return karta hai.
- Kaise kaam karta hai: Ye asynchronous operation hai — path me shipment ka ID lagta hai. Query parameters: `pageType` (default PLAIN_PAPER) aur `formatType` (default PDF). Agar label status `GENERATED` hai to label download URL milti hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 2.
- Seller-ops use case: AWD shipment ke boxes par lagane wale labels download karna.

### listInventory
- Method + path: `GET /awd/2024-05-09/inventory`
- Kya karta hai: Merchant se judi AWD inventory ki list return karta hai, optional filters ke saath.
- Kaise kaam karta hai: Query parameters: `sku` se filter (seller/merchant SKU), `sortOrder` (ASCENDING/DESCENDING), `details` (`SHOW` par additional inventory detail wale summaries, default `HIDE` par sirf inventory summary totals), `nextToken` se pagination (jab tak null na ho), aur `maxResults`. Role/region: docs me detail nahi mila — unverified. Rate limit: 2 requests/second, burst 2.
- Seller-ops use case: AWD warehouse me apna stock kitna pada hai, wo dekhna.

---

## Replenishment API (v2022-11-07)

Ye API Subscribe & Save jaise replenishment programs ke metrics aur offers ke liye hai; guide ke mutabiq ye duniya bhar me wahan available hai jahan Subscribe & Save available/support hai, aur vendors aur FBA selling partners ke liye hai.

### getSellingPartnerMetrics
- Method + path: docs me detail nahi mila — unverified (reference page ke text fetch me method aur path render nahi hue; body fields neeche verified hain)
- Kya karta hai: Selling partner ke replenishment program ke past performance metrics ya aane wale 30/60/90 din ke forecast metrics return karta hai.
- Kaise kaam karta hai: Body me `marketplaceId` (required), `programTypes` (required, array, length ≥ 1) aur `timeInterval` (required, ISO 8601 date-time interval; sirf pichhle 2 saal ka data supported hai) dena hota hai. `timePeriodType` (required): PERFORMANCE (past metrics) ya FORECAST (sirf `TOTAL_SUBSCRIPTIONS_REVENUE` aur `SHIPPED_SUBSCRIPTION_UNITS` supported; forecast sirf sellers ke liye hai, vendors ke liye nahi). `aggregationFrequency` (sirf PERFORMANCE ke liye valid): DAY, WEEK, MONTH, QUARTER, YEAR; DAY ke saath interval 31 din se zyada nahi ho sakta. `metrics` (optional array; na diya jaye to saare metrics return hote hain). Forecast ke liye interval duration 30/60/90 din se exactly match karni hoti hai, warna next higher forecast din tak round up ho jata hai (jaise 59 din ka interval 30 aur 60 din ka forecast deta hai). Supported marketplaces: sellers aur vendors dono ke liye US, CA, ES, UK, FR, IT, IN, DE, JP; sirf vendors ke liye BR, AU, MX, AE, NL. Guide page ke snippet ke mutabiq is operation ke liye Brand Analytics role select karna hota hai — poori role list text fetch me nahi mili, isliye baaki roles: docs me detail nahi mila — unverified. Rate limit: docs me detail nahi mila — unverified.
- Seller-ops use case: Subscribe & Save business ka past performance aur aane wale subscription revenue ka forecast dekhna.

### listOffers
- Method + path: `POST /replenishment/2022-11-07/offers/search`
- Kya karta hai: Selling partner ke replenishment program offers ki detail return karta hai.
- Kaise kaam karta hai: Body me `filters` (required) aur `pagination` (required) dena hota hai; `sort` (key/order) optional hai. Filters me `marketplaceId` aur `programTypes` hote hain, saath me optional `asins`, `eligibilities`, `preferences` (auto-enrollment), `promotions` (Amazon-funded ya selling-partner-funded base/tiered discount), aur `skus` (sirf sellers ke liye, vendors ke liye nahi). Pagination `limit`/`offset` se hoti hai (pehla result offset 0 par). Response me offers ki list aur pagination hoti hai; har offer me ASIN, marketplaceId, programType, eligibility, SKU (sellers ke liye), vendorCodes aur offer program configuration ho sakte hain. Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 1.
- Seller-ops use case: Kaun se products Subscribe & Save offers me enrolled hain aur unki configuration kya hai, wo dekhna.

### listOfferMetrics
- Method + path: `POST /replenishment/2022-11-07/offers/metrics/search`
- Kya karta hai: Selling partner ke offers ke aggregated replenishment program metrics return karta hai.
- Kaise kaam karta hai: Body me `filters` (required), `pagination` (required) aur optional `sort` hota hai. Filters me `marketplaceId`, `programTypes`, `timeInterval` aur `timePeriodType` hote hain, saath me optional `aggregationFrequency` aur `asins`. Khaas rule: `listOfferMetrics` sirf aisa time interval support karta hai jo aggregation frequency ki ek hi unit cover kare (jaise MONTH frequency ke liye startDate se endDate ke beech 1 mahine se zyada nahi). Response me offers ke saath unke metrics (jaise active subscriptions, subscription revenue, lost revenue due to out-of-stock, 30/60/90 din ke forecast units/revenue) aur pagination hoti hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 1.
- Seller-ops use case: Har Subscribe & Save offer ka subscription performance aur revenue trend measure karna.

---

## Supply Sources API (v2020-07-01)

Supply source matlab wo jagah (warehouse/address) jahan se seller ka stock supply hota hai; is API se un sources ko banaya, dekha, update aur archive kiya jata hai.

### getSupplySources
- Method + path: `GET /supplySources/2020-07-01/supplySources`
- Kya karta hai: Supply sources ki paginated list return karta hai.
- Kaise kaam karta hai: Query parameters: `nextPageToken` (kisi specific page ke liye pagination token) aur `pageSize` (default 10, ek paginated request me kitne supply sources return karne hain). Response shape ka poora detail text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: Apne saare registered supply sources (warehouses) ki list dekhna.

### createSupplySource
- Method + path: `POST /supplySources/2020-07-01/supplySources`
- Kya karta hai: Ek naya supply source banata hai.
- Kaise kaam karta hai: Body me `supplySourceCode` (required, seller ki di hui unique supply source code), `alias` (required, is supply source ke liye custom alias) aur `address` (required, physical address object) dena hota hai. Iske aage ke body fields text fetch me poore render nahi hue — docs me detail nahi mila — unverified. Response shape: docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 2 requests/second, burst 2.
- Seller-ops use case: Naya warehouse ya supply location Amazon ko register karna.

### getSupplySource
- Method + path: `GET /supplySources/2020-07-01/supplySources/{supplySourceId}`
- Kya karta hai: Ek supply source ki detail return karta hai.
- Kaise kaam karta hai: Path me supply source ka unique identifier (`supplySourceId`, required) lagta hai. Response shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 40 requests/second, burst 40.
- Seller-ops use case: Kisi ek supply source ki saved detail verify karna.

### updateSupplySource
- Method + path: `PUT /supplySources/2020-07-01/supplySources/{supplySourceId}`
- Kya karta hai: Ek supply source ki configuration aur capabilities update karta hai.
- Kaise kaam karta hai: Path me supply source ka unique identifier lagta hai. Body me `alias` (custom alias), `configuration` ke saath timezone, aur `capabilities` (supply source ki capabilities) update hote hain. Error response me code, message aur details aate hain. Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 1.
- Seller-ops use case: Warehouse ka naam, timezone ya capability badalne par record update karna.

### archiveSupplySource
- Method + path: `DELETE /supplySources/2020-07-01/supplySources/{supplySourceId}`
- Kya karta hai: Ek supply source ko archive karke inactive bana deta hai.
- Kaise kaam karta hai: Path me supply source ka unique identifier lagta hai. Khaas baat: ye undo nahi ho sakta (cannot be undone). Role/region: docs me detail nahi mila — unverified. Rate limit: 20 requests/second, burst 20.
- Seller-ops use case: Band ho chuke warehouse ko permanently hataana (wapas nahi la sakte, isliye soch-samajh kar).

### updateSupplySourceStatus
- Method + path: `PUT /supplySources/2020-07-01/supplySources/{supplySourceId}/status`
- Kya karta hai: Ek supply source ka status update karta hai.
- Kaise kaam karta hai: Path me supply source ka unique identifier lagta hai. Body me `status` (string, enum) bhejna hota hai; enum ki exact values text fetch me render nahi hui — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 20 requests/second, burst 20.
- Seller-ops use case: Supply source ko active/inactive status me badalna bina use archive kiye.

---

## Data Kiosk API (v2023-11-15)

Ye REST API GraphQL query operations support karti hai — seller sales/traffic data, vendor analytics aur seller economics jaise datasets se custom queries chalakar bulk data nikala ja sakta hai. Har query ki retention uske fields par lage `@resultRetention` directive se tay hoti hai; multiple fields hon to sabse chhoti (minimum) retention lagti hai, aur query ke resulting documents ki retention query ki retention se match karti hai.

### createQuery
- Method + path: `POST /dataKiosk/2023-11-15/queries`
- Kya karta hai: Ek Data Kiosk query request banata hai.
- Kaise kaam karta hai: Body me `query` (required, GraphQL query; unnecessary whitespace hatane ke baad zyada se zyada 8000 characters) bhejna hota hai. Optional `paginationToken`: jab query ke multiple pages hon to ye token `Query` object ke `pagination.nextToken` field se lena hota hai, aur `query` field bhi usi `Query` object wali honi chahiye; token na ho to pehla page manga jata hai. Response me bana hua Query object milta hai (poora shape text fetch me load nahi hua — docs me detail nahi mila — unverified). Role/region: docs me detail nahi mila — unverified. Rate limit: 0.0167 requests/second, burst 15.
- Seller-ops use case: Sales, traffic ya economics par apni marzi ki custom GraphQL report chalana.

### getQueries
- Method + path: `GET /dataKiosk/2023-11-15/queries`
- Kya karta hai: Diye gaye filters se match karne wali Data Kiosk queries ki detail return karta hai.
- Kaise kaam karta hai: Query parameters: `processingStatuses` (filter list: CANCELLED — process shuru hone se pehle cancel hui; DONE — process poora; FATAL — fatal error se abort hui; IN_PROGRESS — process me hai; IN_QUEUE — abhi shuru nahi hui, kisi IN_PROGRESS query ka wait kar rahi ho sakti hai), `pageSize` (1–100, default 10), `createdSince` (default 90 din pehle, ISO 8601), `createdUntil` (default request ka time), aur `paginationToken` (agle page ke liye; token wali request me baaki saare parameters wahi hone chahiye, sirf `pageSize` badla ja sakta hai; token na ho to pehla page milta hai). Role/region: docs me detail nahi mila — unverified. Rate limit: reference page par 0.0222 requests/second, burst 10 dikha, jabki rate-limit guide ke snippet me 0.0167/15 dikha tha — dono me farq hai, isliye rate limit ko dobara verify karna chahiye.
- Seller-ops use case: Apni chalayi hui saari Data Kiosk queries ki status list dekhna.

### getQuery
- Method + path: `GET /dataKiosk/2023-11-15/queries/{queryId}`
- Kya karta hai: Diye gaye `queryId` wali query ki detail return karta hai.
- Kaise kaam karta hai: Path me query ka ID lagta hai. Response me Query object hota hai (poora shape text fetch me load nahi hua — docs me detail nahi mila — unverified). Query retention ke liye `createQuery` wali retention rule lagti hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 2 requests/second, burst 15.
- Seller-ops use case: Kisi ek report query ki status aur result ka haal check karna.

### cancelQuery
- Method + path: `DELETE /dataKiosk/2023-11-15/queries/{queryId}`
- Kya karta hai: Diye gaye `queryId` wali query cancel karta hai.
- Kaise kaam karta hai: Path me query ka ID lagta hai. Sirf non-terminal `processingStatus` wali queries cancel ho sakti hain (IN_QUEUE, IN_PROGRESS). Jo query pehle se CANCELLED hai, use cancel karna no-op hota hai (koi asar nahi). Cancel ki hui queries baad me `getQuery` aur `getQueries` calls me dikhti rehti hain. Role/region: docs me detail nahi mila — unverified. Rate limit: reference page par 0.0222 requests/second, burst 10 dikha, jabki rate-limit guide ke snippet me 2/15 dikha tha — dono me farq hai, isliye rate limit ko dobara verify karna chahiye.
- Seller-ops use case: Galat ya ab zaroori na rahi lambi report query ko beech me rokna.

### getDocument
- Method + path: `GET /dataKiosk/2023-11-15/documents/{documentId}`
- Kya karta hai: Ek Data Kiosk document ke contents retrieve karne ke liye zaroori jaankari return karta hai.
- Kaise kaam karta hai: Path me document ka ID lagta hai (path parameter ka exact naam text fetch me render nahi hua — docs me detail nahi mila — unverified, isliye placeholder naam indicative hai). Document retention ke liye `createQuery` wali retention rule lagti hai. Response shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 0.0167 requests/second, burst 15.
- Seller-ops use case: Query poori hone ke baad uska result document (bulk data file) download karne ki jaankari lena.

---

## Invoices API (v2024-06-19)

Ye `/tax/invoices/2024-06-19` path wali Invoices API hai — isme marketplace-dependent invoice schemas, invoice search, single invoice, aur invoice exports (poori invoice files) hote hain. Fields me aksar `warehouseCode` aata hai jo VendorCentral ke WarehouseSettings se lena hota hai.

### getInvoicesAttributes
- Method + path: `GET /tax/invoices/2024-06-19/attributes`
- Kya karta hai: Marketplace-dependent schemas aur unke possible values ki list return karta hai.
- Kaise kaam karta hai: Query me `marketplaceId` (required, marketplace identifier) aur optional `warehouseCode` dena hota hai. Response me wo schemas/values hote hain jinke basis par baaki invoice operations me `transactionType`, `invoiceType`, `statuses` jaise filters choose kiye jate hain. Poora response shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 1 request/second, burst 1 (rate-limit guide ke snippet se).
- Seller-ops use case: Invoice search/export se pehle ye jaanna ki is marketplace me kaun se transaction/invoice types aur statuses valid hain.

### getInvoices
- Method + path: `GET /tax/invoices/2024-06-19/invoices`
- Kya karta hai: Diye gaye filters se match karne wali invoices ki detail return karta hai.
- Kaise kaam karta hai: `marketplaceId` (required) dena zaroori hai. Filters: `dateStart` (default request se 24 ghante pehle, ISO 8601), `dateEnd` (default current date-time), `transactionIdentifierName` + `transactionIdentifierId` (dono saath me dene hote hain; `transactionIdentifierName` ke options `getInvoicesAttributes` se check karo), `transactionType`, `invoiceType`, `statuses` (array, length ≥ 1), `series` (series number), `externalInvoiceId` (match karne wala external ID, aam taur par Government Invoice ID), `warehouseCode`. Pagination `pageSize` (1–200) aur `nextToken` se hoti hai (jab tak `nextToken` null na ho; khaali pages aa sakte hain). Sorting `sortBy`/`sortOrder` (ascending/descending) se hoti hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 0.1 requests/second, burst 20 (rate-limit guide ke snippet se).
- Seller-ops use case: Kisi date range ya transaction type ki saari tax invoices list karke accounting ke liye nikaalna.

### getInvoice
- Method + path: `GET /tax/invoices/2024-06-19/invoices/{invoiceId}`
- Kya karta hai: Diye gaye invoice ki data return karta hai.
- Kaise kaam karta hai: Path me invoice ka identifier (`invoiceId`, required) aur query me `marketplaceId` (required, jis marketplace se invoice chahiye) dena hota hai; `warehouseCode` optional hai. Khaas baat: ye operation invoices data ka sirf ek subset return karta hai — poori invoice ke liye `createInvoicesExport` se export request shuru karni hoti hai. Poora response shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 2 requests/second, burst 15 (rate-limit guide ke snippet se).
- Seller-ops use case: Kisi ek invoice ki jaldi wali detail dekhna; poori file chahiye to export ka raasta lena.

### createInvoicesExport
- Method + path: docs me detail nahi mila — unverified (reference page ke text fetch me method aur path render nahi hue; body fields neeche verified hain)
- Kya karta hai: Invoices ki poori files (XML/PDF) ke liye ek export request banata hai.
- Kaise kaam karta hai: Body me `marketplaceId` (required) dena hota hai. Optional fields: `dateStart` (default request se 24 ghante pehle), `dateEnd` (default request ka time), `fileFormat` (enum: XML ya PDF), `invoiceType`, `statuses` (array, length ≥ 1), `transactionIdentifier` (object), `transactionType`, `series`, `externalInvoiceId` aur `warehouseCode`. `invoiceType`/`statuses`/`transactionType` ke options `getInvoicesAttributes` se check karne hote hain. Export banne ke baad uski detail `getInvoicesExport` se aur uski file `getInvoicesDocument` se milti hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 0.0167 requests/second, burst 1 (rate-limit guide ke snippet se).
- Seller-ops use case: Tax/accounting ke liye invoices ki poori XML/PDF files ka ek baar me export nikaalna.

### getInvoicesExports
- Method + path: `GET /tax/invoices/2024-06-19/exports`
- Kya karta hai: Diye gaye filters se match karne wale invoice exports ki detail return karta hai.
- Kaise kaam karta hai: Returned exports diye gaye marketplace se match karte hain. Filters: export creation date-time range (default 30 din pehle se lekar request ke time tak, ISO 8601), `pageSize` (1–100), `nextToken` se pagination (jab tak null na ho; khaali pages aa sakte hain), export `status`, aur `warehouseCode`. Poora response shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 0.1 requests/second, burst 20 (rate-limit guide ke snippet se).
- Seller-ops use case: Pehle banaye hue invoice exports ki list aur unki status dekhna.

### getInvoicesExport
- Method + path: `GET /tax/invoices/2024-06-19/exports/{exportId}`
- Kya karta hai: Diye gaye export ki detail return karta hai, jisme available ho to `exportDocumentId` bhi hota hai.
- Kaise kaam karta hai: Path me export ka unique identifier (`exportId`, required) lagta hai; query me optional `warehouseCode` diya ja sakta hai. `exportDocumentId` milne ke baad usi se `getInvoicesDocument` call karke file download ki jaati hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 2 requests/second, burst 15 (rate-limit guide ke snippet se).
- Seller-ops use case: Kisi ek export ka status check karna aur uski file ka document ID lena.

### getInvoicesDocument
- Method + path: `GET /tax/invoices/2024-06-19/documents/{invoicesDocumentId}`
- Kya karta hai: Invoice document ka ID aur URL return karta hai.
- Kaise kaam karta hai: Path me export document ka identifier (`invoicesDocumentId`, required) lagta hai; query me optional `warehouseCode` diya ja sakta hai. Mili hui URL se ZIP file download hoti hai, jisme corresponding `createInvoicesExport` request ki invoices hoti hain. Role/region: docs me detail nahi mila — unverified. Rate limit: 0.0167 requests/second, burst 1 (rate-limit guide ke snippet se).
- Seller-ops use case: Export ki hui invoices ki ZIP file download karke apne accounting system me dalna.

---

## A+ Content API (v2020-11-01)

Is API se selling partners apne product detail pages par rich marketing content (A+ Content) add kar sakte hain. Har operation me `marketplaceId` (jis Amazon store par A+ Content publish hona hai) zaroori hota hai. Sabhi operations ka default rate limit reference pages par 10 requests/second, burst 10 dikha (selling-partner-specific plan alag ho sakta hai).

### searchContentDocuments
- Method + path: `GET /aplus/2020-11-01/contentDocuments`
- Kya karta hai: Selling partner ko assign hue saare A+ Content documents ki list return karta hai — sirf metadata.
- Kaise kaam karta hai: Query me `marketplaceId` (required) dena hota hai. Pagination `pageToken` se hoti hai: `nextPageToken` mile to agla page lene ke liye `pageToken` ko akela parameter banakar call karo (uske saath koi aur parameter diya to call fail hogi); jab `nextPageToken` na aaye to pages khatam. `pageToken` ek operation se doosre me kaam nahi karta. Asli contents ke liye `getContentDocument` call karni hoti hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: Apne saare A+ Content documents ki list aur unki metadata dekhna.

### createContentDocument
- Method + path: `POST /aplus/2020-11-01/contentDocuments`
- Kya karta hai: Ek naya A+ Content document banata hai.
- Kaise kaam karta hai: Query me `marketplaceId` dena hota hai aur body me `contentDocument` (required object — wo enhanced content jo product detail pages par publish hoga) bhejna hota hai. Response shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: Kisi product ke liye naya rich A+ banner/story content draft banana.

### getContentDocument
- Method + path: `GET /aplus/2020-11-01/contentDocuments/{contentReferenceKey}`
- Kya karta hai: Ek A+ Content document retrieve karta hai, agar available ho.
- Kaise kaam karta hai: Path me document ka unique reference key (`contentReferenceKey`, required) lagta hai — ye permalink nahi ban sakta, future me badal sakta hai, aur A+ Content identifier se match karna zaroori nahi hai. Query me `marketplaceId` (required) aur `includedDataSet` (required array: CONTENTS — document ke contents; METADATA — document ki metadata) dena hota hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: Kisi A+ document ka poora content ya metadata dekhna/edit se pehle verify karna.

### updateContentDocument
- Method + path: `POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}`
- Kya karta hai: Ek maujooda A+ Content document update karta hai.
- Kaise kaam karta hai: Dhyaan dene wali baat — ye update operation PUT nahi, POST hai (reference page par verified). Path me `contentReferenceKey` lagta hai, query me `marketplaceId` (required) aur body me `contentDocument` (required object) bhejna hota hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: Pehle se bane A+ content me text, image ya layout badalna.

### listContentDocumentAsinRelations
- Method + path: `GET /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/asins`
- Kya karta hai: Diye gaye A+ Content document se jude ASINs ki list return karta hai, agar available ho.
- Kaise kaam karta hai: Path me `contentReferenceKey` lagta hai. Query me marketplace identifier dena hota hai; optional `includedDataSet` (METADATA dene par related ASINs metadata ke saath aate hain, warna bina metadata ke) aur optional `asinSet` (na diya jaye to document se jude saare ASINs return hote hain). Pagination `pageToken` rule wahi hai jo `searchContentDocuments` me hai (pageToken akela parameter, doosre operation me kaam nahi karta). Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: Ye dekhna ki ek A+ document kin-kin products (ASINs) par laga hua hai.

### postContentDocumentAsinRelations
- Method + path: `POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/asins`
- Kya karta hai: Diye gaye A+ Content document se jude saare ASINs ko replace karta hai.
- Kaise kaam karta hai: Path me `contentReferenceKey` lagta hai, query me marketplace identifier dena hota hai, aur body me `asinSet` (required array, ASINs ka set) bhejna hota hai. Isse ASIN add bhi ho sakte hain aur remove bhi, current set par depend karta hai. Side effect: kisi ASIN ko hatane se us ASIN se content document suspend ho jata hai. Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: Ek A+ document ko naye products par lagana ya purane products se hatana, ek hi call me.

### validateContentDocumentAsinRelations
- Method + path: `POST /aplus/2020-11-01/contentAsinValidations`
- Kya karta hai: Check karta hai ki A+ Content document diye gaye ASINs ke set par use karne ke liye valid hai ya nahi.
- Kaise kaam karta hai: Query/body me marketplace identifier, ASINs ka set aur `contentDocument` (required object) bhejna hota hai. Response me validation result aata hai (poora shape text fetch me load nahi hua — docs me detail nahi mila — unverified). Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: ASINs par content lagane se pehle hi pakadna ki wo wahan valid hai ya nahi, taaki approval me reject na ho.

### searchContentPublishRecords
- Method + path: `GET /aplus/2020-11-01/contentPublishRecords`
- Kya karta hai: A+ Content publishing records search karta hai, agar available hon.
- Kaise kaam karta hai: Query me `marketplaceId` (required) aur `asin` (required, length ≥ 10) dena hota hai. Pagination `pageToken` rule wahi hai (pageToken akela parameter, doosre operation me kaam nahi karta). Response shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: Kisi ek ASIN par A+ content kab publish hua / uska publishing record kya hai, wo dekhna.

### postContentDocumentApprovalSubmission
- Method + path: `POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/approvalSubmissions`
- Kya karta hai: Ek A+ Content document ko review, approval aur publishing ke liye submit karta hai.
- Kaise kaam karta hai: Path me `contentReferenceKey` lagta hai aur query me `marketplaceId` (required) dena hota hai. Iske baad Amazon document ko review karke approve/publish karta hai. Response shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: A+ content taiyaar hone ke baad use live karne ke liye Amazon review me bhejna.

### postContentDocumentSuspendSubmission
- Method + path: `POST /aplus/2020-11-01/contentDocuments/{contentReferenceKey}/suspendSubmissions`
- Kya karta hai: Visible A+ Content ko suspend karne ka request submit karta hai.
- Kaise kaam karta hai: Path me `contentReferenceKey` lagta hai aur query me `marketplaceId` (required) dena hota hai. Khaas baat: ye na to content document delete karta hai aur na hi ASIN relations delete karta hai — sirf visible content suspend hota hai. Response shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Role/region: docs me detail nahi mila — unverified. Rate limit: 10 requests/second, burst 10.
- Seller-ops use case: Kisi product page se A+ content turant hatana bina document ya ASIN linking khoye.

---

## Vehicles API (v2024-11-01)

Guide ke mutabiq ye Selling Partner API for Automotive hai — selling partners ko apne listed products ki compatibility jaankari dene ke liye zaroori vehicle identifiers programmatically retrieve karne ka raasta deti hai.

### getVehicles
- Method + path: `GET /catalog/2024-11-01/automotive/vehicles`
- Kya karta hai: Vehicles ki latest collection return karta hai.
- Kaise kaam karta hai: Query me `marketplaceId` (required, jis marketplace me resource operate karta hai) aur `vehicleType` (required, enum — vehicle type ka identifier; enum ki exact values text fetch me render nahi hui — docs me detail nahi mila — unverified) dena hota hai. Optional: `pageToken` (multiple pages hon to agla page fetch karne ke liye token) aur `updatedAfter` (ISO 8601 date; diya jaye to sirf wo vehicles return hote hain jo is date ke baad Amazon catalog me modify/add hue hon). Response shape text fetch me load nahi hua — docs me detail nahi mila — unverified. Dhyaan dene wali baat: guide version v2024-11-01 hai, par path me version segment `/catalog/2024-11-01/automotive/` hai — ye fetched reference page se exact hai. Role/region: docs me detail nahi mila — unverified. Rate limit: docs me detail nahi mila — unverified (reference page ke text fetch me Usage Plan table nahi dikhi; Vehicles API Rate Limits page ka outlink bhi Page Not Found par gaya).
- Seller-ops use case: Automotive products ki compatibility ke liye Amazon catalog se latest vehicle identifiers ki list sync karna (jaise parts ka fitment data banane ke liye).

---

## Uncovered / unverified

- Per-operation roles aur regions: reference pages ke text fetch me role/region tables render nahi hue, isliye is file ki kisi bhi entry me role/region ka daava nahi kiya gaya hai — har jagah "docs me detail nahi mila — unverified" likha gaya hai. Guide pages ko poora kholkar role/region verify karna abhi baaki hai (sirf Replenishment ke `getSellingPartnerMetrics` ke liye guide snippet se Brand Analytics role ka zikr mila hai).
- Method + path unverified: `getSellingPartnerMetrics` aur `createInvoicesExport` — in dono ke reference pages ke text fetch me method/path render nahi hue, sirf body fields verify hue hain. In dono ke path ka andaza lagakar nahi likha gaya hai.
- Rate limits me farq: Data Kiosk ke `getQueries` aur `cancelQuery` ke liye reference page aur rate-limit guide ke snippet me alag values mili hain (getQueries: reference 0.0222/10 vs guide snippet 0.0167/15; cancelQuery: reference 0.0222/10 vs guide snippet 2/15). In dono ko live docs par dobara verify karna chahiye.
- Vehicles API ka rate limit: reference page par Usage Plan table nahi dikhi aur Vehicles API Rate Limits page ka link Page Not Found par gaya, isliye `getVehicles` ka rate limit unverified hai. Ye bhi verify nahi ho paya ki Vehicles API me `getVehicles` ke alawa koi aur operation hai ya nahi — `getVehicle`, `searchVehicles` aur `listVehicles` slugs par Page Not Found mila, isliye is file me sirf `getVehicles` count kiya gaya hai.
- AWD completeness: AWD me outbound operations (jaise outbound order banane wale) ke liye `createOutbound`, `listInboundOrders` aur `getInboundOrder` slugs par Page Not Found mila; is file me sirf verify hue 10 operations count kiye gaye hain. Agar AWD ka koi aur operation guide me list hai to wo is file me uncovered hai.
- Invoices naam ki confusion (count me nahi liya gaya): Vendor payments wali alag API ka `submitInvoices` operation (`POST /vendor/payments/v1/invoices`, rate 10/10) aur Brazil marketplace wali Shipment Invoicing v0 API (`getShipmentDetails`, `submitInvoice`, `getInvoiceStatus`) is file me count nahi kiye gaye hain, kyunki task ki "Invoices API" ka rate-limit set (getInvoices, getInvoice, createInvoicesExport waghera) v2024-06-19 `/tax/invoices` wali API se match karta hai. Agar parent chahe to in dono ko alag section me add kiya ja sakta hai.
- Response shapes: kai operations ke liye reference page par "response cannot be displayed because of technical issues" note tha ya example load nahi hua, isliye un jagah response shape ke liye "docs me detail nahi mila — unverified" likha gaya hai.
- Ek browser text-fetch ek baar upstream 429 par fail hua tha (ek non-official index page ka paged read); us request ko dobara nahi chalaya gaya. Us failure se is file ke kisi verified operation par asar nahi pada, kyunki saare operations official reference pages se alag-alag verify kiye gaye hain.


---

# 11 — Vendor APIs (SP-API endpoint audit)

Endpoints audited: 39

> Note: Yeh count operation + version ke hisaab se hai. Jab ek hi operation naam do versions (v1 aur 2021-12-28) me alag path ke saath aata hai, to dono ko alag entry gina gaya hai, jaise task me kaha gaya tha. Source of truth: official Amazon SP-API docs (https://developer-docs.amazon.com/sp-api) — guide pages aur reference pages. Jahan reference page ka text fetch poora detail nahi dikhata tha (kuch parameter tables "Loading" par atke the), wahan woh field "docs me detail nahi mila — unverified" likha gaya hai. Koi endpoint, parameter ya limit guess nahi kiya gaya hai.

Full list of operation names covered (version ke saath):

- Vendor Direct Fulfillment Transaction Status API (v1): getTransactionStatus
- Vendor Direct Fulfillment Inventory API (v1): submitInventoryUpdate
- Vendor Direct Fulfillment Orders API (v1): getOrders, getOrder, submitAcknowledgement
- Vendor Direct Fulfillment Orders API (2021-12-28): getOrders, getOrder, submitAcknowledgement
- Vendor Direct Fulfillment Shipping API (v1): submitShippingLabelRequest, getShippingLabels, getShippingLabel, submitShipmentConfirmations, submitShipmentStatusUpdates, getPackingSlips, getPackingSlip, getCustomerInvoices, getCustomerInvoice
- Vendor Direct Fulfillment Shipping API (2021-12-28): submitShippingLabelRequest, getShippingLabels, getShippingLabel, submitShipmentConfirmations, submitShipmentStatusUpdates, getPackingSlips, getPackingSlip, getCustomerInvoices, getCustomerInvoice, createShippingLabels, createContainerLabel
- Vendor Direct Fulfillment Payments API (v1): submitInvoice
- Vendor Retail Procurement Invoices API (v1): submitInvoices
- Vendor Retail Procurement Orders API (v1): getPurchaseOrders, getPurchaseOrder, submitAcknowledgement, getPurchaseOrdersStatus
- Vendor Retail Procurement Shipments API (v1): GetShipmentDetails, GetShipmentLabels, SubmitShipments, SubmitShipmentConfirmations
- Vendor Retail Procurement Transaction Status API (v1): getTransaction

Common baatein (sab vendor APIs par lagu, jahan guide me likha hai):
- Auth: SP-API ka standard auth — Login with Amazon (LWA) access token. Restricted operations (jisme customer PII aata hai, jaise DF getOrders/getOrder, shipping labels, packing slips, customer invoices) ke liye Restricted Data Token (RDT) chahiye hota hai. Har operation ke liye RDT ki alag se confirmation docs me detail nahi mila — unverified, jahan guide ne "Restricted" role ya RDT note diya hai wahan entry me likha hai.
- Regions/roles: Har API ke guide page par diye gaye hain; har entry me wahi likha hai. Jahan guide page nahi khul paya, wahan "docs me detail nahi mila — unverified" likha hai.
- Rate limits: Default rate/burst jo reference page par tha wahi likha hai. `x-amzn-RateLimit-Limit` header se actual limit milta hai; kuch selling partners ke liye limit alag ho sakta hai.

---

## 1. Vendor Direct Fulfillment Transaction Status API

Guide version: v1 (guide page is audit ke dauran rate-limit ki wajah se dobara nahi khul paya, isliye is API ke regions/roles neeche unverified hain; reference page se path aur rate limit verify hua hai). Is API ka kaam: jo POST transactions asynchronous process hote hain (jaise submitAcknowledgement, submitShipmentConfirmations), unka final status check karna.

### getTransactionStatus (v1)
- Method + path: `GET /vendor/directFulfillment/transactions/v1/transactions/{transactionId}`
- Kya karta hai: Kisi POST transaction ka status batata hai — Processing, Success ya Failure, aur failure par error details deta hai.
- Kaise kaam karta hai: Required path parameter `transactionId` hai — wohi ID jo POST response me mili thi. Response me transaction status aur, failure ho to, error details aate hain. Docs ke use-case note ke mutabik, kuch versions me sirf "Processing" aur "Failure" status dikhte the aur 30 minute tak "Processing" rahne ka matlab success mana jata tha, "Success" status baad me support hona tha — is v1 reference page par status values ki poori list docs me detail nahi mila — unverified. Rate limit: 10 requests/sec, burst 10. Regions: docs me detail nahi mila — unverified. Required role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota (single transaction lookup hai).
- Seller-ops use case: Vendor apne acknowledgement, shipment confirmation ya invoice submission ka async result confirm kare — fail hua to correct karke dobara bheje.
- Note: Is API ka 2021-12-28 version is audit me alag entry ke roop me nahi gina gaya hai, kyunki uska path official docs se verify nahi ho paya (guide page rate-limit par fail hua aur dobara try nahi kiya gaya). Dekhein "Uncovered / unverified".

---

## 2. Vendor Direct Fulfillment Inventory API

Guide version: v1 only (koi legacy version nahi). Regions: NA, EU, FE. Required role: Direct to Consumer Shipping (Restricted). Sandbox: Static. Vendors only.

### submitInventoryUpdate (v1)
- Method + path: `POST /vendor/directFulfillment/inventory/v1/warehouses/{warehouseId}/items`
- Kya karta hai: Kisi ek warehouse ke liye inventory stock levels Amazon ko bhejta hai — partial ya full feed dono possible hai.
- Kaise kaam karta hai: Required path parameter `warehouseId` hai (jis warehouse ka inventory update karna hai). Body me `inventory` object hota hai jisme kuch ya saare items ki details hoti hain. `isFullUpdate=true` ho to poora warehouse sync hota hai — jo items feed me nahi honge unki Available Quantity zero kar di jayegi, isliye full update sirf tab use karna chahiye jab out-of-stock items ko zero karne ka aur koi tareeka na ho; warna partial update (sirf badle hue items) recommended hai, aam taur par har kuch ghante me. Response me `payload.transactionId` milta hai, jisse Transaction Status API se status check kiya ja sakta hai; fail hone par `errors` array (code, message, details) milta hai. Rate limit: 10 requests/sec, burst 10. Pagination: lagu nahi hota (ye POST feed hai).
- Seller-ops use case: Vendor apne warehouse ka live stock Amazon ko sync kare taaki oversell/stockout aur cancellation se bacha ja sake.
- Note: Body ke andar har item ke exact field names docs ke text fetch me poore nahi dikhe — docs me detail nahi mila — unverified (sirf `inventory` object ka naam aur partial/full ka concept verify hua hai).

---

## 3. Vendor Direct Fulfillment Orders API

Guide versions: Current v2021-12-28, legacy v1. Regions (dono versions): NA, EU, FE. Required role (dono versions, har operation): Direct to Consumer Shipping (Restricted). Sandbox: v2021-12-28 Dynamic, v1 Static. Vendors only. Note: Amazon label only vendors ko kuch orders me customer naam/address/phone nahi milta; customer ship-to details sirf Vendor Own Label (VOL) ya Vendor Own Carrier (VOC) par milti hain.

### getOrders (v1)
- Method + path: `GET /vendor/directFulfillment/orders/v1/purchaseOrders`
- Kya karta hai: Ek time frame me bane orders ki list deta hai, poori details ke saath ya sirf order numbers ke saath.
- Kaise kaam karta hai: Query me `createdAfter` aur `createdBefore` se time frame diya jata hai — range 7 din se zyada nahi honi chahiye, aur pichhle 6 mahine ke rolling window se orders milete hain (vendor ke API par live hone ke baad se). `includeDetails=false` ho to sirf purchase order numbers milte hain, default `true` hai to poori details milti hain. Doosre query fields: `shipFromPartyId` (warehouse identifier; na diya ho to saare warehouses ke orders), `status`, `sortOrder` (ASC/DESC, order creation date se), `nextToken` (pagination). Ye restricted operation hai, isliye RDT chahiye. Response me orders ki list aur aage ke pages ke liye `nextToken` milta hai. Rate limit: docs me detail nahi mila — unverified (v1 reference page ka alag se fetch is operation ke liye seller Orders API se collide kar gaya, isliye rate yahan guess nahi kiya gaya). Pagination: haan, `nextToken` se.
- Seller-ops use case: Vendor naye DF purchase orders ko apne ERP/order system me pull kare.
- Note: Individual reference page fetch me slug collision hua (getOrders seller Orders v0 par resolve hua), isliye v1 path aur params DF guide/use-case table se liye gaye hain — dono official docs ke pages hain.

### getOrder (v1)
- Method + path: `GET /vendor/directFulfillment/orders/v1/purchaseOrders/{purchaseOrderNumber}`
- Kya karta hai: Ek khaas purchase order ki poori detail deta hai — line items, quantity, cost ke saath.
- Kaise kaam karta hai: Required path parameter `purchaseOrderNumber` hai. Ye restricted operation hai, isliye RDT chahiye. Response me us order ka poora record milta hai. Rate limit: docs me detail nahi mila — unverified (upar wali slug-collision wajah se). Pagination: lagu nahi hota.
- Seller-ops use case: Vendor kisi ek order ko kholkar pick/pack aur acknowledgement se pehle detail verify kare.

### submitAcknowledgement (v1)
- Method + path: `POST /vendor/directFulfillment/orders/v1/acknowledgements`
- Kya karta hai: Ek ya kai orders ko ek saath acknowledge karta hai — Accept ya Reject.
- Kaise kaam karta hai: Body me acknowledgements ki list hoti hai (har order/item ke liye Accept/Reject, backorder par nayi ship/delivery date ke saath). Response me `transactionId` milta hai (async processing ke liye), jiska status Transaction Status API se check hota hai. Rate limit: docs me detail nahi mila — unverified (reference slug retail submitAcknowledgement par resolve hua, DF wala alag se verify nahi hua). Pagination: lagu nahi hota.
- Seller-ops use case: Vendor Amazon ke PO ko time par accept/reject kare taaki order cancel na ho aur vendor scorecard kharab na ho.

### getOrders (2021-12-28)
- Method + path: `GET /vendor/directFulfillment/orders/2021-12-28/purchaseOrders`
- Kya karta hai: v1 wali getOrders jaisa hi — time frame ke orders ki list, details ke saath ya sirf numbers ke saath.
- Kaise kaam karta hai: v1 jaise hi params — `createdAfter`, `createdBefore`, 7 din ki range, `includeDetails` (default true), `shipFromPartyId`, `status`, `sortOrder`, `nextToken`. Restricted operation (RDT). Rate limit: docs me detail nahi mila — unverified (2021-12-28 ke liye alag rate official reference fetch se verify nahi hua; v1 ka bhi unverified hai, isliye yahan koi number guess nahi kiya gaya). Pagination: haan, `nextToken` se.
- Seller-ops use case: Vendor naye DF orders ko current version se pull kare (yehi current version hai).

### getOrder (2021-12-28)
- Method + path: `GET /vendor/directFulfillment/orders/2021-12-28/purchaseOrders/{purchaseOrderNumber}`
- Kya karta hai: Ek khaas purchase order ki poori detail deta hai.
- Kaise kaam karta hai: Required path parameter `purchaseOrderNumber` hai. Response me order record milta hai (200 par Order schema). Rate limit: 10 requests/sec, burst 10. Restricted operation (RDT). Pagination: lagu nahi hota.
- Seller-ops use case: Vendor kisi ek order ki detail current version se verify kare.

### submitAcknowledgement (2021-12-28)
- Method + path: `POST /vendor/directFulfillment/orders/2021-12-28/acknowledgements`
- Kya karta hai: Ek ya kai orders ko Accept/Reject karta hai.
- Kaise kaam karta hai: Body me acknowledgements ki list hoti hai. Response me `transactionId` milta hai, status Transaction Status API se check hota hai. Rate limit: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor current version se PO acknowledgement bheje.

---

## 4. Vendor Direct Fulfillment Shipping API

Guide versions: Current v2021-12-28, legacy v1. Regions: NA, EU, FE (har operation ke liye guide me yahi likha hai). Required role: Direct to Consumer Shipping (Restricted) — sirf `submitShipmentConfirmations` par Amazon Fulfillment bhi ek acceptable role hai (guide me dono diye hain). Sandbox: v2021-12-28 Dynamic, v1 Static. Vendors only. Customer invoices sirf India region ke liye hain (use-case guide ka note).

### submitShippingLabelRequest (v1)
- Method + path: `POST /vendor/directFulfillment/shipping/v1/shippingLabels`
- Kya karta hai: Ek ya kai shipping label requests submit karta hai aur ek transactionId deta hai.
- Kaise kaam karta hai: Body me shipping label requests ki list hoti hai (har request me purchase order aur shipment/package ki jaankari). Response me `transactionId` milta hai, labels baad me `getShippingLabels` se milete hain. Rate limit: 10 requests/sec, burst 10. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor order ship karne se pehle Amazon se shipping label maange.

### getShippingLabels (v1)
- Method + path: `GET /vendor/directFulfillment/shipping/v1/shippingLabels`
- Kya karta hai: Filter ke hisaab se ban chuke shipping labels ki list deta hai.
- Kaise kaam karta hai: Required query parameters `createdAfter` aur `createdBefore` hain (ISO-8601, range 7 din se zyada nahi). Optional: `shipFromPartyId`, `limit` (1–100, ek call me zyada se zyada 100 labels), `sortOrder` (default ASC), `nextToken` (pagination). Ye restricted operation hai, RDT chahiye. Amazon ki salah hai ki business hours me kam se kam har ghante labels check kiye jayein. Labels apni creation date ke 90 din baad expire ho jate hain. Rate limit: 10 requests/sec, burst 10. Pagination: haan, `nextToken` se.
- Seller-ops use case: Vendor request kiye hue labels ko download/print karke parcel par lagaye.

### getShippingLabel (v1)
- Method + path: `GET /vendor/directFulfillment/shipping/v1/shippingLabels/{purchaseOrderNumber}`
- Kya karta hai: Ek khaas purchase order ka shipping label deta hai.
- Kaise kaam karta hai: Required path parameter `purchaseOrderNumber` hai. Ye restricted operation hai (RDT). Response me label ki jaankari milti hai. Rate limit: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor kisi ek order ka label dobara nikale ya verify kare.

### submitShipmentConfirmations (v1)
- Method + path: `POST /vendor/directFulfillment/shipping/v1/shipmentConfirmations`
- Kya karta hai: Ek ya kai shipment confirmations (ASN jaisi jaankari) Amazon ko bhejta hai.
- Kaise kaam karta hai: Body me `shipmentConfirmations` ki list hoti hai (har confirmation me purchase order, package/container, tracking aur ship date ki jaankari). Response me `transactionId` milta hai, status Transaction Status API se check hota hai. Rate limit: docs me detail nahi mila — unverified (is naam ka reference fetch retail version par resolve hua, DF rate alag se verify nahi hua). Pagination: lagu nahi hota.
- Seller-ops use case: Vendor order ship hone ke baad Amazon ko tracking ke saath confirmation bheje taaki customer ko tracking dikhe.

### submitShipmentStatusUpdates (v1)
- Method + path: `POST /vendor/directFulfillment/shipping/v1/shipmentStatusUpdates`
- Kya karta hai: Shipment ka transportation status update bhejta hai — sirf Vendor Own Carrier (VOC) vendors ke liye.
- Kaise kaam karta hai: Body me `shipmentStatusUpdates` ki list hoti hai (har update me trackingNumber, statusCode, reasonCode, statusDateTime waghera). Isse Amazon customer ko tab bhi visibility milti hai jab package Amazon ke network se bahar ho. Response me `transactionId` milta hai. Rate limit: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: VOC vendor apne carrier se bheje parcel ka live status Amazon/customer ko dikhaye.

### getPackingSlips (v1)
- Method + path: `GET /vendor/directFulfillment/shipping/v1/packingSlips`
- Kya karta hai: Creation date range ke hisaab se packing slips ki list deta hai.
- Kaise kaam karta hai: Query me `createdAfter`/`createdBefore` se range di jati hai (docs ke use-case ke mutabik range ka concept hai, exact max range is operation ke liye docs me detail nahi mila — unverified). Optional `shipFromPartyId` aur pagination ke liye `nextToken` ka concept hai, exact param list docs ke text fetch me poori nahi dikhi — docs me detail nahi mila — unverified. Ye restricted operation hai (RDT). Rate limit: docs me detail nahi mila — unverified. Pagination: haan, `nextToken` ke concept se (exact limit unverified).
- Seller-ops use case: Vendor parcel ke andar rakhne wala packing slip nikale.

### getPackingSlip (v1)
- Method + path: `GET /vendor/directFulfillment/shipping/v1/packingSlips/{purchaseOrderNumber}`
- Kya karta hai: Ek khaas order ka packing slip deta hai.
- Kaise kaam karta hai: Required path parameter `purchaseOrderNumber` hai. Response me Base64-encoded packing slip content milta hai (PDF/JPEG jaise format me, `contentType` ke saath). Rate limit: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor ek order ka packing slip print karke parcel me rakhe.

### getCustomerInvoices (v1)
- Method + path: `GET /vendor/directFulfillment/shipping/v1/customerInvoices`
- Kya karta hai: Filter ke hisaab se customer invoices ki list deta hai (India only).
- Kaise kaam karta hai: Query me `createdAfter`/`createdBefore` (range 7 din se zyada nahi), optional `shipFromPartyId` aur `purchaseOrderNumber` ka concept hai; exact param list docs ke text fetch me poori nahi dikhi — docs me detail nahi mila — unverified. Ye restricted operation hai (RDT). Rate limit: docs me detail nahi mila — unverified. Pagination: docs me detail nahi mila — unverified.
- Seller-ops use case: Vendor India ke customer ko diye jaane wale invoice documents nikale.

### getCustomerInvoice (v1)
- Method + path: `GET /vendor/directFulfillment/shipping/v1/customerInvoices/{purchaseOrderNumber}`
- Kya karta hai: Ek khaas order ka customer invoice deta hai (India only).
- Kaise kaam karta hai: Required path parameter `purchaseOrderNumber` hai. Response me `purchaseOrderNumber` aur Base64-encoded invoice `content` milta hai. Rate limit: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor ek order ka customer invoice print/share kare.

### submitShippingLabelRequest (2021-12-28)
- Method + path: `POST /vendor/directFulfillment/shipping/2021-12-28/shippingLabels`
- Kya karta hai: v1 jaisa hi — shipping label request karta hai aur transactionId deta hai.
- Kaise kaam karta hai: Body me shipping label requests ki list hoti hai. Response 202 par TransactionReference (transactionId) milta hai. Rate limit: 10 requests/sec, burst 10. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor current version se shipping label request kare.

### getShippingLabels (2021-12-28)
- Method + path: `GET /vendor/directFulfillment/shipping/2021-12-28/shippingLabels`
- Kya karta hai: Time frame me bane shipping labels ki list deta hai.
- Kaise kaam karta hai: Required `createdAfter`/`createdBefore` (range 7 din se zyada nahi), optional `shipFromPartyId`, `limit` (1–100), `sortOrder` (default ASC), `nextToken`. Rate limit: 10 requests/sec, burst 10. Pagination: haan, `nextToken` se.
- Seller-ops use case: Vendor current version se labels ki list nikale.

### getShippingLabel (2021-12-28)
- Method + path: `GET /vendor/directFulfillment/shipping/2021-12-28/shippingLabels/{purchaseOrderNumber}`
- Kya karta hai: Ek khaas order ka shipping label deta hai.
- Kaise kaam karta hai: Required path parameter `purchaseOrderNumber` hai. Restricted operation (RDT). Rate limit: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor current version se ek order ka label nikale.

### submitShipmentConfirmations (2021-12-28)
- Method + path: `POST /vendor/directFulfillment/shipping/2021-12-28/shipmentConfirmations`
- Kya karta hai: Ek ya kai shipment confirmations bhejta hai.
- Kaise kaam karta hai: Body me shipment confirmations ki list hoti hai. Response me transactionId milta hai. Rate limit: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor current version se shipment confirmation (ASN) bheje.

### submitShipmentStatusUpdates (2021-12-28)
- Method + path: `POST /vendor/directFulfillment/shipping/2021-12-28/shipmentStatusUpdates`
- Kya karta hai: Shipment status update bhejta hai — sirf VOC vendors ke liye.
- Kaise kaam karta hai: Body me shipment status updates ki list hoti hai. Response me transactionId milta hai. Rate limit: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: VOC vendor current version se parcel ka status update bheje.

### getPackingSlips (2021-12-28)
- Method + path: `GET /vendor/directFulfillment/shipping/2021-12-28/packingSlips`
- Kya karta hai: Date range ke packing slips ki list deta hai.
- Kaise kaam karta hai: Query me creation date range aur optional `shipFromPartyId`, pagination ke liye `nextToken` ka concept hai; exact param list aur rate docs me detail nahi mila — unverified. Restricted operation (RDT). Pagination: haan, concept ke hisaab se.
- Seller-ops use case: Vendor current version se packing slips ki list nikale.

### getPackingSlip (2021-12-28)
- Method + path: `GET /vendor/directFulfillment/shipping/2021-12-28/packingSlips/{purchaseOrderNumber}`
- Kya karta hai: Ek khaas order ka packing slip deta hai.
- Kaise kaam karta hai: Required path parameter `purchaseOrderNumber` hai. Response me Base64-encoded packing slip milta hai. Rate limit: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor current version se ek order ka packing slip nikale.

### getCustomerInvoices (2021-12-28)
- Method + path: `GET /vendor/directFulfillment/shipping/2021-12-28/customerInvoices`
- Kya karta hai: Customer invoices ki list deta hai (India only).
- Kaise kaam karta hai: Query me date range filter ka concept hai; exact params aur rate docs me detail nahi mila — unverified. Restricted operation (RDT). Pagination: docs me detail nahi mila — unverified.
- Seller-ops use case: Vendor current version se India customer invoices nikale.

### getCustomerInvoice (2021-12-28)
- Method + path: `GET /vendor/directFulfillment/shipping/2021-12-28/customerInvoices/{purchaseOrderNumber}`
- Kya karta hai: Ek khaas order ka customer invoice deta hai (India only).
- Kaise kaam karta hai: Required path parameter `purchaseOrderNumber` hai. Response me Base64-encoded invoice content milta hai. Rate limit: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor current version se ek order ka customer invoice nikale.

### createShippingLabels (2021-12-28)
- Method + path: `POST /vendor/directFulfillment/shipping/2021-12-28/shippingLabels/`
- Kya karta hai: Ek purchase order ke liye shipping labels banakar turant wapas deta hai (submit request + baad me get karne ki jagah, synchronous label creation).
- Kaise kaam karta hai: Path me purchase order number ka concept hai (reference page par body ke roop me `purchaseOrderNumber` dikha hai, exact path param placement docs ke text fetch me poora nahi dikha — docs me detail nahi mila — unverified, isliye path upar reference page par dikhe hue URL ke hisaab se likha hai). Body me required `sellingParty` aur `shipFromParty` (naam, address, tax details) aur `containers` (packages ki list) hote hain. Response me labels milte hain (submit wale flow ki tarah sirf transactionId nahi). Rate limit: 10 requests/sec, burst 10. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor label turant banakar print kare, bina do-step request/get flow ke.

### createContainerLabel (2021-12-28)
- Method + path: `POST /vendor/directFulfillment/shipping/2021-12-28/containerLabel`
- Kya karta hai: Kisi shipment package se jude container (pallet) ka label banata hai.
- Kaise kaam karta hai: Body me required `sellingParty`, `shipFromParty`, `carrierId` (enum; jaise SWA = Ship with Amazon Carrier), `vendorContainerId` (vendor ka diya hua container identifier) aur `packages` (container ke andar packages ki list) hote hain. Response me container label milta hai. Rate limit: 10 requests/sec, burst 10. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor palletized load ke har pallet par Amazon ka container label lagaye.

---

## 5. Vendor Direct Fulfillment Payments API

Guide version: v1 only (koi legacy version nahi). Regions: NA, EU, FE. Required role: Direct to Consumer Shipping (Restricted). Sandbox: Static. Vendors only.

### submitInvoice (v1)
- Method + path: `POST /vendor/directFulfillment/payments/v1/invoices`
- Kya karta hai: Vendor ke DF orders ke liye ek ya kai invoices Amazon ko bhejta hai taaki payment mile.
- Kaise kaam karta hai: Body me `invoices` array hota hai (har invoice me order, items, amounts aur tax ki jaankari). Sirf wohi items invoice karne chahiye jo confirm aur ship ho chuke hon, warna invoice Amazon ke payee system me reject ho jayega; sahi invoice bina human interaction ke process hota hai to payment jaldi milta hai. Response me `transactionId` milta hai, status Transaction Status API se check hota hai. Rate limit: 10 requests/sec, burst 10. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor shipped DF orders ka invoice submit karke payment claim kare.

---

## 6. Vendor Retail Procurement Invoices API

Guide version: v1 (Vendor Invoices API v1 reference). Is API ka guide page is audit ke dauran rate-limit ki wajah se dobara nahi khul paya, isliye regions/roles neeche unverified hain; reference page se path, body aur rate limit verify hua hai. Ye API Retail Procurement Payments ke naam se bhi jaani jati hai — DF Payments wali submitInvoice (singular) se alag hai, iska operation naam plural hai.

### submitInvoices (v1)
- Method + path: `POST /vendor/payments/v1/invoices`
- Kya karta hai: Amazon ko naye invoices submit karta hai (retail procurement ke liye).
- Kaise kaam karta hai: Body me `invoices` array hota hai — Invoice objects ki list, jo invoices ya credit notes ko represent karte hain. Response 202 par `payload.transactionId` milta hai, jisse Transaction Status API se status check kiya ja sakta hai; fail hone par `errors` array milta hai. Rate limit: 10 requests/sec, burst 10. Regions: docs me detail nahi mila — unverified. Required role: docs me detail nahi mila — unverified. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor (retail/wholesale model me) Amazon ko bulk orders ke invoices/credit notes bheje taaki payment settlement ho.

---

## 7. Vendor Retail Procurement Orders API

Guide version: v1 only (koi legacy version nahi). Regions: NA, EU, FE. Required roles (kam se kam ek): Amazon Fulfillment, Inventory and Order Tracking. Sandbox: Static. Vendors only. Is API se vendor purchase orders receive karta hai aur acknowledgement bhejkar accept/reject karta hai.

### getPurchaseOrders (v1)
- Method + path: `GET /vendor/orders/v1/purchaseOrders`
- Kya karta hai: Banaye ya badle gaye purchase orders ki list deta hai, poori details ke saath ya sirf numbers ke saath.
- Kaise kaam karta hai: Query me `createdAfter`, `createdBefore`, `changedAfter`, `changedBefore` se time frame diya jata hai — date range 7 din se zyada nahi honi chahiye, aur pichhle 6 mahine ka data pull kiya ja sakta hai. `includeDetails=false` ho to sirf purchase order numbers milte hain, default `true` hai. Doosre filters: `limit` (default 100 records), `sortOrder` (creation date se ASC/DESC), `nextToken` (pagination), `poItemState` (jaise Cancelled — cancelled items ki quantity zero dikhti hai), `isPOChanged` (default false; true ho to order place hone ke baad badle hue orders milte hain, vendor ko updated order hi fulfill karna chahiye), `purchaseOrderState`, `orderingVendorCode` (sellingParty.partyId ke barabar hona chahiye; na diya ho to vendor group ke saare vendor codes ke orders milte hain). Response me orders ki list aur `nextToken` milta hai. Rate limit: 10 requests/sec, burst 10. Pagination: haan, `nextToken` se.
- Seller-ops use case: Vendor Amazon ke naye ya badle hue bulk purchase orders ko apne system me pull kare.

### getPurchaseOrder (v1)
- Method + path: `GET /vendor/orders/v1/purchaseOrders/{purchaseOrderNumber}`
- Kya karta hai: Ek khaas purchase order ki detail deta hai.
- Kaise kaam karta hai: Required path parameter `purchaseOrderNumber` hai (reference page ka text fetch sirf `/purchaseOrders/` tak dikhata hai, path parameter ka naam operation ki description se confirm hua hai). Response me us order ka poora record milta hai. Rate limit: 10 requests/sec, burst 10. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor ek bulk PO ko kholkar items, quantity aur delivery details verify kare.

### submitAcknowledgement (v1)
- Method + path: `POST /vendor/orders/v1/acknowledgements`
- Kya karta hai: Ek ya kai purchase orders ke acknowledgements submit karta hai.
- Kaise kaam karta hai: Body me `acknowledgements` array hota hai (har acknowledgement me order aur item-level accept/reject/backorder ki jaankari). Response me transaction ki jaankari milti hai; fail hone par errors milte hain. Rate limit: 10 requests/sec, burst 10. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor bulk PO ko accept/reject/backorder karke Amazon ko confirmation bheje.

### getPurchaseOrdersStatus (v1)
- Method + path: `GET /vendor/orders/v1/purchaseOrdersStatus`
- Kya karta hai: Filters ke hisaab se purchase orders ke status deta hai.
- Kaise kaam karta hai: Date range 7 din se zyada nahi honi chahiye. Filters se statuses ki list mil sakti hai, ya `purchaseOrderNumber` dekar ek order ka status mil sakta hai. Exact filter param names docs ke text fetch me poore nahi dikhe — docs me detail nahi mila — unverified. Rate limit: 10 requests/sec, burst 10. Pagination: docs me detail nahi mila — unverified.
- Seller-ops use case: Vendor apne POs ka confirmation/receipt status track kare bina poori order detail dobara pull kiye.

---

## 8. Vendor Retail Procurement Shipments API

Guide version: v1 only (koi legacy version nahi). Sandbox: Static. Vendors only. Is API se vendor shipment se jude documents Amazon se exchange karta hai. Operation ke naam guide me capital letters me likhe hain (GetShipmentDetails, GetShipmentLabels, SubmitShipments, SubmitShipmentConfirmations) — wahi naam upar rakhe gaye hain.

### GetShipmentDetails (v1)
- Method + path: `GET /vendor/shipping/v1/shipments`
- Kya karta hai: Filter ke hisaab se shipment ki details deta hai — carrier details, shipment status, container details aur doosri shipment se judi jaankari.
- Kaise kaam karta hai: Ye list/filter wala GET hai (kisi ek shipmentId path par nahi, balki `/shipments` par filters se). Exact filter param names docs ke text fetch me poore nahi dikhe — docs me detail nahi mila — unverified. Regions: NA, EU. Required role: Amazon Fulfillment. Rate limit: 10 requests/sec, burst 10. Pagination: docs me detail nahi mila — unverified.
- Seller-ops use case: Vendor apne bulk shipments ka status, carrier aur container detail check kare.

### GetShipmentLabels (v1)
- Method + path: `GET /vendor/shipping/v1/transportLabels`
- Kya karta hai: Filters ke hisaab se small parcel shipment labels deta hai.
- Kaise kaam karta hai: Ye filter wala GET hai; exact filter param names docs ke text fetch me poore nahi dikhe — docs me detail nahi mila — unverified. Regions: NA only. Required role: Amazon Fulfillment. Rate limit: 10 requests/sec, burst 10. Pagination: docs me detail nahi mila — unverified.
- Seller-ops use case: Vendor Amazon se small parcel shipment labels generate karke print kare.

### SubmitShipments (v1)
- Method + path: `POST /vendor/shipping/v1/shipments`
- Kya karta hai: Vendor orders ke liye ek ya kai shipment requests submit karta hai (shipment request banana, update ya cancel karna isi flow ka hissa hai).
- Kaise kaam karta hai: Body me `shipments` array hota hai — ek ya kai shipments ki poori details. Response me `payload.transactionId` milta hai, jisse Transaction Status API se status check kiya ja sakta hai; fail hone par `errors` array milta hai. Regions: NA, EU. Required role: Amazon Fulfillment. Rate limit: 10 requests/sec, burst 10. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor Amazon ko bataye ki bulk order ka shipment kab, kahan se aur kaise jayega (shipment request/ASN ki shuruaat).

### SubmitShipmentConfirmations (v1)
- Method + path: `POST /vendor/shipping/v1/shipmentConfirmations`
- Kya karta hai: Vendor orders ke liye ek ya kai shipment confirmations (ASN — Advance Shipment Notifications) submit karta hai.
- Kaise kaam karta hai: Body me `shipmentConfirmations` array hota hai (ek ya kai confirmations). Response me `payload.transactionId` milta hai, status Transaction Status API se check hota hai; fail hone par `errors` array milta hai. Regions: NA, EU, FE except where noted. Required roles: Amazon Fulfillment, ya Inventory and Order Tracking (NA, FE only). Rate limit: 10 requests/sec, burst 10. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor bulk shipment dispatch hone ke baad Amazon ko ASN bheje taaki receiving aur payment process aage badhe.

---

## 9. Vendor Retail Procurement Transaction Status API

Guide version: v1 only (koi legacy version nahi). Regions: NA, EU, FE except where noted. Required roles (kam se kam ek): Amazon Fulfillment, Inventory and Order Tracking (NA, EU only). Sandbox: Dynamic. Vendors only. Note: Is API ka operation naam `getTransaction` hai — DF wale `getTransactionStatus` se alag hai, confuse na karein.

### getTransaction (v1)
- Method + path: `GET /vendor/transactions/v1/transactions/{transactionId}`
- Kya karta hai: Kisi POST transaction ka status batata hai.
- Kaise kaam karta hai: Required path parameter `transactionId` hai — wohi GUID jo POST response me `transactionId` field me mili thi (reference page ka text fetch sirf `/transactions/` tak dikhata hai, parameter ka naam operation ki description se confirm hua hai). Response me transaction ka status aur, failure ho to, error details milte hain. Rate limit: 10 requests/sec, burst 20. Pagination: lagu nahi hota.
- Seller-ops use case: Vendor apne retail POST transactions (shipment, invoice, acknowledgement) ka async result confirm kare.

---

## Uncovered / unverified

- **DF Transaction Status API ka guide page (regions/roles)**: Browser se guide page kholne par rate-limit (429) aaya; developer instruction ke hisaab se wahi request dobara nahi ki gayi, isliye is API ke regions aur required roles unverified reh gaye. Path aur rate limit (10/10) reference page se verify hua hai.
- **DF Transaction Status API ka 2021-12-28 version**: Alag entry ke roop me nahi gina gaya, kyunki uska path official docs se verify nahi ho paya. Agar future audit me is version ka guide/reference page khul jaye to is section me ek entry aur judni chahiye.
- **Retail Procurement Invoices API ka guide page (regions/roles)**: Wahi rate-limit wajah se guide page dobara nahi khola gaya; isliye regions/roles unverified hain. Path (`POST /vendor/payments/v1/invoices`), body (`invoices` array) aur rate (10/10) reference page se verify hua hai.
- **Reference-page slug collisions (official docs site par)**: Kuch operation naam do APIs me ek jaise hain, aur unke reference slug ek hi page par resolve hote hain — `getOrders` seller Orders v0 par, `submitAcknowledgement` retail version par, `submitShipmentConfirmations` retail version par. Isliye DF wale in operations ke path/params DF guide aur DF use-case guide tables se liye gaye hain (donon official docs ke pages), aur jahan DF ka alag rate verify nahi hua wahan rate unverified likha hai, guess nahi kiya gaya.
- **Kuch GET operations ke exact query param names**: Reference pages ka text fetch kuch parameter tables ko "Loading" par chhod deta hai, isliye GetShipmentDetails, GetShipmentLabels, getPurchaseOrdersStatus, DF getPackingSlips/getCustomerInvoices jaise operations ke poore param names unverified likhe gaye hain. Sirf wahi params likhe gaye hain jo guide/reference description me saaf dikhe the.
- **Kuch reference paths ka trailing slash**: Reference page kuch operations ka URL trailing slash ke saath dikhata hai (jaise getPurchaseOrder, getTransaction, createShippingLabels). Upar path me `{purchaseOrderNumber}`/`{transactionId}` wahi jagah likha gaya hai jahan operation ki description se parameter confirm hua hai; jahan description se confirm nahi hua (createShippingLabels ka purchaseOrderNumber placement), wahan unverified note diya gaya hai.
- **DF Shipping 2021-12-28 ke kuch operations ke alag rates**: v1 ke kuch operations ke rates official reference se verify hue hain (submitShippingLabelRequest, getShippingLabels, createShippingLabels, createContainerLabel = 10/10), baaki 2021-12-28 operations ke rates alag se verify nahi hue, isliye unverified likhe gaye hain — v1 ka rate 2021 par copy-paste nahi kiya gaya hai.
- **Background file**: `~/workspace/amazon-spapi-public-app/RESEARCH.md` ko sirf background ke liye dekha gaya tha; usme vendor operations ka koi section nahi mila, isliye usse koi endpoint nahi liya gaya hai.
- **Scope se bahar (jaanboojhkar nahi liya)**: Vendor Direct Fulfillment Sandbox Test Data API is task ki list me nahi tha, isliye uske operations (jaise generateOrderScenarios) is file me nahi hain.


---

# App Integrations API

Endpoints audited: 3

Operation list: createNotification, deleteNotifications, recordActionFeedback

API version: v2024-04-01. Availability: Sellers only. Sandbox: Static. Regions: NA, EU, FE. Required role (sab operations ke liye): Notifications in Seller Central.

## App Integrations API (v2024-04-01)

### createNotification
- Method + path: `POST /appIntegrations/2024-04-01/notifications`
- Kya karta hai: Seller Central me seller ko apne application ka notification dikhata hai — notification banner par message + call-to-action URL ke saath.
- Kaise kaam karta hai: Request body me templateId (required — onboard kiya hua notification template ka unique identifier), notificationParameters (required — template ke dynamic parameters), marketplaceId (encrypted marketplace identifier) bhejte ho. Response me notification ID milta hai, jo CTA URL par append hota hai taaki click track kar sako. Rate limit: 1 req/sec, burst 5. Response shape: docs me detail nahi mila — unverified (example section Loading… par atka tha).
- Seller-ops use case: Seller ko apne app ki zaroori baat (jaise action needed) Seller Central ke andar hi batana.

### deleteNotifications
- Method + path: `POST /appIntegrations/2024-04-01/notifications/deletion`
- Kya karta hai: Apne application ke galat ya outdated notifications ko Seller Central ke notifications dashboard se hatata hai.
- Kaise kaam karta hai: Request body me templateId (required) aur deletionReason (required, enum — jaise INCORRECT_CONTENT jab content galat ho, INCORRECT_RECIPIENT jab galat seller ko gaya ho) bhejte ho. Rate limit: 1 req/sec, burst 5. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Galat notification turant wapas lena taaki seller confuse na ho.

### recordActionFeedback
- Method + path: `POST /appIntegrations/2024-04-01/notifications/{notificationId}/feedback`
- Kya karta hai: Seller ne notification par kya response diya, ye record karta hai — engagement tracking ke liye.
- Kaise kaam karta hai: Path me notificationId (wo unique ID jo createNotification ke response me mili thi) aur body me feedbackActionCode (required, enum — jaise SELLER_ACTION_COMPLETED jab seller ne attached action poora kar liya ho) bhejte ho. Rate limit: 1 req/sec, burst 5. Response shape: docs me detail nahi mila — unverified.
- Seller-ops use case: Pata karna kaunse notifications par seller ne sach me action liya, taaki aage ki messaging sudhar sako.

## Uncovered / unverified
- Koi operation chhuta nahi hai — guide page par sirf ye 3 operations list hain (createNotification, deleteNotifications, recordActionFeedback).
- Response schemas: teeno reference pages par example section "Loading…" par atka, isliye response shape unverified hai.
- Note: Docs ka text fetch recordActionFeedback ka path `notifications//feedback` dikhata hai — double slash wahi jagah hai jahan {notificationId} placeholder render nahi hua; path parameter ka naam guide ke "notificationId uniquely identifies a notification" wale note se liya gaya hai.


---

# Authorization API

Endpoints audited: 1

Operation list: getAuthorizationCode

API version: v1. Ye API sirf MWS (Marketplace Web Service) se SP-API par migration ke liye hai — naye integrations isko use nahi karte.

## Authorization API (v1)

### getAuthorizationCode
- Method + path: `GET /authorization/v1/authorizationCode`
- Kya karta hai: Jo seller pehle MWS ke liye tumhe authorize kar chuka hai, uske liye Login with Amazon (LWA) authorization code deta hai — bina seller se dobara authorize karwaye. Is code ko phir LWA refresh token aur access token me exchange kar sakte ho, taaki us seller ki taraf se SP-API call kar sako.
- Kaise kaam karta hai: Ye ek grantless operation hai — iske liye seller ka refresh token nahi chahiye; LWA access token `sellingpartnerapi::migration` scope ke saath liya jata hai. Query parameters: sellingPartnerId (required — us seller ka ID jisne MWS par authorize kiya tha), developerId (required — Developer Central me register karte waqt di gayi developer ID), mwsAuthToken (required — seller ka MWS auth token). Rate limit: 1 req/sec, burst 5. Response: LWA authorization code. Regions aur required roles: docs me detail nahi mila — unverified.
- Seller-ops use case: Purane MWS-authorized seller ko dobara consent liye bina SP-API par migrate karna (developer/tool ke liye; aam seller isko seedha use nahi karta).
- Source note: Method + path Amazon ki official grantless operations table se verify hua hai; query params aur rate limit published API model snippet se liye gaye hain, kyunki is run me is operation ka dedicated SP-API reference page fetch nahi ho paya — isliye params/rate ko model-sourced samjho, docs-page-verified nahi.

## Uncovered / unverified
- Is API ka dedicated guide/reference page is run me official docs site par locate nahi ho paya (index sweep me bhi sirf Versions page se iska zikr mila tha). Isliye regions, roles aur response shape unverified hain.
- MWS ab retired hai, isliye ye operation aaj ke naye seller ke liye practical kaam ka nahi hai — sirf migration history ke liye darj hai.

