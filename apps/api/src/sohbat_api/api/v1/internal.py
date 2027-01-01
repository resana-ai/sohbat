"""Endpoints for the product's own services (the conductor): the session's configuration, the
turns to store, status changes and the end. Service tokens of the ``sohbat`` client only
(mTLS in the cluster on top, spec §6 "API عملیات و داخلی")."""

from typing import Annotated, Any, Literal

import structlog
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from sohbat_api.deps import BusDep, PlatformDep, SettingsDep, SystemDB
from sohbat_api.domain import messages
from sohbat_api.errors import STANDARD_ERRORS, Problem, problem_responses
from sohbat_api.idempotency import IdempotentRoute
from sohbat_api.models.interviews import Interview, Invitation
from sohbat_api.models.kits import KitVersion
from sohbat_api.models.org import OrgSettings
from sohbat_api.models.sessions import Session
from sohbat_api.problems import not_found
from sohbat_api.security import CurrentPrincipal
from sohbat_api.services import media as media_service
from sohbat_api.services import rooms
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services.common import dec, now
from sohbat_api.services.invites import room_link
from sohbat_common import disclosure

log = structlog.get_logger()
router = APIRouter(
    prefix="/internal",
    tags=["internal"],
    route_class=IdempotentRoute,
    responses=problem_responses(*STANDARD_ERRORS),
)


async def internal_caller(principal: CurrentPrincipal, settings: SettingsDep) -> str:
    if principal.kind != "service" or (principal.client_id or "") not in settings.internal_clients:
        raise Problem(403, "forbidden", "Not allowed")
    return principal.client_id or ""


Internal = Annotated[str, Depends(internal_caller)]


class SegmentIn(BaseModel):
    speaker: Literal["ai", "candidate", "interviewer"]
    kind: Literal["question", "probe", "answer", "system", "note"] = "answer"
    text: str = Field(min_length=1, max_length=8000)
    question_id: str | None = None
    probe_id: str | None = None
    start_ms: int = 0
    end_ms: int | None = None
    asr_confidence: float | None = None
    source: Literal["text", "browser_asr", "asr", "manual"] = "text"


class TurnsIn(BaseModel):
    segments: list[SegmentIn] = Field(default_factory=list, max_length=50)
    question_index: int | None = Field(default=None, ge=0)
    status: Literal["live"] | None = None


class StatusIn(BaseModel):
    status: Literal["live", "reconnecting", "interrupted"]


class CompleteIn(BaseModel):
    completion: Literal["full", "partial"]
    reason: str | None = Field(default=None, max_length=80)


class VoidIn(BaseModel):
    reason: str = Field(default="platform", max_length=80)


async def _session(db: Any, session_id: str) -> Session:
    sess: Session | None = await db.get(Session, session_id)
    if sess is None or sess.deleted_at is not None:
        raise not_found("Session not found")
    return sess


@router.get("/v1/sessions/{session_id}/config", operation_id="internal_session_config")
async def config(
    session_id: str, _c: Internal, db: SystemDB, settings: SettingsDep
) -> dict[str, Any]:
    sess = await _session(db, session_id)
    version = await db.get(KitVersion, sess.kit_version_id)
    if version is None:
        raise not_found("Kit not found")
    interview = await db.get(Interview, sess.interview_id) if sess.interview_id else None
    org = await db.get(OrgSettings, sess.tenant_id) if sess.type != "practice" else None
    doc = sessions_service.kit_doc_for(sess, version)
    notice = "\n".join(
        t
        for t in (
            (org.disclosure_text if org else ""),
            (interview.notice_text if interview else ""),
        )
        if t and t.strip()
    )
    messages_so_far = [
        {
            "speaker": s["speaker"],
            "kind": s["kind"],
            "question_id": s["question_id"],
            "probe_id": s["probe_id"],
            "text": s["text"],
        }
        for s in await sessions_service.load_segments(db, sess)
    ]
    return {
        "session": {
            "id": sess.id,
            "tenant_id": sess.tenant_id,
            "type": sess.type,
            "language": sess.language,
            "mode": sess.mode,
            "status": sess.status,
            "question_index": sess.question_index,
            "preview": sess.preview,
            "accommodations": sess.accommodations,
            "resume_count": sess.resume_count,
            "recording": sess.recording_consent,
            "company": interview.company_name if interview else "",
            "about_text": interview.about_text if interview else "",
            "title": interview.title if interview else version.title,
        },
        "media": {"livekit": sess.voice_source == "livekit", "room": f"sohbat-{sess.id}"},
        "kit": {
            "questions": doc["questions"],
            "rubric": doc["rubric"],
            "hash": version.content_hash,
            "audio_keys": version.probe_audio_keys,
        },
        "disclosure": {lang: disclosure.compose(lang, notice) for lang in ("fa", "en")},
        "probe_selector": settings.probe_selector,
        "messages": messages_so_far,
    }


@router.post("/v1/sessions/{session_id}/turns", operation_id="internal_session_turns")
async def turns(
    session_id: str, body: TurnsIn, _c: Internal, db: SystemDB, bus: BusDep
) -> dict[str, Any]:
    """Store transcript pieces and where the interview is (so a resume continues from there)."""
    sess = await _session(db, session_id)
    if sess.status in sessions_service.FINISHED or sess.status in {"voided", "withdrawn"}:
        raise Problem(409, "session-already-completed", "This session is already finished")
    if body.status == "live" or sess.status == "waiting":
        await sessions_service.set_open_status(db, sess, "live", bus)
        sess.started_at = sess.started_at or now()
    rows = await sessions_service.append_segments(db, sess, [s.model_dump() for s in body.segments])
    if body.question_index is not None:
        sess.question_index = body.question_index
    sess.last_heartbeat_at = now()
    return {"stored": len(rows), "question_index": sess.question_index, "status": sess.status}


@router.post("/v1/sessions/{session_id}/status", operation_id="internal_session_status")
async def status(
    session_id: str,
    body: StatusIn,
    _c: Internal,
    db: SystemDB,
    bus: BusDep,
    platform: PlatformDep,
    settings: SettingsDep,
) -> dict[str, Any]:
    sess = await _session(db, session_id)
    changed = await sessions_service.set_open_status(db, sess, body.status, bus)
    if changed and body.status == "interrupted" and sess.invitation_id:
        await _send_resume_link(db, platform, settings, sess)
    return {"status": sess.status, "changed": changed}


async def _send_resume_link(db: Any, platform: Any, settings: Any, sess: Session) -> None:
    inv = await db.get(Invitation, sess.invitation_id)
    interview = await db.get(Interview, inv.interview_id) if inv else None
    if (
        inv is None
        or interview is None
        or not inv.token_enc
        or (inv.channel == "link" and not (inv.phone_enc or inv.email_enc))
    ):
        return
    channel = "email" if inv.email_enc and not inv.phone_enc else "sms"
    to = dec(inv.tenant_id, inv.email_enc if channel == "email" else inv.phone_enc)
    if not to:
        return
    subject, body = messages.resume(
        language=interview.language,
        title=interview.title,
        deadline=inv.expires_at,
        link=room_link(settings, dec(inv.tenant_id, inv.token_enc), interview.language),
    )
    try:
        await platform.send_message(
            channel=channel,
            to=to,
            text=body,
            subject=subject,
            org_id=inv.tenant_id,
            locale=interview.language,
            idempotency_key=f"sohbat:resume:{sess.id}:{sess.resume_count}",
        )
    except Problem as exc:
        log.warning("resume_link_not_sent", session=sess.id, problem=exc.slug)


@router.post("/v1/sessions/{session_id}/complete", operation_id="internal_session_complete")
async def complete(
    session_id: str, body: CompleteIn, _c: Internal, db: SystemDB, bus: BusDep, request: Request
) -> dict[str, Any]:
    sess = await _session(db, session_id)
    done = await sessions_service.finalize(
        db, sess, bus, completion=body.completion, reason=body.reason
    )
    await media_service.close_room(request.app.state.media, sess)
    return {"status": sess.status, "completion": sess.completion, "changed": done}


@router.post("/v1/sessions/{session_id}/void", operation_id="internal_session_void")
async def void(
    session_id: str, body: VoidIn, _c: Internal, db: SystemDB, bus: BusDep
) -> dict[str, Any]:
    sess = await _session(db, session_id)
    await sessions_service.void(db, sess, reason=body.reason, bus=bus)
    return {"status": sess.status}


_ = (Request, rooms)
