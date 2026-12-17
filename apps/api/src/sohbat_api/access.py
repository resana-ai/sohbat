"""Who may do what: Core organisation roles mapped to the spec's labels (§6 "scopes").

``org:admin`` (owner, admin) ⊃ ``org:recruiter`` ⊃ ``org:hiring_manager`` ⊃ ``org:interviewer`` ⊃
``org:viewer``. A recruiter builds kits and rounds and reviews reports; a hiring manager sees
reports and records decisions; an interviewer runs live sessions and sees only their own sessions'
reports. The role comes from Core's member list (a membership role) and is cached briefly.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Request

from sohbat_api.deps import PlatformDep, TenantDB
from sohbat_api.errors import Problem
from sohbat_api.security import CurrentPrincipal, Principal, ensure_relation

LEVELS: dict[str, int] = {
    "viewer": 1,
    "interviewer": 2,
    "hiring_manager": 3,
    "recruiter": 4,
    "admin": 5,
}
ROLE_LEVEL: dict[str, int] = {
    "owner": 5,
    "admin": 5,
    "recruiter": 4,
    "hiring_manager": 3,
    "interviewer": 2,
    "viewer": 1,
}


@dataclass(frozen=True, slots=True)
class Access:
    principal: Principal
    level: int
    role: str | None

    @property
    def user_id(self) -> str:
        return self.principal.sub

    @property
    def tenant_id(self) -> str:
        return self.principal.org_id or ""

    @property
    def is_service(self) -> bool:
        return self.principal.kind == "service"

    def can(self, label: str) -> bool:
        return self.is_service or self.level >= LEVELS[label]

    def require(self, label: str) -> None:
        if not self.can(label):
            raise Problem(403, "forbidden", "Not allowed", required_role=f"org:{label}")


async def role_level(platform: PlatformDep, principal: Principal) -> tuple[int, str | None]:
    if principal.org_id is None:
        raise Problem(400, "org-required", "Organization header required")
    await ensure_relation(platform, principal, "member")
    members = await platform.org_members(principal.org_id)
    mine = next((m.role for m in members if m.user_id == principal.sub), None)
    if mine is not None:
        return ROLE_LEVEL.get(mine, 0), mine
    # a person Core cannot list (service accounts, a stale cache): ask the relation check
    for role in ("admin", "recruiter"):
        if await platform.authz_check(
            subject=principal.subject, relation=role, object=f"org:{principal.org_id}"
        ):
            return LEVELS[role], role
    return 0, None


def access(
    scope: str | tuple[str, ...],
    label: str = "viewer",
    *,
    human: bool = False,
    service: bool = False,
) -> Callable[..., Awaitable[Access]]:
    """Dependency: the token has ``scope``, the caller holds ``label`` in the organisation and, if
    ``human``, is a person (not an agent). ``service=True`` also admits service tokens."""

    async def dependency(
        request: Request, principal: CurrentPrincipal, platform: PlatformDep, _db: TenantDB
    ) -> Access:
        wanted = (scope,) if isinstance(scope, str) else scope
        if not any(s in principal.scopes for s in wanted):
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=wanted[0])
        if human and not principal.is_human:
            raise Problem(
                403, "human-action-required", "A person must do this", requires_human=True
            )
        if principal.kind == "service":
            if not service:
                raise Problem(403, "forbidden", "Not allowed for service tokens")
            result = Access(principal, LEVELS["admin"], "service")
        else:
            level, role = await role_level(platform, principal)
            result = Access(principal, level, role)
            result.require(label)
        request.state.access = result
        return result

    return dependency
