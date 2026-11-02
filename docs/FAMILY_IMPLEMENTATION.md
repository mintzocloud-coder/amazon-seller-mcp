# Family implementation working checkpoint

The source now registers 46 additional family interfaces alongside the existing
59 tools. This is **105 configured tool names**, not a verified runtime discovery
or a claim that every operation is available. The compiled selection contains
491 operations; the internal token operation is excluded from public tools.

The user requested implementation before combined testing. New tests have been
authored but **not executed**. Previous v0.7 test results do not validate this tree.
No service was deployed, installed into ChatGPT, or exercised against Amazon.

## Implemented code

- All 46 family registrars have a fixed operation enum. Caller URLs, methods,
  company identifiers and credential headers cannot select a destination.
- Swagger 2 / OpenAPI 3.0 snapshots are compiled into checksum-checked local JSON.
  Runtime schema resolution does not fetch remote references. Requests, headers,
  nesting, serialized URI size and responses are bounded.
- Authorization checks the authenticated company, active regional connection,
  approved Ads profile, seller identifiers and participating marketplaces.
  Application-level operations require an operator and explicit grantless scope.
- Writes require a stable request identifier and enter the existing durable queue.
  The worker persists an encrypted submission intent before sending. An uncertain
  outcome is held for reconciliation and never automatically replayed.
- Successful HTTP receipts remain `verified=False`. Seventy-one policies include
  independent readback templates; these produce observations, not automatic proof
  of the requested business result. Operator reconciliation records that evidence.
- Mixed inventory requests use exact nested fetch/update routes. Updates require
  fresh provider resource/sequence evidence. Pricing batch subrequests are limited
  to exact GET routes and cannot introduce nested credentials or arbitrary URLs.
- Ads supports bounded common budget/bid updates, paused creation and explicitly
  enumerated spend-reducing operations, enabling unchanged negative constraints,
  and detached budget-rule creation. Complex exposure changes remain gated.
- Signed document URLs, credentials and binary document fields are redacted from
  generic tool results. Existing purpose-built report/feed workflows remain the
  route for supported document downloads/uploads. Generic metadata endpoints do
  not add a new binary document delivery service.

## Tool input

Each family accepts `operation`, `region`, optional `payload`, `profile_id`,
`request_id`, `mode` and `job_id`. `mode=describe` returns the pinned request schema
and exact restrictions. The payload may contain `path_parameters`, `query`,
`body`, `request_headers`, `content_type`, and `authorization`.

`mode=execute` performs one read page or queues a write. Reuse the same request ID
when retrying the same user action. A changed payload cannot reuse that ID.
`mode=readback` uses the original operation and job ID to retrieve independent
evidence under the original company/profile/region scope.

Only a concrete, explicit user instruction may authorize a communication or money
movement. The assistant records that instruction's authority with
`authorization.communication` or `authorization.money_movement` set to
`explicit_user_request`; the marker is not a substitute for the actual instruction.
Provider-determined full-balance payouts additionally require
`authorization.full_balance_payout=true`. No family operation runs autonomously.

## Remaining implementation/access limitations

These restrictions must not be represented as completed operation support:

The source ledger currently identifies **48 entirely gated operation entries**:
4 security-integration gates and 44 effective-exposure workflow gaps. Another 32
Ads operation entries support a bounded subset of their provider contract only.

1. Application client-secret rotation is blocked until a secure notification
   destination, secret installation, rollback and credential lifecycle are wired.
2. Three Seller Wallet transfer/schedule mutations are blocked. The supplied
   signature headers and bank-account encryption requirements need a verified
   signing/encryption adapter; a generic PEM signature is not an implementation.
3. Ads rule changes, migrations, enabling and other complex spending changes not
   covered by the explicit guard need effective-exposure workflows. Their presence
   in the catalog is not execution support.
4. Generic binary label/invoice/document delivery and unsupported non-JSON request
   serializations are not implemented by these interfaces.
5. Readback without an operation-specific state comparator does not close a job as
   successful. Unknown outcomes remain quarantined for independent reconciliation.
6. Actual Amazon application roles, regional programs, Ads approval, credentials,
   deployment and live acceptance are unverified.

See `mapping/FAMILY_SOURCE_STATUS.json` for the per-operation source ledger. It is
derived from source configuration and has no runtime/test-pass assertions.
