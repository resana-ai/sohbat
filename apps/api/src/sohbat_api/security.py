"""Sign in with Resana: OIDC bearer tokens, scopes, active organisation and product relations.

- Tokens are verified against Resana identity's JWKS (RS256/ES256, issuer, audience).
- ``X-Resana-Org`` selects the active organisation; membership and product relations
  (e.g. ``sohbat_admin``) come from Core's authorisation (OpenFGA) via the Platform API, briefly
  cached.
- Agent tokens carry an ``act`` claim (RFC 8693); "human-only" actions reject them with 403.
- Service tokens (client credentials of a product or a customer system) carry
  ``token_type=service`` (or Resana Core's ``resana_actor=service``); they never pass a
  human-only check either.
"""

from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from functools import cache
from typing import Annotated, Any

import anyio
import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from sohbat_api.errors import Problem
from sohbat_api.platform import Platform, get_platform
from sohbat_api.settings import get_settings

bearer = HTTPBearer(auto_error=False, description="Access token from Sign in with Resana")


@dataclass(frozen=True, slots=True)
class Principal:
    sub: str
    scopes: frozenset[str]
    org_id: str | None
    token: str = field(repr=False, default="")
    name: str | None = None
    agent: str | None = None  # set when an agent acts on behalf of `sub`
    kind: str = "user"  # user | service | agent
    orgs: frozenset[str] = frozenset()  # organisations the token was issued for (``orgs`` claim)
    client_id: str | None = None  # the OAuth client (service tokens: the calling product)
    product: str | None = None
    via_core: bool = False  # an exchanged token: Core's gateway ran policy and approvals already
    act: dict[str, Any] | None = None  # who acted for the person (Core's run and agent)

    @property
    def run_id(self) -> str | None:
        """The agent run the call belongs to: Core finds the approval of exactly this run by it."""
        link: Any = self.act
        while isinstance(link, dict):
            if run := link.get("run") or link.get("run_id"):
                return str(run)[:120]
            link = link.get("act")
        return None

    @property
    def is_agent(self) -> bool:
        return self.agent is not None

    @property
    def is_human(self) -> bool:
        """A person acting for themselves — not an agent, not a service account."""
        return self.kind == "user" and self.agent is None

    @property
    def subject(self) -> str:
        return f"user:{self.sub}"


# Set by mcp/registry.py around the one route behind a tool, after the tool's approval gate let it
# pass, so that the token is not checked twice. A route for people only still refuses an agent.
CLEARED: ContextVar[Principal | None] = ContextVar("sohbat_cleared", default=None)


@cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(str(get_settings().oidc_jwks_url), cache_keys=True, lifespan=300)


async def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        key = await anyio.to_thread.run_sync(_jwks().get_signing_key_from_jwt, token)
        claims: dict[str, Any] = jwt.decode(
            token,
            key.key,
            algorithms=["RS256", "ES256"],
            audience=[settings.oidc_audience, "resana"],
            issuer=str(settings.oidc_issuer).rstrip("/"),
            options={"require": ["exp", "iat", "sub"]},
        )
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise Problem(401, "invalid-token", "Invalid or expired token") from exc
    return claims


def principal_from_claims(claims: dict[str, Any], token: str, org_id: str | None) -> Principal:
    """The caller of a Core token: a person, a service of a product or an agent.

    Core's MCP gateway calls this product with an RFC 8693 exchanged token (``token_type:
    exchanged``): ``sub`` is the person, ``org_id`` the organisation, ``act`` says Core acted for a
    run and an agent. Policy and approvals were decided in Core before the call, so such a call is
    ``via_core`` and is not asked again; it is recorded with ``act``.
    """
    # A delegation is scoped by Core, even when this person belongs to several workspaces.
    if (
        claims.get("token_type") == "exchanged"
        and org_id is not None
        and org_id != claims.get("org_id")
    ):
        raise Problem(403, "org-mismatch", "Delegation is not valid for this organization")
    scope = claims.get("scope", "")
    scopes = frozenset(scope.split() if isinstance(scope, str) else scope)
    act = claims.get("act")
    act_claim = act if isinstance(act, dict) else None
    exchanged = claims.get("token_type") == "exchanged"
    service = claims.get("token_type") == "service" or claims.get("resana_actor") == "service"
    if exchanged:
        agent = claims.get("agent_id") or (act_claim.get("agent") if act_claim else None)
    else:
        agent = act_claim.get("sub") if act_claim else None
    kind = "agent" if agent else "service" if service else "user"
    raw_orgs = claims.get("orgs") or []
    orgs = frozenset(str(o if isinstance(o, str) else o.get("id", "")) for o in raw_orgs)
    claimed_org = claims.get("org_id")
    if exchanged:
        org_id = claimed_org if isinstance(claimed_org, str) else None
        orgs = frozenset({org_id}) if org_id else frozenset()
    return Principal(
        sub=str(claims["sub"]),
        scopes=scopes,
        org_id=org_id,
        token=token,
        name=claims.get("name"),
        agent=agent,
        kind=kind,
        orgs=orgs,
        client_id=claims.get("client_id") or claims.get("azp"),
        product=claims.get("product"),
        via_core=exchanged,
        act=act_claim,
    )


async def current_principal(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    x_resana_org: Annotated[
        str | None, Header(description="Active organisation id (org_…)")
    ] = None,
) -> Principal:
    if creds is None:
        raise Problem(401, "unauthenticated", "Authentication required")
    cleared = CLEARED.get()
    if cleared is not None and cleared.token == creds.credentials:
        return cleared  # the token was checked a moment ago, in the tool that calls this route
    claims = await decode_token(creds.credentials)
    principal = principal_from_claims(claims, creds.credentials, x_resana_org)
    if principal.kind != "service" and principal.orgs:
        if principal.org_id is None and len(principal.orgs) == 1:
            principal = replace(principal, org_id=next(iter(principal.orgs)))
        elif principal.org_id is not None and principal.org_id not in principal.orgs:
            raise Problem(
                403, "forbidden", "Not allowed", detail="the token is not for this organisation"
            )
    return principal


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]


def require_scope(scope: str) -> Callable[..., Awaitable[Principal]]:
    async def dependency(principal: CurrentPrincipal) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        return principal

    return dependency


async def ensure_relation(platform: Platform, principal: Principal, *relations: str) -> str:
    """Return the first relation the principal holds on its active org, or raise 403."""
    if principal.org_id is None:
        raise Problem(400, "org-required", "Organization header required")
    for relation in relations:
        if await platform.authz_check(
            subject=principal.subject, relation=relation, object=f"org:{principal.org_id}"
        ):
            return relation
    raise Problem(403, "forbidden", "Not allowed", required_relation=list(relations))


def require(
    scope: str, *relations: str, human_only: bool = False
) -> Callable[..., Awaitable[Principal]]:
    """Scope + org membership/relation (+ optionally "a person, not an agent") in one dependency.

    ``require("sohbat.things:write", "sohbat_admin", "admin")`` passes if the token has the
    scope and the user holds any of the relations on the ``X-Resana-Org`` organisation
    (default: ``member``).
    """

    async def dependency(
        request: Request,
        principal: CurrentPrincipal,
        platform: Annotated[Platform, Depends(get_platform)],
    ) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if human_only and principal.is_agent:
            raise Problem(403, "human-only", "Only a person can do this")
        relation = await ensure_relation(platform, principal, *(relations or ("member",)))
        request.state.relation = relation
        return principal

    return dependency
