# Amazon Seller — ChatGPT-native Amazon seller MCP backend

Manage a whole Amazon seller account from inside ChatGPT: orders, listings, inventory, pricing, reports, and advertising — across the US, UK, Europe, and other marketplaces — through a production-deployed MCP backend.

## What you get

The full source of a standalone ChatGPT plugin + MCP backend (separate from any other seller tooling):

- **Python FastMCP server — 112 tools** covering seller accounts, listings, catalog, pricing, orders, inventory, fulfillment, reports, finances, promotions, messaging, notifications, and advertising
- **ChatGPT plugin** (`plugin/`) — plugin manifest + skills for hosted ChatGPT use, with Google OIDC login and per-company authorization
- **Automation worker** — background monitoring and bounded auto-optimization (price rules, campaign rules) with guardrails, pausable per company
- **Multi-seller backend** — marketplace-driven seller selection, so one deployment serves multiple seller companies with isolated tokens
- **Amazon SP-API adapters** — Selling Partner API coverage plus Advertising API adapters for Sponsored Products, Sponsored Brands, Sponsored Display, portfolios, and campaign rules
- **Reports + analytics** — sales & traffic, returns, settlement, and finances analysis with fail-closed download gates
- **Pricing engine** — Buy Box-aware pricing with guardrails (floors, caps, margin protection, cost import by SKU/marketplace)
- **Deployments** — GCP Cloud Run (MCP + worker), Cloud Tasks, Cloud Scheduler, Secret Manager + KMS token vault, PostgreSQL migrations
- **Docs** — vendored official SP-API and Ads API models, engineering notes, and mapping docs
- **Tests** — full unit + integration suite with CI (GitHub Actions, runs on push and pull requests)

## Tech stack

| Layer | Technology |
|---|---|
| MCP server | Python 3.12, FastMCP, Decimal money handling |
| Plugin | ChatGPT plugin manifest + skills, Google OIDC |
| Database | PostgreSQL 16 |
| Cloud | GCP Cloud Run, Cloud Tasks, Cloud Scheduler, Secret Manager, KMS |
| Tests | pytest / unittest, GitHub Actions CI |

## Status — read before buying

This is a **production-deployed backend** (Google Cloud Run, live since October 2026, under active development) — not a turnkey consumer product. What is verified and measured:

- Test suite: **746 passed / 28 skipped** (verification run, 1 November 2026)
- CI runs on every push and pull request
- Live-connected seller accounts in North America and Europe during development testing

What the buyer still needs: their own Amazon developer application and seller authorizations (SP-API roles, Advertising API approval), their own GCP project, and their own seller accounts. **No seller accounts, credentials, or tokens are included** — secrets live in Secret Manager/KMS and are never bundled with the source (see `.env.example` for the full variable list).

## Scope of this sale

This sale covers the **codebase only**. Seller accounts, marketplace credentials, buyer data, and any company or investor terms are not part of this asset.

## Setup

1. Python 3.12 + PostgreSQL 16.
2. Copy `.env.example` to your own secure environment (never commit real credentials).
3. Configure your SP-API developer app, LWA credentials, and Ads API credentials in Secret Manager.
4. Apply the SQL migrations, then run the MCP server and the worker (see `Dockerfile` and `deploy/`).

## License

This codebase is sold under a commercial license. The buyer may use, modify, and deploy the code in their own products. It is not offered under AGPL or any other open-source license, and resale or redistribution of the source code itself is not included in this purchase. The full commercial license text is in `LICENSE`.
