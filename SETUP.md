# Amazon Seller v0.5 setup

This is a source checkpoint. Deployment, live acceptance and plugin installation remain outstanding. Seller access is free initially; Google Cloud infrastructure has running costs.

## Runtime and storage

Use Python 3.12, install requirements.txt in a clean virtual environment and run the full unittest suite. PostgreSQL production URLs use postgresql+psycopg. Set DATABASE_URL securely and run `python -m seller_backend.cli init-db` with the migration identity before starting services. Migrations are additive versions 1–8; unknown legacy job actors are blocked.

Copy .env.example into your secret/configuration system. It is a field inventory, not a ready deployment configuration. Do not paste tokens or keys into chat, source control, command arguments or plugin ZIPs. Runtime environment variables must be injected before process startup; the application does not automatically load a local .env file.

## Hosted ChatGPT login

MCP_AUTH_MODE=hosted is the factory default. Set PUBLIC_BASE_URL to the actual stable HTTPS origin without a trailing slash. Configure Google OIDC_CLIENT_ID and OIDC_CLIENT_SECRET, with the exact upstream callback PUBLIC_BASE_URL/oauth/oidc/callback. Other OIDC endpoints can be configured explicitly; default issuer is https://accounts.google.com.

Provision a verified issuer-qualified identity using `python -m seller_backend.cli provision-oidc --subject VERIFIED_GOOGLE_SUB --company COMPANY --admin`. This hashes issuer plus subject; obtain the subject through trusted operator verification, never a caller's unverified email. One subject maps to one company. Public signup is disabled.

Register the actual ChatGPT public OAuth client: set MCP_OAUTH_CLIENT_ID and MCP_OAUTH_REDIRECT_URIS as a JSON array of exact approved redirect URLs, then run `python -m seller_backend.cli register-client`. Dynamic registration is disabled. Authorization uses seller.manage scope, S256 PKCE, explicit browser consent and exact resource PUBLIC_BASE_URL/mcp. Refresh tokens rotate; replay revokes the token family. See docs/OAUTH_RUNTIME.md.

MCP_AUTH_MODE=external instead uses configured OAUTH_ISSUER/OAUTH_AUDIENCE/OAUTH_JWKS_URL. An independently operated authorization server must meet the same resource/scope/PKCE contract. Google Cloud operator login and worker OIDC are separate identities.

## Amazon connections and marketplace ownership

Supply SP_CLIENT_ID, SP_CLIENT_SECRET and SP_APPLICATION_ID securely. For private owner setup, inject OWNER_SP_REFRESH_TOKEN temporarily and run `python -m seller_backend.cli connect-owner --subject PROVISIONED_INTERNAL_SUBJECT --region NA --seller-id VERIFIED_SELLER_ID`. For hosted users, PROVISIONED_INTERNAL_SUBJECT is the `oidc:` digest described in docs/OAUTH_RUNTIME.md. Repeat for separately authorized regions. This command requires the provisioned admin identity.

Public seller consent remains disabled until SP_PUBLIC_ENABLED=true and Amazon eligibility/company linkage is proven. One company can use its authorized regional seller identities across marketplaces. A new regional ID is not automatically trusted as the same company.

Ads requires separate approval and credentials; ADS_APPROVED defaults false. After consent, use advertising_profiles and bind_advertising_profile. The backend verifies merchant ID, country, currency and live seller marketplace participation before binding. An advertising login's unrelated profiles are not exposed or authorized. Live Ads use is blocked until approval and credentials exist.

REPORT_DOWNLOAD_HOSTS and ADS_REPORT_DOWNLOAD_HOSTS are comma-separated exact verified AWS S3/CloudFront hosts, never wildcards. Leave empty until real provider URLs have been checked. Signed URLs stay within the backend and are never plugin results.

## Tokens and logging

Fernet mode supports TOKEN_ENCRYPTION_KEYS as a JSON ordered array: encrypt with the first key; retain old keys for existing rows/backups. TOKEN_ENCRYPTION_KEY remains a local compatibility fallback. Rotation must roll compatible readers forward before key retirement; never replace the sole key while encrypted rows still need it.

Optional KMS mode requires an image built with `--build-arg INSTALL_KMS=true`, which installs requirements-kms.txt. Set TOKEN_VAULT_MODE=kms, TOKEN_KMS_KEY_NAME and stable TOKEN_KMS_CONTEXT, with workload identity access to that exact KMS key. Existing Fernet rows need a reviewed migration before changing mode. Cross-mode fallback/migration is not automatic. Live KMS ADC, deny/integrity and restore tests remain required.

The image uses structured redacted JSON logging and disables access logs. Platform Cloud Run callback query logs, ancestor sinks and exports need independent exclusions and canary tests. Do not enable public access before checking every logging destination. Backup, retention and key recovery gates are in deploy/security/README.md and docs/PRODUCTION_GATES.md.

## Workers and commands

The public service runs seller_backend.main:create_app. The private worker runs seller_backend.worker_app:create_app, with Cloud Run IAM authentication plus application verification of Google OIDC audience=WORKER_BASE_URL and the exact TASK_SERVICE_ACCOUNT email.

Scheduler invokes /scheduler/tick each minute to recover expired leases, plan due price rules and publish transactional outbox work. Cloud Tasks invokes /tasks/run with only job_id. The persisted actor/company/policy determine execution authority. Listing, feed and Ads jobs record accepted, rejected, uncertain and verified outcomes separately. Known feed IDs can resume read-only polling after a crash; missing/uncertain submission outcomes never cause automatic resubmission.

Price rules require marketplace, SKU, currency, product type, min/max/target, step and explicit fee/margin/tax fractions. Floor=(landed_cost+fixed_fee)/(1-fee_rate-margin_rate-tax_rate). Missing costs/rules block automatic writes. Pause/revocation/current cost/policy are rechecked before send. Standing keyword bid and approved listing-content workers are implemented; none is active until the actual services and schedules are deployed.

## Cloud rollout

Build and verify an immutable image, provision Cloud SQL/PostgreSQL, Secret Manager, runtime/migration/deployer identities, task caller, Cloud Tasks and Scheduler. Actual project names, image digests, IAM and secrets are not present in this source.

The deployment scripts use deploy/runtime-secrets.sh. Every secret needs a named Secret Manager entry and a positive numeric version. Required script variables include DATABASE_SECRET/_VERSION, SP_ID_SECRET/_VERSION, SP_KEY_SECRET/_VERSION, TOKEN_KEYS_SECRET/_VERSION for Fernet, and OIDC_KEY_SECRET/_VERSION on the hosted public service. Optional ADS_ID_SECRET/_VERSION and ADS_KEY_SECRET/_VERSION are supplied together. The effective TOKEN_VAULT_MODE is read from RUNTIME_ENV_FILE; any invoking-shell disagreement is rejected before rollout; KMS mode also needs the optional image build. Public script currently selects hosted OAuth; adjust deliberately if using external auth.

Set GCP_PROJECT_ID, GCP_REGION, GCP_SERVICE_ACCOUNT, GCP_SQL_INSTANCE, BACKEND_IMAGE and RUNTIME_ENV_FILE. Worker also needs TASK_SERVICE_ACCOUNT, TASK_QUEUE and WORKER_BASE_URL. RUNTIME_ENV_FILE must be a JSON object with string values (a gcloud-supported YAML subset). Other YAML syntax is rejected before rollout. The reviewed nonsecret config must include the application values it needs from .env.example. Scripts configure concurrency5/memory1Gi/max3 as initial ceilings, not proven load capacity. Load testing must include report decompression and imports. Apply least-privilege IAM, log exclusions, spend/queue controls and backup/restore verification before launch.

Run PostgreSQL acceptance against an isolated test database via TEST_DATABASE_URL and scripts/verify_postgres.py. CI supplies PostgreSQL16; it has not run in an external repository yet. Then test real IAM, task delivery, owner regional reads, controlled writes/readback, revocation and recovery.

## Plugin connection

plugin/plugin.json holds v0.5 source metadata. No fake endpoint is bundled. After deploying and verifying OAuth, set MCP_URL, temporary MCP_VERIFY_ACCESS_TOKEN and MCP_OAUTH_CLIENT_ID, then run `python scripts/package_plugin.py`. It checks authenticated discovery before producing dist/Amazon_Seller_Plugin.zip without the token. Install through Plugin Creator, perform actual ChatGPT OAuth/tool checks and record evidence. Public submission is a later separate stage.


## Standing listing and Ads rules

Use save_listing_rule/list_listing_rules/set_listing_rule for explicit approved replacements or whitespace normalization of item_name, bullet_point and product_description. Marketplace, language, SKU and product type are explicit. Each write needs a direct provider VALIDATION_PREVIEW and short-lived worker-local proof, then current policy/rule/lease checks. Rule edits and stops rotate company policy fencing. Uncertain prior writes suppress new automatic edits. See docs/LISTING_AUTOMATION.md.

Use save_advertising_rule/list_advertising_rules for at most25 explicit enabled manual keywords in a verified profile. Configure target ACOS, min evidence, bid bounds, <=10% step, >=24hour cooldown and observed-spend threshold. Current adapter bid ceiling is10 in profile currency; rule save rejects higher bounds. Two-decimal standing currencies currently USD/GBP/INR/CAD/MXN/EUR. Reporting uses profile-local dates, a >=15day lag and >=14day window; profile IANA timezone must be available. Reports and normalized evidence come only from backend retrieval. Current-day reported spend age<=1hour limits increases; this is not a realtime hard spending cap. Pending writes are worker-lease-fenced and block further automation until verified. See docs/ADS_AUTOMATION.md.

Operator-admin tools expose sanitized company summaries, audited pause and bounded attention jobs. They never replay uncertain writes or return seller credentials/buyer payloads. Token re-encryption is separately operator-only: python -m seller_backend.cli rotate-tokens --target connections (or oauth_flows/operation_state), with bounded --limit and optional --after cursor. Retain all compatible readers/recovery keys, repeat sweeps and follow docs/TOKEN_MAINTENANCE.md; there is no automatic key retirement or cross-mode conversion.


## v0.6 additions

Migration 9 adds standing budget policies, retention tombstones and verified company/seller bindings. Run the existing migration step before starting either service. New MCP tools are recorded from authenticated local discovery in `docs/IMPLEMENTED_TOOLS.json`.

- Campaign budgets: see `docs/BUDGET_AUTOMATION.md`; policies require explicit limits and backend report evidence.
- Finance, returns/sales analytics and inbound reads: see the corresponding API coverage documents. Inbound reads and bounded outbound order/tracking projections are included; provider access remains subject to live validation.
- Operator-only maintenance defaults retention to preview; uncertain writes use read-only reconciliation, never forced replay. See `docs/RETENTION.md` and `docs/RECONCILIATION.md`.
- Public consent requires independently verified company linkage plus provider-token checks; existing identities must still be provisioned. Never give a customer the global admin role. See `docs/ONBOARDING.md`.

Live rollout still requires the existing GCP project ID, runtime/service identities, secret references, registered OAuth URLs/client, owned Amazon credentials and separate Ads approval. Supply secrets through Secret Manager rather than chat. No live services or schedules are enabled by this source package.


## v0.7 signup and deployment preflight

`PUBLIC_SIGNUP_ENABLED=false` preserves private testing. Set it to `true` only for the intended public identity rollout: a cryptographically verified new hosted OIDC subject gets one generated company, no global admin role, and no Amazon connections or rules. Company automation defaults ON but existing policy/data guards still govern every write. No schema migration is required beyond v9.

Run `python scripts/preflight.py --target public --json` with the same shell variables and `RUNTIME_ENV_FILE` used by deployment. Repeat with `--target worker`. Exit 2 means missing or invalid local configuration; exit 0 means only offline configuration checks passed. The script never resolves secret values, contacts services or deploys resources. `NOT_CHECKED` rows identify live work still required. Feature flags accept only lowercase `true` or `false`.

`account_setup_status` lets an authenticated seller inspect its generated company identifier, safe regional connection state and next onboarding action from ChatGPT. Amazon seller ownership still needs the separate operator verification and new-token provider proof.
