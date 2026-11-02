# Operator token re-encryption

This is a maintenance function for an authenticated infrastructure operator, not a seller/admin MCP capability. It does not retire/delete keys, grant membership, change account connections or migrate between encryption modes. Do not expose it through an HTTP/MCP tool. A seller `admin` flag is not infrastructure-operator authorization.

## Integration

```python
from dataclasses import asdict
from seller_backend.key_maintenance import rotate_batch

result = rotate_batch(
    store.engine, store.cipher,
    mode="fernet",             # Must match the configured current vault.
    target="connections",      # Or oauth_flows / operation_state.
    limit=100,
    after=None,                # Previous next_cursor, if not exhausted.
)
# Counts plus a nonsecret row cursor only. No plaintext/ciphertext/error details.
summary = asdict(result)
```

The parent CLI uses `python -m seller_backend.cli rotate-tokens --target connections --limit 100 [--after CURSOR]`. Credentials, database URL, key material and KMS context come from the secure runtime configuration, never command arguments. Repeat separately for `oauth_flows` and `operation_state`.

The exact API is `rotate_batch(engine, vault, *, mode, target, limit=100, after=None, max_ciphertext_bytes=65536) -> BatchResult`. `BatchResult` is a frozen dataclass with `target`, `scanned`, `rotated`, `conflicts`, `rejected`, `next_cursor`, `exhausted`. Current supported vaults are `RotatingFernetVault` and `EnvelopeTokenVault` matching `mode='fernet'` or `'kms'` respectively; a legacy bare Fernet instance is not accepted. Unknown targets/modes/cursors/bounds fail with a safe `KeyMaintenanceError` before writes.

Only the current real columns are addressed:

| Target argument | Table / encrypted column | Cursor primary key |
|---|---|---|
| connections | connections.secret | id |
| oauth_flows | mcp_oauth_flows.verifier | hash |
| operation_state | operation_state.secret | job_id |

NULL/empty encrypted values are excluded. This includes completed OAuth flows and disconnected credentials already cleared by the application. All companies in the selected table are in the authorized operator scope. The function neither accepts a caller-supplied company authority nor updates any identity/company/connection metadata.

## Bounds and compare-and-swap behavior

One call visits at most `limit` rows, permitted from 1 to 1,000. Ciphertext bound is 65,536 bytes by default, configurable from 128 to 4,194,304. A second snapshot cap limits worst-case ASCII ciphertext materialization to 8 MiB by reducing the effective page size. For example, requesting 1,000 rows with a 4 MiB ciphertext bound scans at most two. The SQL query uses length plus CASE so an oversized TEXT value is not fetched into the maintenance process. Malformed non-ASCII content is rejected before vault use; SQL character bounds can still occupy up to four times the ASCII budget in a worst-case Unicode row. Counts always reflect the actual page.

The read transaction closes before vault rotation, including remote KMS requests. Each row replacement is a separate transaction with `WHERE primary_key = snapshot_id AND encrypted_column = snapshot_ciphertext`. If an application reconnects, clears, replaces or deletes the value between read and update, the CAS affects zero rows, increments `conflicts` and leaves the current row intact. It never retries a stale value or inserts a missing row. No application write/consent stage metadata is changed.

The helper invokes the current vault's authenticated `rotate` method; plaintext is never returned or used in SQL. Corrupt ciphertext, a wrong/missing decrypt key, context mismatch, provider failure, cross-mode ciphertext or an oversized rotated result increments `rejected`; the original value remains intact. The count deliberately does not disclose provider exception strings, token fragments, ciphertext or per-row failure identity. Use protected operator diagnostics for configuration/availability checks, never logging credentials to identify a failed row.

Configure a dedicated engine with `echo=False`, SQL/result logging below INFO, and preferably `hide_parameters=True`. The helper rejects an engine with echo/INFO SQL logging before issuing a secret query. It adds no log messages or SQLAlchemy event listeners. External database audit/observability tools must also avoid SQL bind values/results. Database/backend errors become constant `KeyMaintenanceError` messages without SQL/parameters. Already committed earlier rows remain committed after a later storage failure; do not infer batch-wide rollback. Re-running from the last acknowledged cursor is safe and may re-randomize already migrated ciphertext.

The bound limits row count and data, not database/network latency. Use a dedicated job deadline and PostgreSQL statement/lock timeouts under the operator's reviewed connection policy. KMS requests may take up to the adapter timeout each; begin with limit 10 for KMS. This synchronous operator function belongs in a separate job/process; do not invoke it on the public async server event loop.

## Procedure

1. Record the deployed database/schema, image digest, chosen vault mode, current encryption key and retained decrypt-key inventory without copying key material into the work record. Confirm a successful backup and retained recovery keys/context. Use the isolated operator job identity with SELECT/UPDATE only on these three encrypted columns/keys and key decrypt/encrypt rights as required. Do not grant key destruction or public-service deployment authority merely for rotation.
2. For Fernet, create a new pinned secret version containing `[new_key, old_key, ...]`. For KMS primary-version rotation, retain the previous key versions enabled; the same cryptoKey automatically selects its current primary for new wraps. For a different cryptoKey, configure the new key as current and include old cryptoKey resource names in `TOKEN_KMS_DECRYPT_KEYS`, with the **same** `TOKEN_KMS_CONTEXT`. Changing context or Fernet/KMS mode is not supported by this workflow.
3. Roll every reader and writer (public service, worker, maintenance job, provisioning jobs) to the compatible key set before writing rotated rows. Mixed old-only readers cannot decrypt new-key ciphertext. Check that all writers now encrypt with the new current key; no old-only revisions/jobs should remain able to write.
4. Run one small batch for each target. Record counts and cursor only. Continue a target with its `next_cursor` until `exhausted=true`; a full-sized final page intentionally requires another empty query to prove the observed boundary. The cursor uses the actual lexical primary key, is not a credential, and is not a complete coverage/retirement certificate.
5. Inspect aggregate `rejected` and `conflicts`. Fix configuration/availability/integrity problems under the incident process before proceeding. Any rejected row prevents claiming a complete migration. A cursor advances past rejected/conflicted rows, so repeat a **new full sweep from `after=None`** after repairs; do not only continue the old cursor.
6. Repeat full sweeps after concurrent changes have settled. A snapshot cursor is not a global stable snapshot: rows inserted before the cursor can be missed. Concurrent reconnects by current writers are safe because their new tokens already use the current key, but all writers' deployment state must be verified. The helper does not establish old-key non-use, decrypt-only-with-new-key coverage or backup recoverability on its own.
7. Validate current-row decryptability and isolated backup restoration without printing secrets. Retain every old recovery key/KMS version/context needed by all retained backups and rollback plans. Key retirement is a separate reviewed operator decision outside this helper. Never disable/destroy old keys solely because a sweep returned `exhausted=true`.

Cross-mode Fernet↔KMS conversion is explicitly unsupported. A configured vault/mode mismatch fails before writes, and ciphertext from the other mode counts as rejected. Such migration requires a separately reviewed source/destination vault workflow, dual-reader rollout and recovery plan.

## Local validation and remaining acceptance

`tests/test_key_maintenance.py` exercises real SQLAlchemy/SQLite tables and real authenticated Fernet/AES-GCM vaults. It covers all encrypted columns, page/table isolation, another company's untouched row outside the page, concurrent reconnect, OAuth completion, deletion, tampering, oversized values/results, provider failures, NULL/empty skips, KMS cryptoKey change, mode/target/bound rejection, quiet SQL-engine requirements and safe result/error/log behavior. Race tests mutate the database through a second connection during the vault call; they demonstrate that the helper is not holding the read transaction across rotation and that its CAS preserves the newer value.

PostgreSQL lock-timeout/parallel-maintainer behavior, real KMS ADC/IAM/key-version wrapping, production worker compatibility and actual backup restore remain deployment acceptance gates. No live key migration has been run by this implementation.
