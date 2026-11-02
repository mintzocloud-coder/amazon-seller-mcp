# Operator reconciliation

`Reconciliation(store, gateway).reconcile(subject, company, job_id)` is an asynchronous, read-only recovery operation for a specific `needs_reconciliation` job. `subject` must come from the authenticated request identity. Its provisioned `identities.admin` flag grants global operator scope; both target company and job ID must be explicit. A mismatched company/job is unavailable. The operator cannot supply another execution actor, provider token, job payload, provider response, or replacement entity ID.

The job's immutable payload and persisted runtime actor select the requested state and company credentials. A missing or moved actor, corrupt durable evidence, or an unsupported operation remains quarantined. Provider failures return a fixed sanitized code. Responses and operator events contain only job status, fixed reason codes, and verification booleans/counts; they exclude listing attributes, SKUs, report rows, provider messages, tokens, and arbitrary payloads.

## Supported outcomes

| Job | Required durable evidence | Operator behavior |
| --- | --- | --- |
| Listing patch | Stored validated patch and actor | Read the listing; succeed only when every requested attribute equals the requested value. |
| Ads update | Stored entity changes and actor | Read the exact requested entities through the existing Ads verifier; succeed only when every requested change currently matches. Provider acceptance alone does not prove success. |
| Ads create | One stored submitted outcome with its provider entity ID | Read and verify that known campaign using the existing verifier. Missing IDs are never inferred from names or account listings. |
| Bulk feed | Encrypted accepted checkpoint with nonempty `feed_id`, nonempty `document_id`, and `uploaded=true` | Atomically schedule a fresh durable outbox generation in `reconcile` phase for the existing feed worker. This response is `submitted`, never a success claim. |
| Report creation and other operations | No automatic resolution supported | Leave quarantined for external evidence review. Never create a replacement report or retry a mutation. |

A known feed ID alone is insufficient: the feed worker can create or upload documents when those checkpoint fields are absent. The stricter handoff prevents those paths. An unknown feed submission is never resubmitted. No cancellation, refund, provider update, report creation, or generic execute-phase retry occurs in this workflow.

## Fencing and recovery

The operator locks and rechecks the target job, its status, runtime, and absence of an existing lease before acquiring a fresh 120-second read lease. SQLite uses an immediate transaction; PostgreSQL uses row locks. The runtime is committed as `phase=reconcile`, `write_started=false` before provider reads. Concurrent operator requests observe the active status, and ordinary workers cannot claim it. Final status changes require the same unexpired lease; stale reads cannot complete or overwrite a newer lease. Operator authorization is checked again in the completion transaction.

A completed read leaves the job either succeeded or quarantined. Only a complete known-feed checkpoint creates an outbox row, atomically with the new generation and submitted state. All eligible jobs remain in a safe reconciliation phase if the operator process crashes; existing worker lease recovery therefore cannot execute the original write again. Unsupported and unknown-ID operations never acquire such a lease.

Standing keyword and budget update children use their existing `AdsRules.mark_applied` and `BudgetRules.mark_applied` APIs after all changes match. These methods check the current legitimate reconciliation lease, persisted child payload and evidence, pending job identity, and rule version. They permit settlement when the reservation's old write lease differs from the new read lease. The operator never directly clears or transfers reservations. Unmatched or unavailable reads retain the reservation.

Rule settlement and job completion currently use separate fenced transactions. This is conservative rather than atomic: a crash after verified settlement can leave a read-only job unfinished while its cooldown has advanced and reservation has cleared. Recovery may need further review and never guesses success or repeats the provider write. Fully atomic settlement would require an existing-transaction argument on both rule settlement APIs, followed by settlement inside the final job transaction.

## Validation

Run the targeted tests with the backend dependency path configured:

```bash
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python -m unittest tests.test_reconciliation -v
```

Tests cover global operator authorization, explicit company isolation, persisted actor usage, accepted-versus-verified outcomes, missing/corrupt durable IDs and checkpoints, concurrent calls, worker exclusion, expired leases, sanitized audit evidence, strict feed handoff/outbox generation, both standing rule reservation types, and conservative crash recovery after settlement. Tests use fake provider reads and local database fixtures; no live provider API calls are required.
