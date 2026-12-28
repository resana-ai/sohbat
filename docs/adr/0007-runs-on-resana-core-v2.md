# 0007 — Runs on Resana Core v2

Status: accepted. Supersedes the first design that registered at start-up with Core's product API.

Decision:

- **The manifest is a file**, `deploy/resana/product.yaml`: clients (`sohbat-web` public with PKCE,
  `sohbat-api` for `client_credentials`), roles, scopes (`agent: true` only for what tools need),
  tool classes, events, plans, notification templates. Core loads it; the optional `PUT /products`
  path stays off. Tests hold the manifest to the code (tool classes, scopes) and to Core's route table
  (the core scopes the platform client calls, and no more).
- **Tokens**: user tokens are verified against Core's JWKS with `aud ∈ {sohbat, resana}`. Core's MCP
  gateway sends an RFC 8693 exchanged token; Sohbat treats it as the person (or the agent Core names)
  and **does not ask policy again**, because the gateway already held an outward call for approval.
  A direct agent call with an `act` claim is still checked with `/policies/check` and `/approvals`.
  `act` is recorded in the audit entry.
- **Cookies** carry the product id (`sohbat_session`, `sohbat_refresh`, `sohbat_org`, `sohbat_oidc`);
  access tokens last 15 minutes, so the proxy swaps the refresh token before asking to sign in again.
- **Events** follow Core's convention: whole-CloudEvent contracts with `tenantid` required (a practice
  event uses the person's id), checked with Core's checker; consumed contracts are copied.
- **The platform client is an interface** (`sohbat_api.platform.Platform`) with an HTTP and a fake
  implementation; switching Core versions changed the client and the manifest, not the services.

Consequences: Core's approval UI (Copilot) is where a person approves an invitation; Sohbat shows no
approval screen of its own.
