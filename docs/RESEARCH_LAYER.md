# Amazon-only Product & Competitor Research Layer

Five public, **read-only** MCP tools on top of the Amazon Seller v0.8 backend.
They reuse the existing Gateway, SellerOperations, AdsOps, error types and
`safe_tool()` authentication. No new provider transport, persistence, or write
path was introduced.

## Tools

| Tool | Input | Output |
| --- | --- | --- |
| `research_product_opportunity` | `region`, `marketplace_id`, plus `keywords` **or** `seed_asins` (exactly one); optional `price`+`currency`, `cost`, `profile_id`, `amazon_fulfilled` | Up to 20 ranked candidates with catalog facts, offer/price observations, sales-rank evidence where present, fee/profit evidence when price/cost are supplied, optional Ads evidence, score breakdown and warnings. Single page only. |
| `analyze_competitor` | `region`, `marketplace_id`, `asin`; optional `price`+`currency`, `profile_id`, `amazon_fulfilled` | Catalog summary, image **counts** (never image content), dimensions, relationships, classifications, sales ranks, offer landscape, competitive price facts, fee estimate on an explicit price, optional Ads evidence, evidence completeness. **No sales estimate is ever produced.** |
| `compare_competitor_asins` | `region`, `marketplace_id`, `asins` (2–10 unique) | Normalized comparison rows, comparable fields, missing-data matrix, factor scores, deterministic ranking. One marketplace only; no cross-market joins. |
| `calculate_product_profitability` | `region`, `marketplace_id`, `asin`, `currency`, `price`, `landed_cost`, `inbound_cost`, optional `other_costs`, `amazon_fulfilled` | Estimated Amazon fees (live fee estimation), total estimated cost, estimated contribution, margin and break-even price. Decimal arithmetic only; break-even is labeled **approximate** because fees at the break-even price may differ from fees at the given price. |
| `score_product_launch_opportunity` | `region`, `marketplace_id`, `asin`; optional `price`+`currency`, `cost`, `profile_id`, `amazon_fulfilled` | A 0–100 score **only when minimum evidence is met** (see below), with factor values, renormalized weights, evidence coverage and a low/medium/high confidence label. |

Tool inventory, including these five, is `docs/IMPLEMENTED_TOOLS.json`
(110 tool names: 105 existing + 5 research).

## Safety rules (fail closed)

- **Company-bound.** Every call is scoped to the authenticated subject's company,
  seller, marketplace and Ads profile via `gateway.ensure_market` and the
  existing connection/quota enforcement. Evidence is never mixed across
  marketplaces or Ads profiles.
- **Fresh evidence only.** Caller-supplied snapshots are rejected by design:
  no research tool or orchestration method accepts a snapshot parameter. The
  backend collects data inside the request and stamps it with `collected_at`.
  Snapshots older than 900 seconds, from another marketplace/region, or with a
  future timestamp are rejected.
- **Required failures abort.** Missing Catalog/Pricing authorization or quota
  failures abort the request; they never silently lower a score. Missing
  optional Ads authorization becomes an explicit warning and a partial result;
  Ads throttling or transport errors are typed retryable failures.
- **No silent substitution.** Mixed currency, non-finite values, stale
  snapshots, duplicate ASINs, oversized provider results (search capped at 20
  rows) and response-schema mismatches fail closed. Missing or ambiguous
  sales rank or category reduces coverage; it never becomes zero demand.
  No sales volume is ever inferred from a sales rank.
- **Bounded fan-out.** At most 4 concurrent provider calls
  (`asyncio.Semaphore(4)`). Reads are single-page only: a provider
  `nextPageToken` produces a `single_page_only` warning, never auto-pagination.
- **No persistence of user costs.** Prices and costs supplied by the caller are
  used only inside the request calculation and are never stored by the research
  layer. No credentials, signed URLs, report binaries or seller-private
  identifiers are accepted in tool payloads or returned.
- **No third-party data, no tracking, no actions.** Amazon-only data. No web
  scraping, no Keepa/Helium 10/Jungle Scout or similar sources, no historical
  price/BSR tracking, and no automatic launch, listing creation, ad creation
  or purchasing from a research result.

## Scoring

Factors: demand evidence (sales-rank availability/position), offer
competition, price room, estimated contribution margin, listing-quality gaps,
and optional Ads recommendation breadth.

Default weights: demand 0.25, competition 0.20, price_room 0.20, margin 0.20,
listing_quality 0.10, ads_breadth 0.05 (non-Ads sum 0.95). A score requires at
least **three non-Ads factors** and at least **50% default-weight coverage**.
Missing factors are excluded and the remaining weights are renormalized; the
renormalized calculation is shown in the result. When the minimum is not met
the score is `null` with reason `insufficient_evidence` — never zero.

Scores are comparable **only within the same marketplace and leaf/category
context**. Cross-category scores are explicitly non-comparable. Ranking
tie-breaks are deterministic: score descending, then ASIN ascending, with
unscored candidates last.

## Files

- `seller_backend/research.py` — pure validation, profitability, normalization,
  scoring (no I/O, no persistence).
- `seller_backend/research_ops.py` — `ResearchOperations(gateway)`, async,
  tenant-scoped orchestration over the existing gateway.
- `seller_backend/research_tools.py` — `register_research_tools(mcp, gateway,
  subject, safe_tool)`, wired once from `seller_backend/app.py`.
- `tests/test_research.py`, `tests/test_research_ops.py`,
  `tests/test_research_tools.py`, `tests/test_research_integration.py` — pure,
  fake-gateway, FastMCP-registration and real-`build_app` HTTP tests. All use
  fixtures or a MockTransport; no live Amazon calls.

## Limits (still open)

- PostgreSQL acceptance tests skip without a database (see
  `docs/POSTGRES_ACCEPTANCE.md`); they are reported as skipped, never passed.
- No live Amazon, OAuth, or deployed MCP verification has been performed for
  the research tools. Deployment still needs: GCP project/credentials, MCP_URL,
  OAuth verification, and Ads API approval. See `docs/PRODUCTION_GATES.md`.
