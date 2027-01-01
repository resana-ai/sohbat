"""AI interview rounds, invitations, the public link and alternative-path requests (spec §6)."""

from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api import ratelimit
from sohbat_api.access import Access, access
from sohbat_api.concurrency import check_if_match, set_etag
from sohbat_api.deps import PlatformDep, SettingsDep, TenantDB
from sohbat_api.errors import STANDARD_ERRORS, Problem, problem_responses
from sohbat_api.idempotency import IdempotentRoute, invitation_replay
from sohbat_api.listing import Listed, contains, folded, listing
from sohbat_api.models.interviews import AlternativeRequest, Interview, Invitation
from sohbat_api.models.kits import Kit, KitVersion
from sohbat_api.pagination import Cursor, Limit, paginate
from sohbat_api.problems import not_found
from sohbat_api.services import invites as svc
from sohbat_api.services import rooms
from sohbat_api.services.common import dec, now
from sohbat_api.services.events import audit
from sohbat_api.services.kits import scheduling_version
from sohbat_common.ids import new_id

router = APIRouter(
    tags=["interviews"], route_class=IdempotentRoute, responses=problem_responses(*STANDARD_ERRORS)
)
Read = Annotated[
    Access,
    Depends(
        access(
            ("sohbat.reports:read", "sohbat.interviews:read", "sohbat.interviews:write"),
            "recruiter",
            service=True,
        )
    ),
]
Write = Annotated[Access, Depends(access("sohbat.interviews:write", "recruiter", service=True))]
Channel = Literal["sms", "email", "telegram", "bale", "link"]
Mode = Literal["voice", "audio_low", "text", "async"]


class InterviewCreate(BaseModel):
    kit_id: str
    kit_version_id: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, max_length=200)
    deadline_days: int | None = Field(default=None, ge=1, le=14)
    allowed_modes: list[Mode] = Field(default_factory=list)
    public_link: bool = False
    max_public_sessions: int = Field(default=500, ge=1, le=5000)
    about_text: str = Field(default="", max_length=2000)
    notice_text: str = Field(default="", max_length=1500)
    alt_path_contact: str | None = Field(default=None, max_length=200)
    company_name: str | None = Field(default=None, max_length=200)
    external_ref: str | None = Field(default=None, max_length=120)


class InterviewPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    deadline_days: int | None = Field(default=None, ge=1, le=14)
    allowed_modes: list[Mode] | None = None
    about_text: str | None = Field(default=None, max_length=2000)
    notice_text: str | None = Field(default=None, max_length=1500)
    alt_path_contact: str | None = Field(default=None, max_length=200)
    public_link_enabled: bool | None = None


class CandidateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=200)
    external_ref: str | None = Field(default=None, max_length=120)
    resana_user_id: str | None = Field(default=None, max_length=40)


class InviteIn(BaseModel):
    channel: Channel
    candidates: list[CandidateIn] = Field(min_length=1, max_length=2000)
    deadline_days: int | None = Field(default=None, ge=1, le=14)


class ImportIn(BaseModel):
    csv: str = Field(
        max_length=2_000_000, description="CSV text with columns name, phone, email, external_ref"
    )
    channel: Channel
    deadline_days: int | None = Field(default=None, ge=1, le=14)


class ExtendIn(BaseModel):
    days: int = Field(ge=1, le=14)


class ResolveIn(BaseModel):
    resolution: Literal["ai_path_kept", "offered", "closed", "other"]


async def interview_view(
    session: Any, settings: Any, interview: Interview, *, detail: bool = False
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": interview.id,
        "interview_id": interview.id,
        "title": interview.title,
        "language": interview.language,
        "duration_min": interview.duration_min,
        "status": interview.status,
        "kit_version_id": interview.kit_version_id,
        "deadline_days": interview.deadline_days,
        "allowed_modes": interview.allowed_modes,
        "public_link_enabled": interview.public_link_enabled,
        "created_at": interview.created_at.isoformat(),
        "external_ref": interview.external_ref,
        "version": interview.version,
    }
    if detail:
        link = await svc.active_link(session, interview.id)
        version = await session.get(KitVersion, interview.kit_version_id)
        kit = await session.get(Kit, version.kit_id) if version else None
        counts: dict[str, int] = {}
        for status in (
            await session.scalars(
                select(Invitation.status).where(Invitation.interview_id == interview.id)
            )
        ).all():
            counts[status] = counts.get(status, 0) + 1
        out.update(
            about_text=interview.about_text,
            notice_text=interview.notice_text,
            alt_path_contact=interview.alt_path_contact,
            company_name=interview.company_name,
            retention_days=interview.retention_days,
            invitations=counts,
            public_link={
                "url": await svc.link_url(session, settings, link, interview.language),
                "used": link.used_count if link else 0,
                "max_sessions": link.max_sessions if link else 0,
            }
            if link
            else None,
            kit={
                "hash": version.content_hash[:19],
                "version": version.version,
                "title": version.title,
                "retired": kit is None
                or kit.status != "published"
                or kit.current_version_id != version.id,
            }
            if version
            else None,
        )
    return out


InterviewSort = Literal["-created", "created", "title", "duration", "-duration"]


async def interview_page(
    session: AsyncSession,
    tenant_id: str,
    *,
    status: str | None = None,
    q: str | None = None,
    language: str | None = None,
    max_minutes: int | None = None,
    sort: str = "-created",
    limit: int = 20,
    cursor: str | None = None,
) -> Listed[Interview]:
    """The company's interview rounds, searched in the database: for the page, the API and the assistant."""
    stmt = select(Interview).where(Interview.tenant_id == tenant_id, *contains(q, Interview.title))
    if status:
        stmt = stmt.where(Interview.status == status)
    if language:
        stmt = stmt.where(Interview.language == language)
    if max_minutes:
        stmt = stmt.where(Interview.duration_min <= max_minutes)
    sorts = {
        "created": Interview.created_at,
        "title": folded(Interview.title),
        "duration": Interview.duration_min,
    }
    return await listing(
        session, stmt, sorts=sorts, sort=sort, id_=Interview.id, limit=limit, cursor=cursor
    )


@router.get("/interviews", operation_id="list_interviews")
async def list_interviews(
    who: Read,
    session: TenantDB,
    settings: SettingsDep,
    status: Literal["open", "closed"] | None = None,
    q: Annotated[str | None, Query(max_length=100, description="Words of the title")] = None,
    language: Literal["fa", "en"] | None = None,
    max_minutes: Annotated[int | None, Query(ge=1, le=600)] = None,
    sort: InterviewSort = "-created",
    limit: Limit = 20,
    cursor: Cursor = None,
) -> dict[str, Any]:
    page = await interview_page(
        session,
        who.tenant_id,
        status=status,
        q=q,
        language=language,
        max_minutes=max_minutes,
        sort=sort,
        limit=limit,
        cursor=cursor,
    )
    return {
        "items": [await interview_view(session, settings, r) for r in page.rows],
        "next_cursor": page.next_cursor,
        "total": page.total,
    }


@router.post("/interviews", status_code=201, operation_id="create_interview")
async def create_interview(
    body: InterviewCreate,
    who: Write,
    session: TenantDB,
    platform: PlatformDep,
    settings: SettingsDep,
    response: Response,
) -> dict[str, Any]:
    version = await scheduling_version(session, who.tenant_id, body.kit_id, body.kit_version_id)
    org = await svc.org_settings(session, who.tenant_id)
    alt = body.alt_path_contact or org.alt_path_contact
    if not alt:
        raise Problem(
            422,
            "validation-error",
            "An alternative-path contact (e-mail or phone) is required",
            field="alt_path_contact",
        )
    company = (
        body.company_name
        or org.company_name
        or (await platform.org_profile(who.tenant_id)).get("name", "")
    )
    modes = [m for m in (body.allowed_modes or org.allowed_modes or version.modes)]
    if "text" not in modes:
        modes.append("text")  # the text mode is always open
    interview = Interview(
        id=new_id("int"),
        tenant_id=who.tenant_id,
        kit_version_id=version.id,
        title=body.title or version.title,
        language=version.language,
        duration_min=version.duration_min,
        status="open",
        deadline_days=body.deadline_days or org.default_deadline_days,
        allowed_modes=modes,
        public_link_enabled=body.public_link,
        retention_days=org.recording_retention_days,
        alt_path_contact=alt,
        about_text=body.about_text,
        notice_text=body.notice_text,
        company_name=company,
        external_ref=body.external_ref,
        created_by=who.user_id,
    )
    session.add(interview)
    await session.flush()
    if body.public_link:
        await svc.create_interview_link(session, interview, max_sessions=body.max_public_sessions)
    audit(
        session,
        who.principal,
        tenant_id=who.tenant_id,
        action="interview.created",
        target=interview.id,
    )
    set_etag(response, interview.version)
    return await interview_view(session, settings, interview, detail=True)


async def _get(session: Any, interview_id: str) -> Interview:
    return await svc.get_interview(session, interview_id)


@router.get("/interviews/{interview_id}", operation_id="get_interview")
async def get_interview(
    interview_id: str, _who: Read, session: TenantDB, settings: SettingsDep, response: Response
) -> dict[str, Any]:
    interview = await _get(session, interview_id)
    set_etag(response, interview.version)
    return await interview_view(session, settings, interview, detail=True)


@router.patch("/interviews/{interview_id}", operation_id="update_interview")
async def patch_interview(
    interview_id: str,
    body: InterviewPatch,
    who: Write,
    session: TenantDB,
    settings: SettingsDep,
    response: Response,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    interview = await svc.get_interview(session, interview_id, lock=True)
    check_if_match(if_match, interview.version)
    data = body.model_dump(exclude_unset=True)
    if data.get("allowed_modes") is not None and "text" not in data["allowed_modes"]:
        data["allowed_modes"] = [*data["allowed_modes"], "text"]
    link_flag = data.pop("public_link_enabled", None)
    for key, value in data.items():
        if value is not None:
            setattr(interview, key, value)
    if link_flag is not None and interview.status == "open":
        interview.public_link_enabled = link_flag
        link = await svc.active_link(session, interview.id)
        if link_flag and link is None:
            await svc.create_interview_link(session, interview)
    interview.version += 1
    audit(
        session,
        who.principal,
        tenant_id=who.tenant_id,
        action="interview.updated",
        target=interview.id,
    )
    set_etag(response, interview.version)
    return await interview_view(session, settings, interview, detail=True)


@router.post("/interviews/{interview_id}/close", operation_id="close_interview")
async def close(
    interview_id: str, who: Write, session: TenantDB, settings: SettingsDep
) -> dict[str, Any]:
    interview = await svc.get_interview(session, interview_id, lock=True)
    await svc.close_interview(session, interview)
    audit(
        session,
        who.principal,
        tenant_id=who.tenant_id,
        action="interview.closed",
        target=interview.id,
    )
    return await interview_view(session, settings, interview, detail=True)


def _invitation_view(inv: Invitation, *, detail: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": inv.id,
        "interview_id": inv.interview_id,
        "status": inv.status,
        "channel": inv.channel,
        "candidate_name": dec(inv.tenant_id, inv.candidate_name_enc),
        "external_ref": inv.external_ref,
        "expires_at": inv.expires_at.isoformat(),
        "created_at": inv.created_at.isoformat(),
        "source": inv.source,
        "reminders_sent": inv.reminders_sent,
        "resume_count": inv.resume_count,
    }
    if detail:
        out["contact"] = {
            "phone": dec(inv.tenant_id, inv.phone_enc),
            "email": dec(inv.tenant_id, inv.email_enc),
        }
        out["delivery"] = [
            {k: v for k, v in d.items() if k != "pending_token"} for d in inv.delivery
        ]
    return out


@router.post(
    "/interviews/{interview_id}/invitations", status_code=201, operation_id="create_invitations"
)
async def invite(
    interview_id: str,
    body: InviteIn,
    who: Write,
    session: TenantDB,
    platform: PlatformDep,
    settings: SettingsDep,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    if (receipt := invitation_replay(request, response)) is not None:
        return receipt
    await ratelimit.check(request, response, "invite_bulk", who.tenant_id)
    ent_limit = 500
    try:
        ent = await platform.entitlements(who.tenant_id)
        ent_limit = ent.limit("invite_rows", 500) or 500
        if ent_limit < 0:
            ent_limit = 2000
    except Problem:
        pass
    interview = await svc.get_interview(session, interview_id, lock=True)
    items, skipped = await svc.create_invitations(
        session,
        platform,
        settings,
        interview,
        [c.model_dump() for c in body.candidates],
        channel=body.channel,
        deadline_days=body.deadline_days,
        created_by=who.user_id,
        row_limit=ent_limit,
    )
    return {"items": items, "skipped": skipped}


@router.post(
    "/interviews/{interview_id}/invitation-imports",
    status_code=201,
    operation_id="import_invitations",
)
async def import_invitations(
    interview_id: str,
    body: ImportIn,
    who: Write,
    session: TenantDB,
    platform: PlatformDep,
    settings: SettingsDep,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    if (receipt := invitation_replay(request, response)) is not None:
        return receipt
    await ratelimit.check(request, response, "invite_bulk", who.tenant_id)
    interview = await svc.get_interview(session, interview_id, lock=True)
    rows, errors = svc.parse_csv(body.csv.encode(), row_limit=500)
    items, skipped = await svc.create_invitations(
        session,
        platform,
        settings,
        interview,
        rows,
        channel=body.channel,
        deadline_days=body.deadline_days,
        created_by=who.user_id,
        row_limit=500,
    )
    for s in skipped:
        s["csv_row"] = rows[s["row"] - 1]["_row"]
    return {"items": items, "skipped": skipped, "row_errors": errors}


@router.get("/interviews/{interview_id}/invitations", operation_id="list_invitations")
async def list_invitations(
    interview_id: str,
    _who: Read,
    session: TenantDB,
    status: str | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> dict[str, Any]:
    await _get(session, interview_id)
    stmt = select(Invitation).where(Invitation.interview_id == interview_id)
    if status:
        stmt = stmt.where(Invitation.status == status)
    rows, nxt = await paginate(
        session,
        stmt,
        created_at=Invitation.created_at,
        id_=Invitation.id,
        limit=limit,
        cursor=cursor,
    )
    return {"items": [_invitation_view(r) for r in rows], "next_cursor": nxt}


async def _invitation(session: Any, invitation_id: str) -> Invitation:
    inv: Invitation | None = await session.get(Invitation, invitation_id)
    if inv is None:
        raise not_found("Invitation not found")
    return inv


async def _editable_invitation(session: Any, invitation_id: str) -> tuple[Invitation, Interview]:
    # Match close_interview's lock order. Re-read after a concurrent edit commits.
    candidate = await _invitation(session, invitation_id)
    interview = await svc.get_interview(session, candidate.interview_id, lock=True)
    if interview.status != "open":
        raise Problem(409, "interview-closed", "This interview round is closed")
    await session.refresh(candidate, with_for_update=True)
    return candidate, interview


@router.get("/invitations/{invitation_id}", operation_id="get_invitation")
async def get_invitation(invitation_id: str, _who: Read, session: TenantDB) -> dict[str, Any]:
    return _invitation_view(await _invitation(session, invitation_id), detail=True)


@router.post("/invitations/{invitation_id}/remind", operation_id="remind_invitation")
async def remind(
    invitation_id: str, _who: Write, session: TenantDB, platform: PlatformDep, settings: SettingsDep
) -> dict[str, Any]:
    inv, interview = await _editable_invitation(session, invitation_id)
    if not await svc.remind(session, platform, settings, inv, interview):
        raise Problem(409, "invalid-transition", "No reminder can be sent for this invitation now")
    return _invitation_view(inv, detail=True)


@router.post("/invitations/{invitation_id}/revoke", operation_id="revoke_invitation")
async def revoke(invitation_id: str, who: Write, session: TenantDB) -> dict[str, Any]:
    inv, _ = await _editable_invitation(session, invitation_id)
    await svc.revoke(session, inv)
    audit(
        session, who.principal, tenant_id=who.tenant_id, action="invitation.revoked", target=inv.id
    )
    return _invitation_view(inv)


@router.post("/invitations/{invitation_id}/extend", operation_id="extend_invitation")
async def extend(
    invitation_id: str, body: ExtendIn, who: Write, session: TenantDB
) -> dict[str, Any]:
    inv, _ = await _editable_invitation(session, invitation_id)
    await svc.extend(inv, body.days)
    audit(
        session,
        who.principal,
        tenant_id=who.tenant_id,
        action="invitation.extended",
        target=inv.id,
        details={"days": body.days},
    )
    return _invitation_view(inv)


@router.post("/interviews/{interview_id}/public-link/rotate", operation_id="rotate_public_link")
async def rotate(
    interview_id: str, who: Write, session: TenantDB, settings: SettingsDep
) -> dict[str, Any]:
    interview = await svc.get_interview(session, interview_id, lock=True)
    if interview.status != "open":
        raise Problem(409, "interview-closed", "This interview round is closed")
    link, token = await svc.rotate_link(session, interview)
    interview.public_link_enabled = True
    interview.version += 1
    audit(
        session,
        who.principal,
        tenant_id=who.tenant_id,
        action="public_link.rotated",
        target=interview.id,
    )
    return {
        "url": svc.room_link(settings, token, interview.language),
        "max_sessions": link.max_sessions,
    }


def _alt_view(alt: AlternativeRequest, inv: Invitation | None) -> dict[str, Any]:
    return {
        "id": alt.id,
        "invitation_id": alt.invitation_id,
        "interview_id": alt.interview_id,
        "status": alt.status,
        "resolution": alt.resolution,
        "created_at": alt.created_at.isoformat(),
        "preferred_contact": dec(alt.tenant_id, alt.preferred_contact_enc),
        "note": dec(alt.tenant_id, alt.note_enc),
        "candidate_name": dec(inv.tenant_id, inv.candidate_name_enc) if inv else "",
        "external_ref": inv.external_ref if inv else None,
    }


@router.get("/alternative-requests", operation_id="list_alternative_requests")
async def list_alt(
    _who: Read,
    session: TenantDB,
    status: Literal["open", "offered", "closed"] | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> dict[str, Any]:
    stmt = select(AlternativeRequest)
    if status:
        stmt = stmt.where(AlternativeRequest.status == status)
    rows, nxt = await paginate(
        session,
        stmt,
        created_at=AlternativeRequest.created_at,
        id_=AlternativeRequest.id,
        limit=limit,
        cursor=cursor,
    )
    invitations = {
        i.id: i
        for i in await session.scalars(
            select(Invitation).where(Invitation.id.in_({r.invitation_id for r in rows}))
        )
    }
    items = [_alt_view(r, invitations.get(r.invitation_id)) for r in rows]
    return {"items": items, "next_cursor": nxt}


@router.post(
    "/alternative-requests/{request_id}/resolve", operation_id="resolve_alternative_request"
)
async def resolve(
    request_id: str, body: ResolveIn, who: Write, session: TenantDB
) -> dict[str, Any]:
    alt = await session.get(AlternativeRequest, request_id)
    if alt is None:
        raise not_found("Request not found")
    await rooms.resolve_alternative(session, alt, resolution=body.resolution, user_id=who.user_id)
    audit(
        session,
        who.principal,
        tenant_id=who.tenant_id,
        action="alternative.resolved",
        target=alt.id,
        details={"resolution": body.resolution},
    )
    return _alt_view(alt, await session.get(Invitation, alt.invitation_id))


_ = timedelta, now
