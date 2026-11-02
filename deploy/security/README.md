# Security configuration examples — unapplied

These examples require an operator's actual project, region, service names, service accounts, secret names/versions, image digest, database instance and OAuth configuration. No resources have been created. Review organization policies, residency, retention and budget first. Do not put secrets in shell command arguments, chat, build args, git, plugin archives or command transcripts. Disable shell tracing and `gcloud --log-http`.

## Application integration

`Store.cipher` needs a `TokenVault` (`encrypt(bytes)->bytes`, `decrypt(bytes)->bytes`). Construct with `token_vault_from_environment()`; do not wrap it again in Fernet. Vault ciphertext is ASCII and fits the existing secret TEXT column. Existing Fernet rows remain readable in Fernet mode. Fernet-to-KMS switching needs an explicit offline migration; KMS mode deliberately cannot silently decrypt raw Fernet rows.

Wrap public and worker ASGI apps in `SecurityMiddleware(app, max_body_bytes=8388608)` outside MCP. It buffers at most the bound before passing a request to application code, rejects conflicting/malformed Content-Length and oversized chunked bodies, does not buffer responses, and sets no-store, no-referrer, nosniff, frame denial and a restrictive CSP. The 8 MiB ingress limit includes JSON/base64 overhead; keep file/import limits lower. Authentication and marketplace/company checks remain application responsibilities. Cloud Run request timeout bounds slow uploads; memory planning must include concurrent body buffers. Start conservatively at concurrency 5, 1 GiB memory and max instances 3 until PostgreSQL/load acceptance passes.

Launch both apps using the existing factory entry points with `--no-access-log --log-config deploy/security/logging.json`. Run `install_safe_logging()` after FastMCP setup to cover existing custom handlers and reset child dependency DEBUG levels. Install redaction on any later handler. JSON formatter also redacts at final emission. Supply known opaque secrets when needed; never deliberately log complete requests, provider responses, database URLs or token values. Catch provider exceptions inside MCP tools and return safe domain error codes: MCP can convert exceptions into a successful HTTP 200 error result, which the HTTP guard cannot sanitize.

## Secret Manager, workload identity and IAM

Set only these NONSECRET shell variables to values from your approved inventory: `PROJECT_ID`, `REGION`, `PUBLIC_SERVICE`, `WORKER_SERVICE`, `RUNTIME_SA`, `WORKER_SA`, `TASK_CALLER_SA`, `SECRET_NAME`, `SECRET_VERSION`, `SQL_INSTANCE`. Account variables are full service-account emails. The public runtime and worker should have distinct accounts; repeat only required grants for each. Do not use the default compute account or project-wide Editor. A deployer has deploy permissions and `iam.serviceAccounts.actAs` on its intended runtime identity, separate from runtime permissions.

Grant per secret, not across the project:

```bash
gcloud secrets add-iam-policy-binding "$SECRET_NAME" --project="$PROJECT_ID" \
  --member="serviceAccount:$RUNTIME_SA" --role=roles/secretmanager.secretAccessor
gcloud run services update "$PUBLIC_SERVICE" --project="$PROJECT_ID" --region="$REGION" \
  --service-account="$RUNTIME_SA" \
  --update-secrets="TOKEN_ENCRYPTION_KEYS=$SECRET_NAME:$SECRET_VERSION" \
  --concurrency=5 --memory=1Gi --max-instances=3 --timeout=60
```

Create secrets/versions through a secure operator workflow, ideally stdin from a secret generator or protected local file with restrictive permissions; never echo a token. Pin numeric secret versions for environment-based configuration so revision rollback has a known key set. The JSON value is an array of Fernet keys ordered newest first. Use the same key set for all revisions that access the same database. Runtime needs `roles/cloudsql.client` for connector/socket access and a database account restricted to this schema; provision/migration privileges belong to a separate job identity.

Only the publisher needs `roles/cloudtasks.enqueuer` on its queue (grant via queue IAM where supported by the chosen setup). It needs `roles/iam.serviceAccountUser` on `TASK_CALLER_SA` to attach that account to task OIDC tokens. Grant the caller only worker invocation:

```bash
gcloud run services add-iam-policy-binding "$WORKER_SERVICE" --project="$PROJECT_ID" --region="$REGION" \
  --member="serviceAccount:$TASK_CALLER_SA" --role=roles/run.invoker
```

Ensure no `allUsers`/`allAuthenticatedUsers` binding or disabled IAM invoker check on the worker. The worker also verifies exact OIDC audience and caller email. Cloud Scheduler needs its intended caller identity and invocation path; do not share an end-user token. Keep the Cloud Tasks service agent's managed role intact. Public MCP/OAuth ingress may need unauthenticated Cloud Run invocation while the app requires OAuth; worker ingress must remain IAM protected. Inspect effective IAM and test an unauthenticated 403 before scheduling.

## KMS option and rotation

Install and pin reviewed `google-cloud-kms` and `google-crc32c` dependencies in the main lock before selecting KMS mode. The default Fernet deployment requires no added packages. KMS configuration: `TOKEN_VAULT_MODE=kms`, `TOKEN_KMS_KEY_NAME` is the complete symmetric cryptoKey resource, `TOKEN_KMS_CONTEXT` is stable nonempty UTF-8 deployment purpose/context, and optional `TOKEN_KMS_DECRYPT_KEYS` is a JSON allowlist of previous cryptoKey resource names. The Google adapter uses ADC, 15-second calls, disabled SDK retries and CRC32C integrity checks. The vault creates random 256-bit DEKs and 96-bit nonces, uses AES-GCM, authenticates version/key/context, and wraps each DEK with KMS using the same AAD. It rejects unexpected keys before contacting KMS. The byte-only Store contract does not bind a ciphertext to its specific company/row; tenant-bound AAD would require a separate contextual Store API and migration.

Grant `roles/cloudkms.cryptoKeyEncrypterDecrypter` only on the token key to the runtime/worker identities requiring it. Key administrators must be separate from decrypters. Enable KMS Data Access audit logs and restricted alerting on decrypt failures and policy/key-version changes. Do not disable/destroy prior KMS versions or discard old Fernet keys until every current row is migrated AND all recoverable backups have expired or been proven restorable with the retained keys/context. KMS primary-version rotation under the same cryptoKey works through KMS; changing cryptoKey names requires the decrypt allowlist and ciphertext migration. Restore needs the original context, key versions and IAM as well as database data.

Fernet rotation procedure: publish `[new, old...]` to a new secret version; roll all readers forward; transactionally migrate each encrypted column through `vault.rotate(old_ciphertext)` with compare-and-swap on the old value so reconnects are not overwritten; verify decrypted row counts without printing data; test restore using retained old keys; then make new backups. Do not remove old keys from active configuration until all active rows are migrated. Retain recovery-only key access for the full backup retention window. No automatic database re-encryption command is supplied; this needs a reviewed migration integrated with Store ownership.

## Platform request-log privacy

Application redaction cannot modify Cloud Run `httpRequest.requestUrl`. Sink exclusions discard an entire log entry; they do not mask individual query fields and do not erase historical entries. Configure exclusions BEFORE accepting real OAuth callbacks. A safe baseline discards ALL platform request logs for both services, retaining application event logs and managed metrics. This also prevents secret query values on unexpected paths from bypassing a callback-only filter. It trades away request-level forensic data; use query-free application event codes and Cloud Run metrics.

List project, ancestor folder and organization sinks and every external log export. Apply the exclusion to **each sink that can retain these request logs**, including `_Default` and any aggregated/intercepting sink. Project exclusion does not alter ancestor or unrelated sink routing. Adapt resource service names and project filtering to your organizational topology. The following applies only to the project `_Default` sink:

```bash
TASK_LOG_FILTER="resource.type=\"cloud_run_revision\" AND log_id(\"run.googleapis.com/requests\") AND (resource.labels.service_name=\"$PUBLIC_SERVICE\" OR resource.labels.service_name=\"$WORKER_SERVICE\")"
gcloud logging sinks update _Default --project="$PROJECT_ID" \
  --add-exclusion="name=amazon-seller-platform-requests,filter=$TASK_LOG_FILTER"
gcloud logging sinks describe _Default --project="$PROJECT_ID" --format=json
```

Use `--update-exclusion` instead when the named exclusion exists. Explicitly inventory load balancer, CDN/WAF, tracing/error reporting, APM and external log export query capture; configure their equivalent restrictions or do not enable callback traffic. Do not claim exclusions prevent Google receiving or generating the original request log. The gate concerns retained/routed logs under the operator's control. Required audit logs have separate immutable retention rules; never weaken audit logging to hide requests. In a fresh staging window send unique NONSECRET canaries in callback code/state and unrelated-path query fields. Search every destination and log view for each marker after delivery latency. Ensure app errors, traces and headers are also clean. Historical real secrets require restricted incident handling, revocation and approved data deletion/expiry, not just a future exclusion.

## Retention, backups and restore

Proposed initial policy pending operator approval: application operational logs 30 days, application audit/evidence 90 days, daily PostgreSQL standard backups retained 14, PITR logs 7 days; target RPO 15 minutes and RTO 4 hours. These are objectives to demonstrate, not measured guarantees or legal compliance claims. Amazon data policies and regional legal/business needs may impose stricter limits. Retain encryption recovery material at least as long as all retained backups. Database audit/job table deletion is not yet scheduled: implement a bounded, reviewed archival/deletion job before the 90-day policy can be claimed active. Deactivated connections must not retain live plaintext or cached access tokens.

For a reviewed PostgreSQL standard-backup instance (patch may restart or affect cost):

```bash
gcloud sql instances patch "$SQL_INSTANCE" --project="$PROJECT_ID" \
  --backup-start-time=03:00 --retained-backups-count=14 \
  --enable-point-in-time-recovery --retained-transaction-log-days=7 \
  --deletion-protection --final-backup --final-backup-retention-days=14
gcloud sql instances describe "$SQL_INSTANCE" --project="$PROJECT_ID" --format=json
gcloud sql backups list --instance="$SQL_INSTANCE" --project="$PROJECT_ID"
gcloud logging buckets update _Default --project="$PROJECT_ID" --location=global --retention-days=30
```

Use the actual log bucket location; `global` is only for an existing global `_Default` bucket. Retention applies to that entire bucket, so choose a dedicated bucket if other workloads need different retention. `_Required` audit retention is separate. Backups retained count is not a promise of 14 calendar days without successful daily backups. Verify actual settings and backup success. BackupDR and Enterprise Plus have different options; do not apply this standard-backup example blindly.

Quarterly and after schema/key changes: choose `RESTORE_INSTANCE` as a new isolated name and `RESTORE_TIMESTAMP` as an actual RFC3339 time inside the observed recoverable interval. Record start time, pause scheduling and prohibit provider write egress from the restore environment. Never point restored jobs at production Tasks/Amazon credentials before reconciliation.

```bash
gcloud sql instances clone "$SQL_INSTANCE" "$RESTORE_INSTANCE" --project="$PROJECT_ID" \
  --point-in-time="$RESTORE_TIMESTAMP"
gcloud sql instances describe "$RESTORE_INSTANCE" --project="$PROJECT_ID" --format=json
```

Use a dedicated restore test service identity with temporary database/key grants. Verify migrations/schema versions, identity isolation, row/evidence counts, sample token decryptability without exposing tokens, and a mocked job replay/crash recovery. Record actual recovered timestamp and measured RPO/RTO. Reconcile Amazon writes since the restore point read-only; restored idempotency/outbox state may be older than real accepted writes. Do not automatically replay uncertain mutations. Cut over only after explicit incident operator authorization and review; revoke temporary restore grants and remove clone after evidence is retained. Also rehearse restoring a retained backup, not only cloning current data.

## Monitoring acceptance

Create alerts using Cloud Run metrics (5xx fraction >1% for 5 minutes with traffic, sustained latency, instance/memory saturation), Cloud Tasks oldest-task age/retries, Scheduler missed/failed tick, Cloud SQL storage/connections/backup failures, and KMS decrypt/Secret Manager access denials. Application counters/event codes should cover `request_failed`, `needs_reconciliation`, lease recovery, OAuth failures and provider throttles without tenant secrets. Send a staging alert to the real on-call channel and prove receipt and escalation. Configure billing budgets with notifications; a budget is not an automatic spending cap. No alert policy or budget has been activated by these examples.

## Official references reviewed 2026-10-24

- Cloud Run request logs and exclusions: https://docs.cloud.google.com/run/docs/logging
- Sink exclusions/routing: https://docs.cloud.google.com/sdk/gcloud/reference/logging/sinks/update and https://docs.cloud.google.com/logging/docs/routing/overview
- Secret versions and IAM: https://docs.cloud.google.com/run/docs/configuring/services/secrets
- Envelope encryption/AAD: https://docs.cloud.google.com/kms/docs/envelope-encryption and https://docs.cloud.google.com/kms/docs/additional-authenticated-data
- KMS SDK integrity: https://docs.cloud.google.com/kms/docs/encrypt-decrypt
- PostgreSQL backups/PITR: https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/backups and https://docs.cloud.google.com/sql/docs/postgres/backup-recovery/configure-pitr
- Exact SQL patch/restore flags: https://docs.cloud.google.com/sdk/gcloud/reference/sql/instances/patch and https://docs.cloud.google.com/sdk/gcloud/reference/sql/instances/clone
