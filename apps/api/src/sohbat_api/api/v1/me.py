"""The calling person: who they are, their candidate view, settings and data export."""

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from sohbat_api.deps import PlatformDep, SystemDB, UserDB
from sohbat_api.errors import STANDARD_ERRORS, problem_responses
from sohbat_api.models.interviews import HumanReviewRequest, Interview, Invitation
from sohbat_api.models.kits import KitVersion
from sohbat_api.models.sessions import Session
from sohbat_api.pagination import Cursor, Limit, paginate
from sohbat_api.problems import not_found
from sohbat_api.security import CurrentPrincipal
from sohbat_api.services import practice as practice_service
from sohbat_api.services import privacy
from sohbat_api.services.common import now
from sohbat_api.services.events import audit
from sohbat_api.services.reports import latest_sessions

router = APIRouter(tags=["me"], responses=problem_responses(*STANDARD_ERRORS))


class SettingsOut(BaseModel):
    practice_audio_keep_days: int
    plan_reminder_channel: str | None
    model_improvement_opt_in: bool
    locale: str


class SettingsPatch(BaseModel):
    practice_audio_keep_days: int | None = Field(default=None, description="1 or 30")
    plan_reminder_channel: str | None = None
    model_improvement_opt_in: bool | None = None
    locale: str | None = Field(default=None, pattern="^(fa|en)$")


@router.get("/me", operation_id="get_me")
async def get_me(principal: CurrentPrincipal, platform: PlatformDep) -> dict[str, Any]:
    """The signed-in user, their active organisation and role."""
    from sohbat_api.access import role_level

    role = None
    level = 0
    if principal.org_id:
        level, role = await role_level(platform, principal)
    return {
        "user_id": principal.sub,
        "org_id": principal.org_id,
        "orgs": sorted(principal.orgs),
        "role": role,
        "level": level,
        "scopes": sorted(principal.scopes),
        "name": principal.name,
    }


@router.get("/me/settings", operation_id="get_my_settings", response_model=SettingsOut)
async def get_settings_route(principal: CurrentPrincipal, session: UserDB) -> Any:
    row = await practice_service.user_settings(session, principal.sub)
    return row


@router.patch("/me/settings", operation_id="update_my_settings", response_model=SettingsOut)
async def patch_settings(body: SettingsPatch, principal: CurrentPrincipal, session: UserDB) -> Any:
    row = await practice_service.user_settings(session, principal.sub)
    data = body.model_dump(exclude_unset=True)
    if "practice_audio_keep_days" in data and data["practice_audio_keep_days"] not in {1, 30}:
        from sohbat_api.errors import Problem

        raise Problem(422, "validation-error", "practice_audio_keep_days must be 1 or 30")
    for key, value in data.items():
        setattr(row, key, value)
    return row


@router.get("/me/interviews", operation_id="list_my_interviews")
async def my_interviews(
    principal: CurrentPrincipal, session: SystemDB, limit: Limit = 20, cursor: Cursor = None
) -> dict[str, Any]:
    """The interviews a candidate took as themselves, what was measured and where they stand."""
    stmt = select(Invitation).where(Invitation.resana_user_id == principal.sub)
    rows, nxt = await paginate(
        session,
        stmt,
        created_at=Invitation.created_at,
        id_=Invitation.id,
        limit=limit,
        cursor=cursor,
    )
    interviews = {
        i.id: i
        for i in await session.scalars(
            select(Interview).where(Interview.id.in_({inv.interview_id for inv in rows}))
        )
    }
    versions = {
        v.id: v
        for v in await session.scalars(
            select(KitVersion).where(
                KitVersion.id.in_({i.kit_version_id for i in interviews.values()})
            )
        )
    }
    sessions = await latest_sessions(session, [inv.id for inv in rows])
    items: list[dict[str, Any]] = []
    for inv in rows:
        interview = interviews.get(inv.interview_id)
        sess = sessions.get(inv.id)
        version = versions.get(interview.kit_version_id) if interview else None
        items.append(
            {
                "session_id": sess.id if sess else None,
                "invitation_id": inv.id,
                "company": interview.company_name if interview else "",
                "title": interview.title if interview else "",
                "status": sess.status if sess else inv.status,
                "mode": sess.mode if sess else None,
                "ended_at": sess.ended_at.isoformat() if sess and sess.ended_at else None,
                "competencies": [
                    {"name_fa": c["name_fa"], "name_en": c.get("name_en", "")}
                    for c in (version.rubric_json if version else [])
                ],
                "human_decides": True,
            }
        )
    return {"items": items, "next_cursor": nxt}


@router.get("/me/interviews/{session_id}", operation_id="get_my_interview")
async def my_interview(
    session_id: str, principal: CurrentPrincipal, session: SystemDB
) -> dict[str, Any]:
    sess = await session.get(Session, session_id)
    inv = await session.get(Invitation, sess.invitation_id) if sess and sess.invitation_id else None
    if (
        sess is None
        or inv is None
        or inv.resana_user_id != principal.sub
        or sess.deleted_at is not None
    ):
        raise not_found("Interview not found")
    version = await session.get(KitVersion, sess.kit_version_id)
    request = await session.scalar(
        select(HumanReviewRequest).where(
            HumanReviewRequest.session_id == sess.id,
            HumanReviewRequest.requested_by == principal.sub,
        )
    )
    return {
        "session_id": sess.id,
        "status": sess.status,
        "mode": sess.mode,
        "completion": sess.completion,
        "measured": [
            {"name_fa": c["name_fa"], "name_en": c.get("name_en", "")}
            for c in (version.rubric_json if version else [])
        ],
        "human_review_request": {
            "status": request.status,
            "due_at": request.due_at.isoformat() if request.due_at else None,
        }
        if request
        else None,
        "rights": ["human_review", "deletion", "export"],
    }


@router.post(
    "/me/interviews/{session_id}/deletion-requests",
    status_code=202,
    operation_id="request_interview_deletion",
)
async def request_deletion(
    session_id: str, principal: CurrentPrincipal, session: SystemDB
) -> dict[str, Any]:
    """The candidate asks for their interview's data to go; it is executed within seven days."""
    from sohbat_api.errors import Problem

    sess = await session.get(Session, session_id)
    inv = await session.get(Invitation, sess.invitation_id) if sess and sess.invitation_id else None
    if sess is None or inv is None or inv.resana_user_id != principal.sub:
        raise not_found("Interview not found")
    if sess.deleted_at is not None:
        raise Problem(409, "deletion-pending", "A deletion request is already pending")
    from datetime import timedelta

    sess.deletion_due_at = now() + timedelta(days=7)
    audit(session, principal, tenant_id=sess.tenant_id, action="deletion.requested", target=sess.id)
    return {
        "session_id": sess.id,
        "status": "accepted",
        "due_by": (now() + timedelta(days=7)).isoformat(),
    }


@router.get("/me/export", operation_id="export_my_data")
async def export_me(
    principal: CurrentPrincipal, session: SystemDB, platform: PlatformDep
) -> dict[str, Any]:
    user = await platform.get_user(principal.sub)
    return await privacy.candidate_export(
        session, principal.sub, [user.email] if user.email else [], []
    )
