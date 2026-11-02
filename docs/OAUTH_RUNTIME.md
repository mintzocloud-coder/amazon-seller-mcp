# Hosted MCP OAuth runtime

The backend hosts the MCP authorization server. `MCP_AUTH_MODE=hosted` uses Google OpenID Connect for human identity, then issues its own opaque, resource-bound MCP tokens. A separate external MCP authorization server is no longer required. `MCP_AUTH_MODE=external` retains the existing external JWT verifier for explicitly configured deployments.

This is implemented and locally tested, not live Google/ChatGPT/PostgreSQL acceptance. Public company signup defaults OFF. With PUBLIC_SIGNUP_ENABLED=true, an unknown cryptographically verified OIDC subject gets a new isolated company and non-admin identity; otherwise operator provisioning remains required. Amazon account approval is separate.

## Operator configuration

Set `PUBLIC_BASE_URL` to the final HTTPS origin without a trailing slash. Set `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET` from the configured Google OAuth web application through the secret-backed deployment mechanism. Register exactly `PUBLIC_BASE_URL/oauth/oidc/callback` in that Google application. Operator Google Cloud credentials are separate from this end-user application.

Defaults are issuer `https://accounts.google.com`, authorization endpoint `https://accounts.google.com/o/oauth2/v2/auth`, token endpoint `https://oauth2.googleapis.com/token`, and JWKS endpoint `https://www.googleapis.com/oauth2/v3/certs`. A deliberately configured alternative OIDC provider may override `OIDC_ISSUER`, `OIDC_AUTHORIZATION_URL`, `OIDC_TOKEN_URL`, and `OIDC_JWKS_URL`. Only RS256, a single exact audience and exact issuer, and authorization-code OIDC with S256 PKCE are supported. These endpoints are operator configuration, never caller input.

Run `python -m seller_backend.cli init-db` through the deployment migration job. It creates the `mcp_oauth_clients`, `mcp_oauth_flows`, `mcp_oauth_families`, and `mcp_oauth_tokens` tables in the application's database. App startup does not migrate production.

Set `MCP_OAUTH_CLIENT_ID` and `MCP_OAUTH_REDIRECT_URIS` (a JSON array of verified host-provided redirect URLs), then run `python -m seller_backend.cli register-client`. The registered client is public (`token_endpoint_auth_method=none`), has `seller.manage` scope, and supports authorization-code and refresh grants. Redirects must be exact HTTPS URLs without credentials, query strings or fragments. Wildcards and localhost HTTP redirects are not supported. Existing registration metadata cannot be silently replaced. Dynamic HTTP client registration is disabled.

Provision an independently verified OIDC identity with `python -m seller_backend.cli provision-oidc --issuer ISSUER --subject VERIFIED_OIDC_SUBJECT --company COMPANY` (optionally `--admin`). The command uses `oidc_subject(issuer, subject)`, which returns `oidc:` plus the SHA-256 digest of issuer, a NUL separator, and the verified subject. This issuer-qualified principal is the value stored in `identities` and used by owner connection provisioning. An email address, user-supplied company identifier, or arbitrary ChatGPT tool argument cannot create membership. Existing identities provisioned with an unrelated external issuer's subject must be deliberately mapped by an operator; the runtime never guesses that mapping.

## Browser and token flow

1. MCP discovery advertises the hosted issuer, S256 PKCE, token endpoint, revocation endpoint, and protected resource `PUBLIC_BASE_URL/mcp` through the official MCP SDK.
2. `/authorize` requires a registered client and exact redirect, `seller.manage`, S256 challenge, and the exact `resource` value. Durable admission permits a burst of 10 requests per registered client, replenishing one every 30 seconds, and a shared global burst of 60, replenishing one per second. Rejected requests create no flow. Admitted requests clean an expired batch and persist a short-lived opaque login ticket.
3. `/oauth/login` consumes the ticket once, creates upstream state, nonce, and a distinct PKCE verifier, and sets a Secure, HttpOnly, SameSite=Lax `__Host-` browser-binding cookie before redirecting to the configured identity provider.
4. `/oauth/oidc/callback` requires the same browser cookie and single-use state. It exchanges the upstream code once, checks the ID token's RSA signature, issuer, audience, authorized-party claim when present, expiry, issued-at, nonce, and subject. Signing keys are fetched only from the configured JWKS endpoint with a five-minute cache and bounded responses. An already provisioned principal continues; the opt-in signup path can atomically bootstrap an unknown verified principal without admin rights.
5. A local consent page identifies the registered client and `seller.manage` access. The same-origin POST needs its one-time hidden consent token and browser cookie. Cancel returns `access_denied`; approval issues a one-minute downstream authorization code and echoes the client's state.
6. `/token` requires the exact MCP `resource`. The SDK verifies the PKCE verifier and original redirect. The provider consumes the code atomically and issues a 15-minute access token and a refresh token with a 30-day absolute family lifetime. Refresh rotation invalidates previous access tokens and consumes the old refresh token; it cannot extend that absolute lifetime or widen scope.
7. Reusing a consumed authorization code or refresh token revokes its entire token family. `/revoke` revokes the related access and refresh tokens. Bearer checks verify expiry, resource, family state, and current identity membership on every request.

Only SHA-256 digests of opaque login, state, nonce, consent, code, access and refresh secrets are stored. The upstream PKCE verifier must be recoverable for its token exchange, so it is encrypted using the store's vault and cleared after successful verification. Upstream authorization codes, ID tokens, and Google access/refresh tokens are not retained. `cleanup_expired(limit=100)` removes at most that many expired flows, token rows and families per call. It locks expired families before removing their token rows and never removes code/refresh replay evidence while the family is live. Cleanup runs on admitted authorizations and can also be scheduled explicitly; low-traffic deployments need a periodic maintenance job for a strict retention SLA.

## Integration contract

`OAuthConfig.environment(base_url)` loads the identity configuration. `OAuthProvider(store, config, transport=None)` implements the MCP 1.30 `OAuthAuthorizationServerProvider` methods and `verify_token`. `seed_client(OAuthClientInformationFull(...))` is the synchronous administrative registration entry point; `register_client` is its async protocol counterpart.

Construct FastMCP with `auth_server_provider=provider` and `auth=provider.auth_settings()`. Do not also pass a token verifier in hosted mode. Register `provider.routes()` through `mcp.custom_route` **before** any `/oauth/{provider}/callback` wildcard: Starlette resolves routes in registration order. Wrap the resulting `streamable_http_app()` in `OAuthBoundary(app, provider.config)`, then the shared security middleware. `oauth_metadata` is exported for controlled schema migration.

The boundary is required: SDK 1.30 does not pass token-request `resource` to provider exchange methods. It also caps OAuth form bodies, rejects duplicate parameters, enforces the verifier grammar, and works around the SDK's public-client revocation model requiring an optional secret field by adding its empty representation when absent. The provider's exchange methods assume the SDK has already checked PKCE and redirect; they are internal interfaces, not standalone HTTP handlers.

## Remaining release gates

- Obtain the real stable HTTPS origin, Google application/consent configuration, client ID/secret, verified ChatGPT redirect URLs and public client ID, and verified company memberships. None were supplied or deployed during this implementation.
- Complete actual browser/Google/ChatGPT authorization, cancellation, restart, refresh and revocation acceptance. Local tests use real RSA-signed fixture ID tokens and injected HTTP transports.
- Validate hosted code/refresh rotation, replay revocation and callback consumption concurrently on PostgreSQL with production isolation and connection settings. The tables and atomic predicates are PostgreSQL-compatible, but SQLite tests are not PostgreSQL concurrency evidence.
- Configure and test ingress request/IP/concurrency limits for all OAuth endpoints. Durable authorization admission bounds persistent flow growth across replicas, but known public client IDs share a budget: an attacker can exhaust that client's login allocation. The limits are deliberately conservative and need capacity tuning after actual host acceptance. The application admission bucket is not an ingress DoS defense; invalid requests and `/token` traffic still need edge limits. Schedule bounded cleanup for low-traffic deployments if a strict retention SLA is required.
- Keep runtime dependency logs quiet, disable access logs, and configure platform request-log exclusions/redaction. Callback query strings contain temporary credentials. The shared application security middleware installs safe logging; cloud log-sink acceptance remains a deployment responsibility.
- Public signup requires verified company membership/linkage and a separate reviewed onboarding workflow. Unknown identities fail closed today. Client registration changes/revocation and data retention require operator procedures; there is no public account administration UI.

## Sources

- [MCP authorization specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization)
- [MCP security best practices](https://modelcontextprotocol.io/docs/2025-11-25/tutorials/security/security_best_practices)
- [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)
- [Google OIDC reference](https://developers.google.com/identity/openid-connect/reference)
- [OpenID Connect Core 1.0](https://openid.net/specs/openid-connect-core-1_0.html)
- Installed `mcp==1.30.0` provider, token, authorization, revocation and settings source was inspected directly to match the actual interfaces.
