"""MCP server of this product, mounted at ``/mcp`` (Streamable HTTP, stateless JSON).

Core's MCP gateway publishes the tools as ``sohbat.<tool>`` and enforces each tool's authority
class (README §5). Tools authenticate exactly like REST (same token, same scope, same role) and
answer ``pending_approval`` / ``requires_human`` per the contract instead of acting on their own.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import SimpleNamespace
from typing import Any, cast

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError as SdkToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.types import ASGIApp

from sohbat_api import __version__
from sohbat_api.access import Access, role_level
from sohbat_api.db import SessionMaker
from sohbat_api.errors import Problem
from sohbat_api.platform import Platform
from sohbat_api.security import Principal, ensure_relation, principal_from_claims
from sohbat_api.security import decode_token as decode_token  # the registry reads it from here
from sohbat_api.services.blob import BlobStore
from sohbat_api.settings import Settings
from sohbat_common.bus import Bus


class Authority(StrEnum):
    READ = "read"
    WRITE = "write"
    OUTWARD = "outward"
    CRITICAL = "critical"


@dataclass
class ToolDeps:
    sessionmaker: SessionMaker
    platform: Platform
    settings: Settings
    bus: Bus
    blob: BlobStore | None = None
    app: Any = None  # the API itself: actions call its routes in this process


class ToolError(SdkToolError):
    """Shown to the agent as a tool error; carries the RFC 9457 slug for machines."""

    def __init__(self, slug: str, message: str) -> None:
        super().__init__(f"{slug}: {message}")
        self.slug = slug


async def authorize(
    ctx: Context,
    tool_deps: ToolDeps,
    *,
    scope: str,
    label: str | None = None,
    personal: bool = False,
) -> tuple[Principal, Access | None]:
    """Same checks as the REST endpoint the tool mirrors: a valid token, the scope, the
    organisation (and the role it needs). ``personal`` tools act for the person themselves."""
    request = ctx.request_context.request
    if request is None:
        raise ToolError("unauthenticated", "Authentication required")
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise ToolError("unauthenticated", "Authentication required")
    token = auth[7:]
    try:
        claims = await decode_token(token)
        principal = principal_from_claims(claims, token, request.headers.get("x-resana-org"))
        if scope not in principal.scopes:
            raise ToolError("insufficient-scope", f"Missing scope {scope}")
        if principal.orgs and principal.org_id and principal.org_id not in principal.orgs:
            raise ToolError("forbidden", "The token is not for this organisation")
        if principal.org_id is None and len(principal.orgs) == 1:
            from dataclasses import replace

            principal = replace(principal, org_id=next(iter(principal.orgs)))
        if personal:
            return principal, None
        await ensure_relation(tool_deps.platform, principal, "member")
        level, role = await role_level(tool_deps.platform, principal)
        who = Access(principal, level, role)
        if label is not None:
            who.require(label)
    except Problem as exc:
        raise ToolError(exc.slug, exc.detail or exc.title) from exc
    return principal, who


async def count_call(tool_deps: ToolDeps, principal: Principal) -> None:
    """The tools' own rate limit, per person and agent. A mounted server has its own ``app`` on the
    request, so the counter comes from the API that the tools belong to."""
    from sohbat_api.ratelimit import check

    if getattr(getattr(tool_deps.app, "state", None), "limiter", None) is not None:
        request = cast(Request, SimpleNamespace(app=tool_deps.app))
        await check(request, None, "mcp", f"{principal.agent or 'person'}:{principal.sub}")


def arguments_of(ctx: Any) -> dict[str, Any]:
    """The tool's arguments exactly as they arrived, before any default of ours. Core compares them
    with what the person approved, so nothing may be added, left out or put in another form."""
    params = ctx.request_context.params or {}
    return dict(params.get("arguments") or {})


async def gate(
    tool_deps: ToolDeps,
    principal: Principal,
    *,
    authority: Authority,
    action: str,
    arguments: dict[str, Any],
    summary: str,
    draft_id: str | None = None,
) -> dict[str, Any] | None:
    """Return the contract response instead of acting, or ``None`` when the tool may proceed.

    - ``critical``: never executed from MCP → ``{"status": "requires_human", "draft_id": …}``.
    - ``outward`` by an agent outside its autonomy limits → ``{"status": "pending_approval",
      "approval_id": …}``; the approval card shows ``payload``.
    - a call that arrives through Core's gateway (an exchanged token) was held for approval in Core
      already (README "MCP"): it is carried out, and recorded with who acted.

    ``arguments`` (see ``arguments_of``) goes unchanged into both the policy question and the
    approval: a pass is used only for the content a person approved. Names and other words for the
    person go in ``summary``. The approval carries no run id: Core leaves the pass only without one.
    """
    if authority is Authority.CRITICAL:
        return {"status": "requires_human", "draft_id": draft_id}
    if authority is Authority.OUTWARD and principal.agent is not None and not principal.via_core:
        platform = tool_deps.platform
        decision = await platform.policy_check(
            agent=principal.agent,
            on_behalf_of=principal.sub,
            action=action,
            org_id=principal.org_id,
            run_id=principal.run_id,
            arguments=arguments,
        )
        if decision == "deny":
            raise ToolError("forbidden", "Not allowed by the autonomy policy")
        if decision == "approval":
            approval_id = await platform.request_approval(
                agent=principal.agent,
                on_behalf_of=principal.sub,
                action=action,
                summary=summary,
                payload=arguments,
                org_id=principal.org_id,
            )
            return {"status": "pending_approval", "approval_id": approval_id}
    return None


def build_mcp(settings: Settings, tool_deps: ToolDeps) -> tuple[MCPServer[Any], ASGIApp]:
    from sohbat_api.mcp.once import OnceServer
    from sohbat_api.mcp.tools import CATALOG, register

    server = OnceServer(
        "sohbat",
        version=__version__,
        instructions=(
            "sohbat tools: AI interviews. Reports always need a person's review and never contain a "
            "hiring decision. Respect the authority class of every tool; sending an invitation to a "
            "candidate needs approval."
        ),
    )
    server.deps = tool_deps
    server.changing = frozenset(
        name for name, (authority, _) in CATALOG.items() if authority is not Authority.READ
    )
    register(server, tool_deps)
    app = server.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=settings.mcp_allowed_hosts),
    )
    return server, app
