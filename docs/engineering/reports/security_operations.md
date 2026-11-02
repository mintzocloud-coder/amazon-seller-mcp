# Security and operations implementation report

Updated 2026-10-25. Local implementation complete for assigned security interfaces; production acceptance remains open. No Google Cloud resources, IAM grants, backups, schedules, live provider actions or plugin installation were performed.

## Files and interfaces

- `seller_backend/security.py`: `TokenVault` byte protocol, `RotatingFernetVault`, `EnvelopeTokenVault`, `KMSClient` injected protocol, optional real `GoogleKMSClient`, `token_vault_from_environment`, structured recursive `redact`, handler-level `SecretRedactionFilter`, `SafeJSONFormatter`, `install_safe_logging`, outer ASGI `SecurityMiddleware`.
- `tests/test_security.py`: 16 tests covering rotation precedence, old-key decrypt/new-key-only encryption, tampering, context mismatch, key allowlisting, token/ciphertext bounds, environment validation, OAuth query/header/structured logging redaction, opaque exception suppression, logging configuration, body/chunk limits, original-chunk replay, response streaming, safe exceptions and compatible OAuth CSP.
- `deploy/security/logging.json`: usable Uvicorn logging configuration with final-emission JSON redaction and suppressed dependency payload/access logs.
- `deploy/security/README.md`: unapplied Cloud Run/Secret Manager/IAM/KMS/log exclusions/backup/PITR/retention/restore examples and runbooks with actual-value placeholders only.
- `docs/PRODUCTION_GATES.md`: evidence requirements and explicitly open external gates.

Vaults implement `encrypt(bytes)->bytes` and `decrypt(bytes)->bytes`; `.rotate(bytes)->bytes` supports ciphertext refresh. ASCII ciphertext fits existing Store TEXT columns. Fernet uses MultiFernet newest key first and preserves old ciphertext compatibility. KMS envelope uses per-token random AES-256-GCM key/nonce, authenticated version/key/context, wrapped DEK, strict field/size validation and a decrypt-key allowlist checked before KMS contact. It does not bind a token to a company/row because the existing Store byte-only interface provides no row context; authorization remains enforced before retrieval. Fernet-to-KMS switching requires an explicit reviewed migration, not a configuration-only toggle.

Production root integration now observed: Store.from_environment constructs the vault; public and worker factories apply SecurityMiddleware; app.py sanitizes MCP tool exceptions and calls safe logging after FastMCP setup. No edits were made to root-owned Store/app/deployment scripts by this implementer.

## Review fixes in latest revision

Read-only integration review identified an avoidable retained request-body copy, an OAuth CSP replacement problem and deployment-template key/version/logging mismatches. Parent authorized security.py/test fixes and owns deployment fixes.

The default request limit is now **8 MiB**, sufficient for the 3 MB bulk input and 5 MB XLSX base64 envelope. The guard buffers original immutable ASGI message chunks in a deque, releases each on replay and never creates a combined bytearray/bytes pair. It caps input at 1,024 receive events, including zero-length fragments, to bound metadata overhead. It still reads the bounded body before application authentication, so ingress timeout, concurrency/memory sizing, abuse protection and load acceptance are required. The app/framework JSON/workbook parser allocates its own memory; no claim of constant-memory parsing is made.

The common CSP now includes `form-action 'self'` and `style-src 'unsafe-inline'` while keeping scripts/resources denied, framing denied and base URI denied. The hosted consent page uses inline CSS and a same-origin form. Headers and safe errors still apply to all responses; response streaming remains untouched.

**Documentation synchronization needed by parent:** the initial `deploy/security/README.md` integration example still explicitly passes 16 MiB and says initial concurrency 8. Change that example to the new 8 MiB default and align concurrency/memory with the final deploy templates/load plan. Parent specifically restricted this review/fix phase to security.py/tests/report, so this note records the stale example rather than editing another current workstream.

## Verification

Tests were written before implementation. The absent security module caused the initial missing-feature import failures. After implementation, redaction tests failed on the first query parameter and were fixed; new structured-header tests failed before that behavior was added. During integration review, regressions failed on retained combined-chunk replay, unbounded fragment count/default body size and missing form-action CSP, then passed after the fixes.

Commands, run from repository root:

```text
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_security.py -v
Ran 16 tests; OK

PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -v
Ran 198 tests in 4.325s; OK (skipped=21)
```

Full-suite output was retained at `/workspace/scratch/2e9732fceb1b/security-suite.log` as temporary verification output. Skips are external/PostgreSQL acceptance requirements, not successful live verification. An earlier concurrent-development 176-test run had one bulk selector error (`FeedError: cross_marketplace_selector` at `bulk_ops._selectors`); the final suite above is green after concurrent integration changes. Parent is separately upgrading Starlette to 1.3.1 after its dependency audit; the command above uses the recovered runtime dependencies and is not proof of a fresh locked-install test. The optional real KMS SDK adapter has not been executed against Google KMS; injected KMS tests use real local AES-GCM and do not claim service acceptance.

## SDK logging review

Inspected installed MCP 1.30/httpx source under `backend-deps-recovered`:

- `httpx/_client.py` INFO emits HTTP method and full URL.
- MCP lowlevel server DEBUG emits complete received messages; SSE DEBUG emits parsed JSON; streamable transport and manager exception paths include exception strings/tracebacks.
- `mcp/server/fastmcp/tools/base.py` converts tool exceptions into a ToolError containing the original exception string. Parent now wraps tool errors with safe constants.

`install_safe_logging` raises httpx/httpcore/mcp and existing children to WARNING; filters **handlers**, including custom dependency handlers, rather than assuming a root-logger filter applies to descendants. It strips exception details and stack text entirely, redacts structured fields/header pairs and OAuth query/form/JSON keys, supports known raw secrets, bounds nesting/output and avoids arbitrary object repr. A configured SafeJSONFormatter filters again at emission. Newly added handlers require the filter; never enable full request/provider payload debug logging. Generic unlabelled opaque secrets cannot always be recognized, which is why logging bodies/credentials remains prohibited. Platform Cloud Run request logs are outside this filter.

## Exact remaining prerequisites and risks

1. Actual billable project, approved region/residency, immutable built image digest, public/worker stable HTTPS URLs, runtime/worker/deployer/migration/task caller identities, PostgreSQL instance/database credentials and organization policy/sink inventory. No invented IDs are supplied.
2. Secret Manager secret names and numeric versions, full key inventory/retention and rollout procedure. Use TOKEN_ENCRYPTION_KEYS JSON `[new, old...]`, not replacement of a sole legacy key during mixed-revision rollout. Parent deployment templates previously used `:latest` and only legacy TOKEN_ENCRYPTION_KEY; parent owns correcting this.
3. KMS mode requires reviewed/pinned **google-cloud-kms** and **google-crc32c** plus transitive dependencies in requirements; no lock edits were made here. Needs canonical symmetric cryptoKey, stable context, ADC workload identity, scoped key encrypt/decrypt IAM and real integrity/deny-path tests. Synchronous KMS operations can block an async event loop unless the Store operation runs in a thread; profile and thread off that path before selecting KMS at scale. Retain old key versions/context for every recoverable backup.
4. MCP OAuth issuer/client/PKCE/redirect registration, upstream OIDC client secret and identity provisioning, authorized Amazon seller regional connections and separately approved Ads credentials. Public company linkage is a separate gate.
5. Configure request-log exclusions on EVERY project/ancestor/export sink and restrict LB/APM/trace/error-reporting query capture BEFORE real callback traffic. The safe baseline excludes all platform request logs for these services, not only a callback path. Exclusion discards routed entries, does not redact Google-generated logs, and does not erase historical data. Prove fresh nonsecret canaries absent from every retained destination.
6. Proven target PostgreSQL locking/isolation, live Cloud Tasks/Scheduler OIDC/IAM delivery, staging memory/concurrency test including unauthenticated uploads, remote safe MCP/HTTP error tests, and actual ChatGPT plugin connection. Worker should receive a tighter route-specific body limit than the public import path where practical.
7. Approved retention requirements, active database archival/purge implementation (not supplied here), successful daily backups/PITR, isolated retained-backup/PITR restore with decryptability and remote-write reconciliation, measured RPO/RTO. The 15-minute/4-hour numbers are proposed objectives, not achieved guarantees. Restored queued writes must never automatically replay without reconciliation.
8. Named on-call/contact destination and proven staged alert delivery, budget notifications and scaling/provider rate limits. No alerts, budgets or retention rules have been enabled by documentation.

## Official primary sources

Reviewed 2026-10-24/25; configuration is unapplied and must be validated against the selected cloud edition/project:

- https://docs.cloud.google.com/run/docs/logging
- https://docs.cloud.google.com/sdk/gcloud/reference/logging/sinks/update
- https://docs.cloud.google.com/logging/docs/routing/overview
- https://docs.cloud.google.com/run/docs/configuring/services/secrets
- https://docs.cloud.google.com/kms/docs/envelope-encryption
- https://docs.cloud.google.com/kms/docs/additional-authenticated-data
- https://docs.cloud.google.com/kms/docs/encrypt-decrypt
- https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/backups
- https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/configure-pitr
- https://docs.cloud.google.com/sdk/gcloud/reference/sql/instances/patch
- https://docs.cloud.google.com/sdk/gcloud/reference/sql/instances/clone
