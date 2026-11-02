# JSON listings bulk feeds

This checkpoint has a staged Feeds API adapter and a durable PATCH-only worker flow. Local fixtures cover submission, compressed processing reports, per-SKU read-back and crash recovery. No live feed has been submitted or verified by this work.

## Supported surface

The `bulk_update_listings` MCP tool queues one marketplace per request and splits the request into child jobs of at most 25 messages. Message IDs and SKUs must each be unique within the complete request. The tool accepts `PATCH` messages containing top-level attribute `add`/`replace` patches. This deliberately narrower worker surface excludes merge, selective delete, full replacement and listing deletion.

The internal `BulkFeeds` adapter validates the v2 feed envelope for `UPDATE`, `PARTIAL_UPDATE`, `PATCH` and `DELETE`, with a maximum of 25,000 messages. It does not expose those broader operations as MCP tools. `UPDATE` replaces existing attribute data; callers must not treat it as a partial update. Product type attribute schemas are dynamic: the adapter requires explicit eligibility and item-validation callbacks and blocks mutations if either is absent or returns anything other than `True`.

Every stage resolves the company and active regional seller connection from `Store.identity(subject)` and `Store.connections(subject)`. Caller arguments never select a company or seller credential. The header uses that stored seller ID; `Gateway.ensure_market` checks participation. Nested marketplace selectors must match the selected marketplace. The adapter rejects duplicate message IDs, duplicate SKUs, nonfinite JSON, invalid patch shapes and overly deep or oversized content.

## Stage interfaces and state

`BulkFeeds(gateway, storage, eligibility=..., validate_item=...)` receives a seller gateway and a separate presigned storage transport. Its async methods are:

| Method | Result | Meaning |
| --- | --- | --- |
| `prepare(subject, region, marketplace_id, messages)` | `PreparedFeed` | Immutable canonical bytes, content digest, company/seller scope and message-to-SKU mapping |
| `create_document(subject, prepared, before_send=...)` | `FeedDocument` | An upload document exists; no listing submitted |
| `upload(subject, prepared, document)` | `UploadedFeed` | Those exact bytes were uploaded; no listing submitted |
| `submit(subject, prepared, uploaded, before_send=...)` | `FeedSubmission` | Amazon returned a feed ID; state is `submission_accepted` |
| `get_status(subject, prepared, submission)` | `FeedStatus` | Queue, progress or terminal processing status |
| `get_result(subject, prepared, submission, status)` | `FeedResult` | Validated processing report with per-message acceptance classification |

`PreparedFeed`, `FeedDocument`, `UploadedFeed` and `FeedSubmission` are internal trusted checkpoint objects, not caller-supplied proof of authorization. Their digest binding prevents accidental document/content mixups; it is not an Amazon idempotency key. The worker owns company-scoped idempotency, leases, checkpoint persistence and decisions to resume a stage.

The worker first sends `patchListingsItem` requests with `mode=VALIDATION_PREVIEW`; only a `VALID` response without ERROR issues permits the item to progress. Validation evidence is cached for 15 minutes by immutable message fingerprint. This uses Amazon's remote validation; it is not a separately downloaded and locally validated Product Type Definitions schema. The preview does not mutate the listing. The worker then creates a document, uploads, records submit intent, submits once, polls, parses the result and reads each accepted SKU until the submitted attribute values match.

Submission acceptance is distinct from processing acceptance. Processing acceptance means the item update is being applied. Worker success requires matching listing attributes for every accepted message, and no invalid or unknown messages. Matching attributes does not prove buyability, inventory availability or sales performance.

## Persistence and retries

The encrypted `operation_state` saga keeps document ID/digest, document and URL timestamps, upload completion, submit intent/disposition, accepted feed ID, bounded processing evidence and verified IDs. Presigned URLs stay inside the encrypted saga and are removed when the accepted feed ID is checkpointed.

Before `createFeed`, the worker checks its lease, reserves the persisted feed window, calls the write guard and checkpoints `submission_state=submitting` with `submit_intent_at`. A definite gateway `Retryable` or `Rejected` response can clear the current intent to `not_submitted`. An ambiguous response records `uncertain`; no automatic feed replay is allowed. A crash between send and obtaining the feed ID remains an operator reconciliation case. There is no provider idempotency guarantee for `createFeed`.

A known accepted feed ID resumes polling after lease recovery. A missing response/feed ID never authorizes resubmission. Known rejected messages receive `correct_before_retry`; their IDs form a correction manifest for a new authorized request. Accepted messages receive `verify_listing`. Missing/inconsistent report evidence yields `unknown/reconcile`. FATAL feeds can have applied some changes and must never be replayed wholesale.

Before submission, stale upload URLs or expired input documents are replaced only if there is no unresolved submit intent. Local conservative expiration timestamps use 270 seconds for upload URLs and two days minus one minute for input documents. Timestamps start before document creation, so network latency does not extend validity. Missing legacy timestamps trigger pre-submission renewal. An accepted feed never creates another input document.

Processing evidence is capped at 8,000 JSON bytes using the same escaped JSON representation used for encrypted state. The worker retains all message classifications/actions, aggregate counts and at most three compact issues per item and three feed issues. Error code, message and attribute text are truncated; `report_evidence_truncated` discloses the loss. SKUs are reconstructed from immutable payloads to avoid duplicating large Unicode strings in the 16 KB default vault. The full raw provider report is not retained.

## Storage boundary

`BoundedFeedStorage` creates an isolated HTTP client from an optional injected transport. It has no seller access token, Authorization header, shared cookie jar or proxy environment. It rejects redirects, non-HTTPS URLs, userinfo, fragments, unexpected ports and destinations outside the recognized AWS S3 endpoint patterns. An unsupported future Amazon storage host fails closed and needs an explicit reviewed allowlist update.

Uploads send exactly `application/json; charset=UTF-8`, matching document creation. Download streaming uses raw bytes and `Accept-Encoding: identity`; gzip is decompressed explicitly only when the document metadata declares `GZIP`. Local ceilings are 16 MiB upload/wire and 32 MiB decoded report; these are application limits, not claimed Amazon limits. Compressed bombs, truncated/concatenated gzip, duplicate JSON keys and mismapped seller/feed/message/SKU IDs are rejected. Each storage operation has a 60-second overall deadline plus HTTP connect/read timeouts. Storage transport errors use sanitized codes; presigned query strings are not returned in exceptions.

## API paths and quotas

The gateway uses fixed regional SP-API hosts and the following exact operation routes. `operation_descriptor(method, path)` exports route metadata for gateway quota reservations.

| Operation | Method and path | Published default rate / burst |
| --- | --- | --- |
| createFeedDocument | `POST /feeds/2021-06-30/documents` | 0.5 requests/s; 15 |
| createFeed | `POST /feeds/2021-06-30/feeds` | 0.0083 requests/s; 15, with JSON-specific limits |
| getFeed | `GET /feeds/2021-06-30/feeds/{feedId}` | 2 requests/s; 15 |
| getFeedDocument | `GET /feeds/2021-06-30/documents/{feedDocumentId}` | 0.0222 requests/s; 10 |

The current Feeds rate-limit table specifies five JSON feed submissions per account per five minutes and 25,000 records per submission. The May 2025 announcement describes the submission rate per region. The integration conservatively shares five submissions per five minutes across the company, including all regional seller connections, so region changes cannot multiply that local allowance. This is an application safety ceiling; production entitlement still needs verification. Ordinary `createFeed` reservation is also conservative. Provider-specific usage plans and throttles remain authoritative; quota reservation is never refunded after uncertainty.

## Remaining acceptance work

Before production, verify actual app Product Listing permission, seller consent and all intended regional participation; actual preview/feed request and result shapes; presigned S3 URL patterns and expiry; partial rejection and propagation timing; the configured encryption vault's checkpoint budget; PostgreSQL lease/window concurrency; Cloud Tasks redelivery, crash recovery, outbox delivery and poll exhaustion. No fixture proves live eligibility or a deployment.

Known scope limitations include PATCH-only worker execution, a 25-item child-job size, no full report archive, no automatic replay of unknown mutations, no operator reconciliation UI, and fixed poll limits. A pre-checkpoint crash during document creation can orphan an unused upload document; it cannot submit a listing. The tool enqueues child jobs separately, so request-level atomic fan-out is not guaranteed if a later enqueue fails.

## Official references

Checked against current primary sources on 25 October 2026:

- [Submit a feed](https://developer-docs.amazon/sp-api/docs/submit-a-feed)
- [Feeds API rate limits](https://developer-docs.amazon/sp-api/docs/feeds-api-rate-limits)
- [May 2025 JSON feed limit announcement](https://developer-docs.amazon/sp-api/changelog/update-feed-size-and-rate-limit-changes-for-the-json_listings_feed)
- [createFeedDocument](https://developer-docs.amazon/sp-api/reference/createfeeddocument), [createFeed](https://developer-docs.amazon/sp-api/reference/createfeed), [getFeed](https://developer-docs.amazon/sp-api/reference/getfeed), [getFeedDocument](https://developer-docs.amazon/sp-api/reference/getfeeddocument)
- [Amazon's listings feed schema v2](https://github.com/amzn/selling-partner-api-models/blob/main/schemas/feeds/listings-feed-schema-v2.json)
- [Amazon's processing-report schema v2](https://github.com/amzn/selling-partner-api-models/blob/main/schemas/feeds/listings-feed-processing-report-schema-v2.json)
- [Preview errors before partially updating a listing](https://developer-docs.amazon/sp-api/docs/preview-errors-before-partially-updating-a-listing)
- [Listings Items API rate limits](https://developer-docs.amazon/sp-api/docs/listings-items-api-rate-limits)
