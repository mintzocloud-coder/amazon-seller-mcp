# Production acceptance gates

Status: OPEN. Local fixture/SQLite tests and configuration examples do not prove deployment, tenant eligibility, PostgreSQL concurrency or live provider behavior. Record dated evidence, tester, image digest, revision/configuration and outcome for every gate. Use only nonsecret evidence references. Missing project/identities/secrets/OAuth configuration blocks live gates, not local implementation.

| Gate | Acceptance evidence | Current status |
|---|---|---|
| Reproducible image | Locked dependencies, unprivileged image digest, vulnerability review, actual startup/probe check; KMS packages locked if selected | Live build/registry unavailable |
| Identity isolation | External OAuth authorization-code PKCE, correct issuer/audience/resource/scope, signed-token negative cases, company provisioning and cross-company denial in deployed MCP | Hosted server locally integrated; needs real Google/ChatGPT registration and verified subjects |
| Public consent eligibility | Correct private/public SP app status, verified same-company regional linkage, state single-use/expiry and callback canary without leaks; Ads independently approved/consented | Needs Amazon registration/approval |
| Least privilege | Effective IAM export: separate deploy/runtime/worker/caller/migration identities; scoped secrets/KMS/SQL/queue rights; worker unauthenticated request denied and exact OIDC audience/email accepted | Needs real project and accounts |
| Token cryptography | Local rotation/tamper/context/bounds/CAS maintenance tests pass; chosen mode deployed; current and recovery keys/context retained; real KMS ADC/integrity/deny tests if selected | Local tests and operator rotation helper implemented; live keys unavailable |
| Secret-safe observability | JSON redaction + no SDK payload/access logs; platform request exclusions on every sink/ancestor/export; fresh canaries absent from ALL logs/traces/APM destinations | Needs sink inventory and canary test |
| Request safety | Outer public/worker ASGI guards integrated; oversize Content-Length and chunked payload denied before mutation; headers, safe HTTP errors and safe MCP error results proven remotely | Local middleware + integrated MCP/browser fixtures pass; deployed checks pending |
| PostgreSQL concurrency | Concurrent claims, duplicate idempotency, quota contention, lease fencing, outbox redelivery and race/restart tests on target PostgreSQL; no uncertain mutation replay | SQLite does not satisfy this gate |
| Regional provider access | Authorized NA/EU/FE owned marketplaces/profiles read successfully; revoked credentials fail; no caller-supplied company/token bypass | Needs authorized live accounts |
| Controlled mutation | Operator-chosen test SKU/rule with known cost/bounds; before-state, per-item provider result, read-back and exactly-once/uncertain outcome behavior; pause/revoke immediately blocks new autonomous writes | Needs explicit fixture/live acceptance inventory |
| Scheduler/task delivery | Real Cloud Scheduler/Tasks delivery, private OIDC, duplicate task delivery, retries/throttles, stale leases, process death before/after send and recovery alert | Needs deployed services and queue |
| Backup/restore | Successful daily backup and PITR settings; isolated retained-backup and PITR restores; key recovery; schema/isolation/job reconciliation checks; measured RPO <=15m/RTO <=4h or approved revised objectives | No backups/restores performed |
| Retention/deletion | Approved data inventory and retention; 30-day operational log/90-day evidence proposal configured appropriately; implemented DB purge/archival; key retention includes recoverable backups; deletion/account disconnect tested | Bounded operator DB purge with preview implemented; policy approval, scheduled operations and deployed verification pending |
| On-call and spend | Named on-call/escalation, staged alert actually received, runbooks exercised, budget notifications tested, scale/queue/provider limits set | No live monitoring/budget activated |
| ChatGPT connection | Authenticated remote MCP discovery, plugin archive verified without secrets, actual ChatGPT OAuth and supported tool smoke test | Needs deployed URL and OAuth registration |

Do not call public production ready until all required rows have evidence. Unsupported provider surfaces remain explicit capability gaps even when infrastructure gates pass. Ads approval does not follow from seller approval. The operational examples and key-rotation/restore procedures are in [deploy/security/README.md](../deploy/security/README.md).
