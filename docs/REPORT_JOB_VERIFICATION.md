# Read-only report-job verification

## Design and scope

The Reports create operation has durable report IDs but generic family readback
deliberately never verifies arbitrary mutations. A dedicated `verify_report_job`
tool inspects only an existing, company-scoped, quarantined `family_operation`
whose exact operation is `seller_api_reports` / `POST /reports/2021-06-30/reports`.
It never invokes generic reconciliation or submits a report.

Alternatives considered: broadening generic reconciliation would blur listing
and report authority; marking DONE reports succeeded would incorrectly infer
historical seller identity. The selected implementation is a separate metadata
inspection tool with no job-state transitions. This is within the requested
read-only implementation scope; deployment and live status changes are excluded.

## Historical seller limitation

The pinned Reports model says reportId is unique only with seller ID. Existing
family checkpoints persist a receipt, but not the submitting seller identity.
Current marketplace bindings cannot reconstruct that historical identity.
Therefore `job_completion_verified` always remains false for this tool, even
when a matching DONE report with a document is observed. The response separately
reports `provider_generation_complete` and `historical_seller_binding`.
No existing job is silently upgraded, and no caller can supply a replacement
seller, report ID, operation, URL, or receipt to manufacture verification.

## Read and validation

The authenticated company owns the job. The persisted runtime actor must still
belong to that company. Only accepted, decryptable saga receipts with a valid
report ID qualify. Resolve the original request's marketplaces through current
company mappings to exactly one active seller; missing/conflicting mappings
fail closed. Fetch only GET report metadata using that explicit seller and the
persisted region/receipt ID. Recheck the durable snapshot, caller, actor and
seller mappings after the awaited read.

Match report ID, type and exact marketplace set. Compare explicitly requested
data dates where supplied. Missing or mismatched metadata is unverifiable.
DONE requires a document ID; IN_QUEUE/IN_PROGRESS are pending; FATAL is failed;
CANCELLED is separate because it can mean automatic cancellation for no data.
Return whitelisted metadata only, never URLs, contents or raw provider errors.

## Safety and validation

No job, lease, saga, outbox, rule, audit or job-event writes occur. The existing
GET gateway may reserve quota and refresh authentication; "read-only" refers
to business and job state, not a guarantee of no infrastructure bookkeeping.
Other quarantined operations and generic readback/reconciliation are unchanged.
There is no polling loop, report resubmission, report download or automatic retry.

Tests cover exact operation gating, company/actor isolation, malformed evidence,
seller binding ambiguity/replacement, every provider status, metadata mismatch,
provider failure, concurrent changes, MCP discovery and unchanged state tables.
Independent review and CI are required before this branch is deployment-ready.
Legacy job completion still requires independently established original-seller
provenance and a separately authorized reconciliation design.
