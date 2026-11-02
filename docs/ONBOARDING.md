# Company and Amazon seller onboarding

The release supports opt-in self-service identity/company bootstrap after verified hosted OIDC login, plus operator-approved Amazon seller ownership. `PUBLIC_SIGNUP_ENABLED=false` is the default for private testing. With it enabled, an unknown verified issuer-qualified subject receives one generated company and a non-admin identity atomically. Repeat/concurrent logins reuse that identity; callers cannot select another company or grant operator privileges. No Amazon connection or rule is created. Company automation defaults ON, but writes still require connections, approved ownership and configured costs/limits. Live deployment and public Amazon eligibility remain prerequisites.

Seller and operator work takes place through authenticated ChatGPT/MCP tools after bootstrap. Browser pages are used for identity login and provider consent. Credentials and refresh tokens never need to be pasted into chat.

## Identities and operator authority

Each verified subject belongs to one company. In the current model `identities.admin=true` is a trusted **global operator role**, not an ordinary seller's company-admin role. A company owner does not acquire this role by signing in, consenting to Amazon, approving a seller or supplying a company identifier.

An infrastructure operator first configures the MCP OAuth client, identity provider and verified subject/company membership through the protected provisioning workflow in [OAUTH_RUNTIME.md](OAUTH_RUNTIME.md) and [SETUP.md](../SETUP.md). Hosted identity uses an issuer-qualified OIDC subject, not a caller-supplied email. Unknown subjects fail closed unless the explicitly enabled hosted signup path has completed cryptographic OIDC verification. The seller approval tool described below cannot bootstrap identities, create companies, change company memberships or grant administrative rights.

## Approve the company's regional seller account in ChatGPT

A trusted global operator must independently verify that the exact company owns the exact regional Amazon seller account before approving it. Use the organization's protected verification process, such as reviewed company records plus independently confirmed control of the Seller Central account. Keep the verification evidence in the approved operator record system; do not put credentials, authorization codes, tokens or sensitive business records into chat.

Invoke `admin_approve_seller` with:

| Argument | Required value |
|---|---|
| company | Existing company's exact internal identifier |
| region | NA, EU or FE |
| seller_id | Exact independently verified selling partner identifier |
| ownership_verified | Boolean `true`, attesting that independent verification is complete |

An authorized operator command can be phrased as: “I independently verified that company COMPANY owns seller SELLER in NA. Approve that regional seller binding.” The attestation must not be inferred from an OAuth callback parameter, a user login, a display name, a matching email or a successful Amazon token exchange.

The tool obtains the acting subject from the authenticated session before it processes the request. The boolean is required, has no permissive default and does not coerce a string or number into approval. `false` fails without writing. The backend then checks the global operator role and writes a `company.seller_verified` audit event with the binding in one transaction.

The result has a fixed status plus the approved target identifiers:

```json
{
  "status": "seller_approved",
  "company": "COMPANY",
  "region": "NA",
  "seller_id": "SELLER",
  "oauth_connection_required": true
}
```

This records permission for a future connection. It does not store a token, contact Amazon, create a connection or prove that a subsequently received token authorizes that seller.

A company can have one verified seller binding in each region. The same seller ID cannot belong to two companies within the same region. Exact repeated approval is idempotent. An existing regional binding cannot be overwritten through this tool; correcting a mistaken approval requires a separately reviewed operator migration. Each additional region requires independent approval even if the seller ID looks related or is identical.

## Seller consent and fresh-token verification

Public SP-API seller consent stays disabled until the application is eligible, configured and explicitly enabled with `SP_PUBLIC_ENABLED=true`. The existing private SP-API app does not automatically become an approved public app. Separate regional authorization and account eligibility still apply.

After operator approval, the provisioned seller uses `connect_amazon(provider='seller', region='NA')` (or the approved EU/FE region) from ChatGPT. The backend creates a short-lived single-use state bound to the authenticated subject, provider and region, and returns the fixed regional Seller Central consent URL. The seller signs in and grants consent on Amazon's site.

At the callback the backend:

1. Consumes and validates its own state and checks that the returned seller ID exactly matches the company's operator-approved regional binding.
2. Exchanges the temporary authorization code through Login with Amazon. The callback's seller ID remains untrusted input; it is not a signed identity assertion bound to that code.
3. Uses the **newly returned refresh token**, not an existing stored connection, to obtain access and retrieve marketplace participations from the fixed regional SP-API destination.
4. Selects an active marketplace in that region, then reads `GET /listings/2021-08-01/items/{approvedSellerId}` with `pageSize=1` and minimal listing summaries. This provider authorization probe must return an exact HTTP 200 with a valid bounded result. An empty valid listings result is accepted; no existing SKU is required.
5. Rechecks company membership/binding after provider calls and stores the new token only after the checks succeed.

Registry approval and token authorization are separate requirements. A caller cannot satisfy the second merely by substituting an approved seller ID into a callback that contains another seller's code. A denied, redirected, throttled, timed-out, malformed or oversized proof response fails closed, and an existing stored connection is not replaced by the failed attempt. The temporary state/code may already be consumed, so the seller starts a new connection attempt after the issue is resolved.

The proof uses Inventory and Order Tracking or Product Listing permissions according to Amazon's current role mappings. Missing app roles, marketplace access or approval can block connection even when ownership records are correct. Do not bypass a failed probe or use marketplace participations alone as proof of seller identity: that response does not identify the seller ID.

The probe is an authorization check against Amazon's seller-scoped resource, not a cryptographic seller-ID assertion returned by the token endpoint. Before enabling public consent, acceptance must demonstrate both a successful intended account and a negative case using another authorized account's token with the approved seller ID. Local injected provider tests verify application behavior; they do not prove Amazon's live enforcement or application eligibility.

## Private-owner and Ads paths

The existing private-owner path remains a protected operator CLI workflow. Inject `OWNER_SP_REFRESH_TOKEN` through the approved secret mechanism and run `connect-owner` only as a trusted provisioned operator with the independently verified subject, region and seller ID. Never place the token in command arguments, chat or plugin files. This privileged bootstrap path is not a public self-service route and does not establish evidence that public seller OAuth has been accepted.

Ads approval and consent are separate from seller approval. `ADS_APPROVED` remains off until eligibility and credentials exist. An Ads profile must pass the existing seller/marketplace/currency ownership checks before binding or operations; approving a seller does not automatically approve Ads access, expose unrelated profiles or activate advertising automation.

## Registration and validation

`register_onboarding_tools(safe_tool, subject, store)` registers only `admin_approve_seller(company, region, seller_id, ownership_verified)`. Call it from the existing authenticated/safe tool registration boundary. Registration itself performs no database or provider action. The host supplies the actor through `subject()`; no caller actor, token or credential argument exists. The function delegates role, immutable regional ownership and auditing to `CompanyOnboarding.approve_seller`.

`tests/test_onboarding_tools.py` covers the actual FastMCP input schema, strict attestation, authentication ordering, nonoperator/unknown denial, exact idempotent binding, immutable and cross-company constraints, audit behavior, unchanged identities/admin rights and absence of token connections. `tests/test_onboarding.py` covers independent registry checks and fresh-token proof failure/success boundaries.

Release evidence still required: actual verified memberships/ownership records; public app and role eligibility; cloud identities/secrets/log exclusions; PostgreSQL concurrent authorization; real Seller Central callback positive/negative tests for intended regions; and ChatGPT tool discovery/approval/consent round-trip. No such cloud/provider actions are performed merely by creating or registering this tool. See [PRODUCTION_GATES.md](PRODUCTION_GATES.md).

## Official provider references reviewed 2026-10-26

- [Website authorization workflow](https://developer-docs.amazon.com/sp-api/docs/website-authorization-workflow)
- [Search listings items](https://developer-docs.amazon.com/sp-api/reference/searchlistingsitems)
- [Marketplace participations](https://developer-docs.amazon.com/sp-api/reference/getmarketplaceparticipations)
- [Marketplace IDs](https://developer-docs.amazon.com/sp-api/docs/marketplace-ids)
- [Operation role mappings](https://developer-docs.amazon.com/sp-api/docs/role-mappings)


## Seller setup status

`account_setup_status` returns only the authenticated company's ID, ordinary seller/operator role, approved regions, safe connection metadata and the next setup step. A new seller can share this company ID with the trusted operator for independent seller-ownership verification. It exposes neither tokens nor the OIDC principal and cannot choose another company.
