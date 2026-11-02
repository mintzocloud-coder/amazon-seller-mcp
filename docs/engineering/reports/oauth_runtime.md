# OAuth runtime implementation and integration review

Date: 2026-10-25. Status: implemented and locally verified; deployment/live identity/public signup remain gated.

## Changed files and interfaces

- `seller_backend/oauth_server.py`: hosted MCP 1.30 provider and verifier; `OAuthConfig`, `OAuthProvider`, `OAuthBoundary`, `oauth_metadata`, `oidc_subject`; synchronous administrative `seed_client` and async `register_client`.
- `tests/test_oauth_server.py`: 15 provider/SDK HTTP tests using actual RSA-signed fixture OIDC JWTs and mocked upstream HTTP.
- `seller_backend/app.py`: root integrated the provider/settings/boundary. This agent additionally moved exact hosted callback registration before the existing Amazon `/oauth/{provider}/callback` wildcard, with explicit authorization from root.
- `tests/test_full_stack.py`: this agent added `test_complete_hosted_login_through_integrated_routes`; existing feed and opaque-token tests retained.
- `docs/OAUTH_RUNTIME.md`: configuration, storage/identity model, protocol, operator/integration contract, source links and exact remaining gates.

Root owns migration/CLI/environment/deployment integration. No dependency additions were required by this component. The admission/cleanup follow-up only changed oauth_server.py, its tests and these documents; it did not touch shared quota/store code. The last executed test environment reported MCP 1.30.0, Starlette 0.52.1, SQLAlchemy 2.1.6 and PyJWT 2.15.1; root is separately upgrading Starlette and must rerun its final suite against that environment.

## Implemented boundaries

Pre-registered public HTTPS clients only; no HTTP DCR. Explicit per-client consent. Authorization-code S256 PKCE on both the MCP and upstream identity legs. Exact redirect, scope and MCP resource binding. Browser-bound upstream state, OIDC signature/issuer/audience/nonce/expiry/authorized-party validation, and provisioned issuer-qualified subjects. No trust in caller email, subject or company membership.

Opaque code/access/refresh credentials are hashed at rest. Upstream PKCE is encrypted using the store vault. Atomic code consumption, family serialization, absolute expiry, access/refresh rotation, scope narrowing, token-family replay revocation, and authenticated-client revocation are implemented. Every bearer check consults family state and provisioned identity. No upstream ID/access/refresh token is stored.

SDK compatibility workarounds are explicit: OAuthBoundary validates token-request resource because MCP 1.30 does not pass it to exchange methods, and normalizes the absent public-client revocation secret field required by the SDK model. Frozen SDK TokenError objects must be raised outside SQLAlchemy generator transaction contexts; internal mutable grant failures are converted at the provider boundary.

## Verification and evidence

The initial test run failed because `seller_backend.oauth_server` did not exist, before implementation. Further tests caught and resolved frozen SDK exception handling and public-client revocation schema behavior.

Commands from the repository root:

```sh
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_oauth_server.py -q
PYTHONPATH=/workspace/scratch/2e9732fceb1b/backend-deps-recovered:. python3 -m unittest discover -s tests -p test_full_stack.py -v
```

Latest result: 15 OAuth tests passed; 3 full-stack tests passed. Coverage includes browser binding, callback/consent replay and CSRF, consent denial, bad signature/issuer/audience/nonce/expiry/authorized party, unknown identities, wrong clients, redirect/HTTPS checks, opaque stored values, code expiry/replay, refresh rotation/replay, scope escalation, resource checks, PKCE checks, discovery, HTTP revocation, durable per-client admission across replicas, a global authorization budget across registered clients, and bounded cleanup retaining live-family replay evidence.

**Confirmed and fixed P1 integration bug:** generic Amazon callback was registered ahead of `/oauth/oidc/callback`. A full `build_app` login returned HTTP 400 `connected:false` with zero upstream token calls; provider-only tests passed and had missed it. Added a regression that failed before the route-order fix and passes afterward. It drives `/authorize` → login → signed OIDC callback → local consent → PKCE `/token` → authenticated MCP `tools/list` → `/revoke` → MCP HTTP 401 through the complete application and middleware.

## Remaining findings and exact blockers

1. **P2 persisted-flow exhaustion finding fixed:** root authorized follow-up implementation after review. Authorize now reserves from existing durable quota buckets (client burst 10, replenishment one/30 seconds; global burst 60, replenishment one/second) before writing a flow. Failed admission returns `temporarily_unavailable`. `cleanup_expired(limit=100)` bounds deletion of expired flows, token rows and families independently, locks expired families before tokens, and retains all evidence for live families. It runs on admitted authorization and is callable by an operator maintenance job. Added expiry indexes to the new flow/family tables. Tests first failed on absent limits/cleanup, then passed. **Residual:** known public client IDs share a login budget and can be denied service by abusive clients; ingress IP/request/concurrency limits and load-based tuning remain necessary, including `/token`/invalid request pressure. Strict retention needs scheduled cleanup during idle periods.
2. Actual Google app configuration/secrets, stable production origin, verified host redirect URLs/client ID, and verified OIDC-subject-to-company provisioning are still operator inputs. No live Google or ChatGPT flow was attempted; fixture JWTs do not prove external eligibility/consent configuration.
3. Hosted OAuth family/refresh concurrency was not executed against PostgreSQL by this agent. SQLAlchemy tables, atomic predicates and row-lock statements support PostgreSQL, but real isolation/lock/race acceptance is still required.
4. Public self-service signup remains disabled because verified company membership/linkage is not available. Existing arbitrary external subjects are not silently treated as Google subjects. Operator identity mapping is required.
5. Provider code does not make platform callback-query logging safe; deployed logging exclusions, access restrictions and retention must be verified. Runtime suppression is integrated by root's shared security layer.
6. Original requested OAuth docs were absent after the interrupted implementation turn. Both requested documents are now present.

## Sources

Official sources are linked in `docs/OAUTH_RUNTIME.md`: MCP authorization/security guidance, Google OIDC documentation/reference, and OpenID Connect Core. Installed SDK source was inspected for actual AuthSettings, OAuthAuthorizationServerProvider, TokenHandler, AuthorizationHandler and RevocationHandler interfaces. No Amazon endpoint or credential was invented, and no deployment or live account mutation occurred.
