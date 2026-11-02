# Seller-approved listing content rules

`seller_backend/listing_rules.py` maintains explicitly approved listing text. It has no language model, generated copy, competitive input, keyword discovery, translation or automatic claims. A rule authorizes a specific operation for one marketplace, SKU, product type, content attribute and language.

## Allowed behavior

Two transformations are available:

- `normalize_whitespace` collapses runs of ASCII spaces, tabs and line separators to one space and removes leading/trailing spaces. It preserves spelling, case, punctuation and all other characters.
- `approved_replacement` uses the seller's exact `approved_values` as literal text. Braces and other template-like text have no interpolation behavior. Nothing is invented from a SKU, catalog entry or external source.

The attribute allowlist is `item_name`, `bullet_point`, `product_description`. Price, inventory, identifiers, relationships, keywords and competitive attributes are excluded. A replacement must match the number of currently selected values; the module does not add or delete bullets. Missing selectors, unexpected cardinality or non-text values cause a skipped plan.

Local conservative limits are 200 characters for a name, 500 per bullet and 2,000 for a description, with at most ten bullets. These are application limits, not universal Amazon category rules. The module never truncates listing content to fit. Amazon validation remains required for the seller, product type and marketplace.

The pure planner copies the attribute array and changes only `value` fields whose `marketplace_id` and `language_tag` exactly match the rule. Other entries and selector fields remain intact. The current gateway rejects cross-marketplace values in a patch, so the scheduler skips an attribute array containing another marketplace rather than removing its values. Same-market values for other languages are preserved. Selector-aware multi-market patch reconciliation is future work.

## Rule schema

`ListingRule` rejects unknown fields, including caller-supplied company or credentials.

| Field | Meaning |
| --- | --- |
| `region` | `NA`, `EU` or `FE` |
| `marketplace_id` | Explicit Amazon marketplace identifier |
| `sku`, `product_type` | Exact seller SKU and Amazon product type |
| `attribute` | One of the three allowed content attributes |
| `language_tag` | Explicit selector such as `en_US`; no inferred language |
| `transform` | `normalize_whitespace` or `approved_replacement` |
| `approved_values` | Required literal list for replacement; absent for whitespace normalization |
| `enabled` | Rule-level switch, default true |
| `interval_seconds` | Between 300 and 86,400; default 3,600 |

Example configuration:

```json
{
  "region": "NA",
  "marketplace_id": "ATVPDKIKX0DER",
  "sku": "SELLER-SKU",
  "product_type": "PRODUCT",
  "attribute": "item_name",
  "language_tag": "en_US",
  "transform": "approved_replacement",
  "approved_values": ["Exact text approved by the seller"],
  "enabled": true,
  "interval_seconds": 3600
}
```

This is a standing authorization for that exact transformation. A rule version changes whenever it is saved or its enabled switch changes. The same transaction also rotates the company's policy version, invalidating already queued autonomous jobs before their next write-intent guard. Both operations lock the company before the rule, matching the worker's policy-lock ordering. Company and regional seller authority come from Store, not this configuration.

## Persistence and scheduler integration

The module exports its own `listing_metadata` and single `listing_content_rules` table. Parent migrations must call `listing_metadata.create_all(db)` in a versioned additive migration. The module does not silently create tables at runtime. The table contains company/actor/scope, serialized rule, version, enabled/next-run fields and a durable child-job dispatch reservation.

Public Python contracts:

```python
ListingRules(store).save(subject, rule: ListingRule) -> dict
ListingRules(store).list(subject) -> list[dict]
ListingRules(store).get(subject, rule_id) -> tuple[dict, ListingRule]
ListingRules(store).set_enabled(subject, rule_id, enabled: bool) -> dict
await ListingRules(store).schedule(gateway, limit=25) -> list[str]
plan_listing(rule, attributes) -> dict
```

`save`/`set_enabled` return `id`, `version`, `enabled`. `list` returns those fields, `next_at` and the explicit `rule` configuration; internal dispatch payloads are omitted. `get` enforces company isolation and returns the internal row plus validated model for worker use.

The scheduler reads fresh listing attributes through `gateway.get_listing`, which owns participation and credential validation. It plans only from those attributes. A planned child is an existing `listing_patch` job with `autonomous=True`, an `expected` fingerprint of all current attributes and `_listing_rule={"id":...,"version":...}`. No Amazon mutation occurs during scheduling.

A compare-and-set rule reservation stores the frozen child payload and local dedup key before calling `Store.enqueue`. A crash before enqueue resumes that same local reservation. A crash after enqueue links the existing deduplicated job. This protects local job creation; it is not provider idempotency. Saving/stopping a rule invalidates its older child at the final worker guard. A previous child in queued, running, submitted or needs-reconciliation state prevents another automatic child for that rule, including after a rule edit. Unknown remote writes are never replaced by a new scheduled attempt.

Company automation pause blocks scheduling and final mutation. Rules can be configured while paused, but they cannot send. Missing/revoked regional connections also block execution. A rule edit during the asynchronous snapshot read prevents the old plan from being reserved.

## Mandatory worker preview and final guard

Parent Worker integration is required before exposing these rules as active automation. Keep one `ListingRules(store)` instance on that Worker. For a child with `_listing_rule`, the worker must:

1. Read the listing, enforce `expected`, then call Amazon's PATCH operation with the same `productType`/`patches` and `mode=VALIDATION_PREVIEW`. The preview's before-send hook must retain the job's actor/lease guard. This preview is read-only.
2. Call `approval = listing_rules.preview_approval(subject, payload, response)` with that direct Amazon response. Only status `VALID` and a valid issue list without ERROR issues are accepted.
3. Call `listing_rules.guard_patch(subject, payload, attributes, approval=approval)` in the real PATCH's synchronous before-send hook, alongside `Store.guard(job, mark_write=True)` and existing policy checks.

`PreviewApproval` is an in-process capability with a 120-second monotonic lifetime. Its HMAC binds the company policy version, rule ID/version, request fingerprint and expiry to the creating `ListingRules` instance's random private key. It is not a caller-supplied digest or tool parameter. Never accept, serialize or restore it from MCP arguments or job payloads. A restart or a different instance requires a fresh Amazon preview.

The final guard checks active regional connection, company pause, rule enabled/version, exact rule scope, unchanged source fingerprint, the exact deterministic planned patch and the signed preview approval. It blocks changed values, stale/forged/mismatched previews and approvals from another instance. A missing approval fails closed. If a rule edit commits between this check and `Store.guard(mark_write=True)`, the rotated company policy version makes that final durable write-intent guard fail.

Existing Worker mutation semantics still apply: durable write intent, no replay after an uncertain send and listing read-back before success. The module does not replace lease fencing or make remote compare-and-swap guarantees. An external manual edit can still occur between the read and the Amazon write; the provider offers no atomic conditional listing PATCH here.

## Verification and remaining acceptance

The initial test run failed because the module did not exist. Eighteen local fixtures now cover deterministic text behavior, literal approved values, preservation, ambiguous selectors, denied attributes, isolation, stopping/versioning, company pause, revoked connection, fresh snapshots, required preview, forged/stale proof, unknown-job overlap, dispatch crash recovery and rule edits/toggles between preview validation and the durable Store write guard. The two policy-version regression tests failed before the company-version rotation was added. The module and root worker integration suites together pass 21 fixtures.

```bash
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest tests.test_listing_rules -v
```

Parent must verify its migration, authenticated save/list/pause tool wiring, scheduler invocation and actual worker preview/final-guard path. Production PostgreSQL concurrency and real Amazon category requirements, app permissions, consent, propagation and read-back remain acceptance work. These tests do not claim a live listing change or a deployment. Normalization or approved copy is not a ranking or sales guarantee.

Official references checked for the provider boundary:

- [Preview errors before partially updating a listing](https://developer-docs.amazon/sp-api/docs/preview-errors-before-partially-updating-a-listing)
- [patchListingsItem](https://developer-docs.amazon/sp-api/reference/patchlistingsitem)
- [Listings Items API rate limits](https://developer-docs.amazon/sp-api/docs/listings-items-api-rate-limits)
- [Building listings management workflows](https://developer-docs.amazon/sp-api/docs/building-listings-management-workflows-guide)

All transformations and local character limits above are explicit application policy; they are not represented as Amazon's generic content requirements.
