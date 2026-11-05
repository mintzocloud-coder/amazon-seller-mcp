# Amazon Seller

Development checkpoint v0.8: a new authenticated ChatGPT MCP backend for one company's Amazon marketplaces. The source includes seller operations, separate advertising access, durable workers, bounded price/keyword rules, approved listing transformations, operator controls and Cloud Run deployment templates. It has not been deployed or connected to ChatGPT. Read [STATUS.md](STATUS.md) for verification and remaining work. The v0.8 research layer adds five read-only, Amazon-only product and competitor research tools (see [docs/RESEARCH_LAYER.md](docs/RESEARCH_LAYER.md)); the tool inventory is now 110 tools.

Seller and admin use ChatGPT. Browser pages handle account login and Amazon consent. Existing private SP-API access supports owner testing; public sellers require Amazon public-app eligibility and verified company linkage. Ads requires its own approval, credentials, consent and profile binding.

Company automation defaults ON. Price writes require configured rules, valid costs and bounds. Explicit seller commands queue without another product confirmation. Accepted remote mutations remain submitted until verified; uncertain writes are never blindly replayed. Standing keyword bid execution and approved deterministic listing transformations are implemented; live operation still requires deployment and acceptance. Finance and inbound fulfillment reads, report analytics, campaign budget automation, operator reconciliation/retention, and verified-company linkage are included. Broader Seller Central parity is incomplete.

Run locally with Python 3.12:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

The ordinary suite skips actual PostgreSQL acceptance unless TEST_DATABASE_URL points to an isolated test database. Run `python scripts/verify_postgres.py` to require that gate without skips. SQLite/HTTP fixtures do not prove live Amazon, Cloud IAM or production concurrency.

Start with [SETUP.md](SETUP.md), then [production gates](docs/PRODUCTION_GATES.md). Tool inventory is [IMPLEMENTED_TOOLS.json](docs/IMPLEMENTED_TOOLS.json). API coverage and engineering reports under `docs/` record supported operations and limitations. No credentials are included.

Public identity signup is implemented behind `PUBLIC_SIGNUP_ENABLED=false` by default. See `docs/ONBOARDING.md`; Amazon ownership approval remains separate. Run `python scripts/preflight.py --target public --json` (or `--target worker`) with deployment environment set for nonmutating offline readiness checks. A preflight pass does not prove live acceptance.
