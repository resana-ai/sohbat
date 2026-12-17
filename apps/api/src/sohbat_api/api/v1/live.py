"""The human interview assistant (spec §6 "API دستیار مصاحبه") and the consent page."""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from sohbat_api.access import Access, access
from sohbat_api.concurrency import check_if_match, set_etag
from sohbat_api.deps import PlatformDep, PublicDB, SettingsDep, TenantDB
from sohbat_api.errors import STANDARD_ERRORS, Problem, problem_responses
from sohbat_api.idempotency import IdempotentRoute
from sohbat_api.models.kits import Kit, KitVersion
from sohbat_api.models.live import LiveParticipant, LiveSession, ScorecardDraft
from sohbat_api.models.sessions import Session
from sohbat_api.pagination import Cursor, Limit, paginate
from sohbat_api.problems import not_found
from sohbat_api.services import live as svc
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services import tokens
from sohbat_api.services.common import bind_tenant, dec, now
from sohbat_api.services.events import audit
from sohbat_api.services.invites import org_settings
from sohbat_api.services.kits import scheduling_version
from sohbat_common.ids import new_id

router = APIRouter(
    tags=["live"], route_class=IdempotentRoute, responses=problem_responses(*STANDARD_ERRORS)
)
Interviewer = Annotated[Access, Depends(access("sohbat.live:write", "interviewer", service=True))]


class LiveCreate(BaseModel):
    kit_id: str | None = None
    kit_version_id: str | None = None
    title: str = Field(default="", max_length=200)
    candidate_name: str | None = Field(default=None, max_length=120)
    candidate_phone: str | None = Field(default=None, max_length=32)
    scheduled_at: datetime | None = None
    source: Literal["room", "in_person", "upload"] = "room"
    external_ref: str | None = Field(default=None, max_length=120)
    interviewer_id: str | None = Field(default=None, max_length=40)
    language: Literal["fa", "en"] = "fa"


class LivePatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    scheduled_at: datetime | None = None
    kit_version_id: str | None = None
    covered: dict[str, bool] | None = None
    status: Literal["cancelled"] | None = None


class SegmentIn(BaseModel):
    speaker: Literal["candidate", "interviewer"]
    text: str = Field(min_length=1, max_length=4000)
    start_ms: int = Field(default=0, ge=0)
    end_ms: int | None = Field(default=None, ge=0)
    source: Literal["text", "browser_asr", "manual"] = "browser_asr"
    kind: Literal["answer", "question", "note"] = "answer"
    question_id: str | None = None


class RecordingIn(BaseModel):
    file_id: str


class ScorecardIn(BaseModel):
    items: list[dict[str, Any]] = Field(max_length=12)
    summary: str | None = Field(default=None, max_length=6000)
    decision: Literal["advance", "hold", "decline"] | None = None
    submit: bool = False


class ConsentIn(BaseModel):
    granted: bool
    otp_id: str | None = None
    code: str | None = Field(default=None, max_length=10)


async def _live(session: Any, live_id: str, who: Access) -> LiveSession:
    live = await svc.get_live(session, live_id)
    if who.level < 3 and not who.is_service and live.interviewer_id not in {None, who.user_id}:
        raise Problem(403, "review-not-allowed", "Your role cannot see this session")
    return live


@router.post("/live-sessions", status_code=201, operation_id="create_live_session")
async def create(
    body: LiveCreate, who: Interviewer, session: TenantDB, settings: SettingsDep, response: Response
) -> dict[str, Any]:
    """A scheduled human interview with the assistant (Vaght and Kadr call this with an external_ref)."""
    if body.external_ref:
        existing = await session.scalar(
            select(LiveSession).where(LiveSession.external_ref == body.external_ref)
        )
        if existing is not None:  # idempotent on the booking
            return svc.live_view(existing, await svc.participants(session, existing.id))
    version = await scheduling_version(session, who.tenant_id, body.kit_id, body.kit_version_id)
    live = await svc.create_live(
        session,
        settings,
        tenant_id=who.tenant_id,
        kit_version=version,
        title=body.title,
        interviewer_id=body.interviewer_id or (None if who.is_service else who.user_id),
        candidate_name=body.candidate_name,
        scheduled_at=body.scheduled_at,
        source=body.source,
        external_ref=body.external_ref,
        language=body.language,
        candidate_phone=body.candidate_phone,
    )
    audit(session, who.principal, tenant_id=who.tenant_id, action="live.created", target=live.id)
    set_etag(response, live.version)
    return svc.live_view(live, await svc.participants(session, live.id))


@router.get("/live-sessions", operation_id="list_live_sessions")
async def list_live(
    who: Interviewer,
    session: TenantDB,
    frm: Annotated[datetime | None, Header(alias="X-From")] = None,
    from_: datetime | None = None,
    to: datetime | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> dict[str, Any]:
    stmt = select(LiveSession).where(LiveSession.tenant_id == who.tenant_id)
    if who.level < 3 and not who.is_service:
        stmt = stmt.where(LiveSession.interviewer_id == who.user_id)
    start = from_ or frm
    if start:
        stmt = stmt.where(LiveSession.scheduled_at >= start)
    if to:
        stmt = stmt.where(LiveSession.scheduled_at <= to)
    rows, nxt = await paginate(
        session,
        stmt,
        created_at=LiveSession.created_at,
        id_=LiveSession.id,
        limit=limit,
        cursor=cursor,
    )
    return {"items": [svc.live_view(r) for r in rows], "next_cursor": nxt}


@router.get("/live-sessions/{live_id}", operation_id="get_live_session")
async def get_live(
    live_id: str, who: Interviewer, session: TenantDB, response: Response
) -> dict[str, Any]:
    live = await _live(session, live_id, who)
    set_etag(response, live.version)
    result = svc.live_view(live, await svc.participants(session, live.id))
    snapshot = await session.get(KitVersion, live.kit_version_id)
    if snapshot:
        kit = await session.get(Kit, snapshot.kit_id)
        result["kit"] = {
            "title": snapshot.title,
            "version": snapshot.version,
            "retired": kit is None
            or kit.status != "published"
            or kit.current_version_id != snapshot.id,
        }
    return result


@router.patch("/live-sessions/{live_id}", operation_id="update_live_session")
async def patch_live(
    live_id: str,
    body: LivePatch,
    who: Interviewer,
    session: TenantDB,
    response: Response,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    live = await _live(session, live_id, who)
    await session.refresh(live, with_for_update=True)
    check_if_match(if_match, live.version)
    if live.status in {"ended", "cancelled"} or (
        live.status == "live" and (body.status or body.scheduled_at is not None)
    ):
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    if body.title is not None:
        live.title = body.title
    if body.scheduled_at is not None:
        live.scheduled_at = body.scheduled_at
        covered = dict(live.covered)
        covered.pop("_needs_time", None)
        live.covered = covered
    if body.kit_version_id and body.kit_version_id != live.kit_version_id:
        if live.status != "scheduled":
            raise Problem(409, "invalid-transition", "Not allowed in the current status")
        version = await scheduling_version(session, who.tenant_id, None, body.kit_version_id)
        underlying = await session.get(Session, live.session_id, with_for_update=True)
        if underlying is None or underlying.status != "waiting":
            raise Problem(409, "invalid-transition", "The interview is no longer waiting")
        live.kit_version_id = version.id
        underlying.kit_version_id = version.id
    if body.covered is not None:
        live.covered = {**live.covered, **{k: v for k, v in body.covered.items()}}
    if body.status == "cancelled":
        live.status = "cancelled"
    live.version += 1
    set_etag(response, live.version)
    return svc.live_view(live, await svc.participants(session, live.id))


@router.delete("/live-sessions/{live_id}", status_code=204, operation_id="cancel_live_session")
async def cancel(live_id: str, who: Interviewer, session: TenantDB) -> Response:
    live = await _live(session, live_id, who)
    await session.refresh(live, with_for_update=True)
    if live.status not in {"scheduled", "cancelled"}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    if live.status != "cancelled":
        live.status = "cancelled"
        live.version += 1
    return Response(status_code=204)


@router.post("/live-sessions/{live_id}/consent-links", operation_id="send_consent_links")
async def consent_links(
    live_id: str, who: Interviewer, session: TenantDB, platform: PlatformDep, settings: SettingsDep
) -> dict[str, Any]:
    """For an in-person interview: the candidate confirms on their own phone by SMS link."""
    live = await _live(session, live_id, who)
    org = await org_settings(session, who.tenant_id)
    company = org.company_name or (await platform.org_profile(who.tenant_id)).get("name", "")
    sent = []
    for p in await svc.participants(session, live.id):
        if p.role == "candidate" and p.consent_status == "pending":
            link = await svc.send_consent_link(
                session, platform, settings, live, p, company=company
            )
            sent.append({"participant_id": p.id, **({"link": link} if link else {})})
    return {"sent": sent}


@router.post("/live-sessions/{live_id}/consent", operation_id="interviewer_consent")
async def interviewer_consent(
    live_id: str, body: ConsentIn, who: Interviewer, session: TenantDB
) -> dict[str, Any]:
    """The interviewer's own consent, given in the room (everyone present consents)."""
    live = await _live(session, live_id, who)
    mine = next(
        (p for p in await svc.participants(session, live.id) if p.role == "interviewer"), None
    )
    if mine is None:
        raise not_found("Participant not found")
    mine.user_id = who.user_id
    await svc.record_participant_consent(
        session, live, mine, granted=body.granted, source=who.user_id
    )
    return svc.live_view(live, await svc.participants(session, live.id))


@router.post("/live-sessions/{live_id}/start", operation_id="start_live_transcript")
async def start(live_id: str, who: Interviewer, session: TenantDB) -> dict[str, Any]:
    live = await _live(session, live_id, who)
    await session.refresh(live, with_for_update=True)
    previous = live.status
    await svc.start(session, live)
    if live.status != previous:
        live.version += 1
    audit(session, who.principal, tenant_id=who.tenant_id, action="live.started", target=live.id)
    return svc.live_view(live, await svc.participants(session, live.id))


@router.post("/live-sessions/{live_id}/stop", operation_id="stop_live_transcript")
async def stop(live_id: str, who: Interviewer, session: TenantDB) -> dict[str, Any]:
    live = await _live(session, live_id, who)
    await session.refresh(live, with_for_update=True)
    await svc.stop(session, live)
    live.version += 1
    return svc.live_view(live, await svc.participants(session, live.id))


@router.post("/live-sessions/{live_id}/segments", status_code=201, operation_id="add_live_segments")
async def add_segments(
    live_id: str, body: list[SegmentIn], who: Interviewer, session: TenantDB
) -> dict[str, Any]:
    """Pieces of the conversation (browser recognition, a pasted transcript or a quick note). A
    piece is only accepted while consent is in place; a note needs none."""
    live = await _live(session, live_id, who)
    sess = await session.get(Session, live.session_id) if live.session_id else None
    if sess is None:
        raise not_found("Session not found")
    # Legacy note clients omitted source. Only hand-written interviewer notes
    # can bypass transcription consent, including after someone opts out.
    if any(
        s.kind == "note"
        and (
            s.speaker != "interviewer" or ("source" in s.model_fields_set and s.source != "manual")
        )
        for s in body
    ):
        raise Problem(422, "validation-error", "A note must be entered manually by the interviewer")
    if any(s.kind != "note" for s in body) and (
        live.status != "live" or not await svc.all_consented(session, live)
    ):
        raise Problem(
            409, "consent-missing", "Transcription has not started; only notes are possible"
        )
    rows = await sessions_service.append_segments(
        session,
        sess,
        [
            {
                "speaker": s.speaker,
                "text": s.text,
                "start_ms": s.start_ms,
                "end_ms": s.end_ms or s.start_ms,
                "source": "manual" if s.kind == "note" else s.source,
                "kind": s.kind,
                "question_id": s.question_id,
            }
            for s in body
        ],
    )
    return {"added": len(rows)}


@router.get("/live-sessions/{live_id}/coverage", operation_id="get_live_coverage")
async def coverage(live_id: str, who: Interviewer, session: TenantDB) -> dict[str, Any]:
    live = await _live(session, live_id, who)
    version = await session.get(KitVersion, live.kit_version_id)
    sess = await session.get(Session, live.session_id) if live.session_id else None
    segments = await sessions_service.load_segments(session, sess) if sess else []
    assert version is not None  # noqa: S101
    summary = svc.coverage(
        version, segments, {k: v for k, v in live.covered.items() if not k.startswith("_")}
    )
    summary["transcription_allowed"] = live.status == "live" and await svc.all_consented(
        session, live
    )
    return summary


@router.post("/live-sessions/{live_id}/recording", operation_id="attach_live_recording")
async def attach_recording(
    live_id: str, body: RecordingIn, who: Interviewer, session: TenantDB
) -> dict[str, Any]:
    """An in-person audio file from Core files: only after the candidate agreed on their phone."""
    live = await _live(session, live_id, who)
    if not await svc.all_consented(session, live):
        raise Problem(409, "consent-missing", "Not everyone has consented yet")
    live.upload_file_id = body.file_id
    live.source = "upload"
    sess = await session.get(Session, live.session_id) if live.session_id else None
    if sess is not None:
        await sessions_service.enqueue_eval(session, sess, "scorecard")
    return {
        "live_session_id": live.id,
        "file_id": body.file_id,
        "transcription": "pending_speech_service",
    }


@router.get("/live-sessions/{live_id}/transcript", operation_id="get_live_transcript")
async def live_transcript(live_id: str, who: Interviewer, session: TenantDB) -> dict[str, Any]:
    live = await _live(session, live_id, who)
    sess = await session.get(Session, live.session_id) if live.session_id else None
    segments = await sessions_service.load_segments(session, sess) if sess else []
    audit(
        session, who.principal, tenant_id=who.tenant_id, action="transcript.viewed", target=live.id
    )
    return {"live_session_id": live.id, "segments": segments, "summary": live.summary}


@router.get("/live-sessions/{live_id}/scorecard", operation_id="get_scorecard")
async def get_scorecard(live_id: str, who: Interviewer, session: TenantDB) -> dict[str, Any]:
    live = await _live(session, live_id, who)
    return svc.scorecard_view(await svc.get_scorecard(session, live), live)


@router.post("/live-sessions/{live_id}/scorecard", operation_id="submit_scorecard")
async def post_scorecard(
    live_id: str, body: ScorecardIn, who: Interviewer, session: TenantDB
) -> dict[str, Any]:
    """Edit the draft (and, with ``submit``, record it): nothing is recorded by itself."""
    live = await _live(session, live_id, who)
    # Serialize submissions even when the interviewer creates a manual draft.
    await session.refresh(live, with_for_update=True)
    card = await svc.get_scorecard(session, live)
    if card is None:
        card = ScorecardDraft(
            id=new_id("sc"),
            tenant_id=live.tenant_id,
            live_session_id=live.id,
            items=[],
            source="manual",
        )
        session.add(card)
    if card.status == "submitted":
        raise Problem(409, "invalid-transition", "The scorecard was already submitted")
    card.items = svc.edit_scorecard_items(card, body.items)
    if body.summary is not None:
        card.summary = body.summary
    card.edited_by = who.user_id
    if body.submit:
        card.status, card.submitted_by, card.submitted_at, card.decision = (
            "submitted",
            who.user_id,
            now(),
            body.decision,
        )
        audit(
            session,
            who.principal,
            tenant_id=who.tenant_id,
            action="scorecard.submitted",
            target=live.id,
        )
    return svc.scorecard_view(card, live)


# --- the consent page of an in-person participant (public + OTP) -----------------------------
@router.get("/consents/{consent_token}", operation_id="get_consent_page")
async def consent_page(
    consent_token: str, session: PublicDB, settings: SettingsDep
) -> dict[str, Any]:
    from sqlalchemy import text

    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    p = await session.scalar(
        select(LiveParticipant).where(
            LiveParticipant.consent_token_hash == tokens.hash_link(consent_token)
        )
    )
    if p is None:
        raise Problem(404, "invitation-not-found", "This link is not valid")
    await bind_tenant(session, p.tenant_id)
    await session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
    live = await svc.get_live(session, p.live_session_id)
    org = await org_settings(session, p.tenant_id)
    return {
        "company": org.company_name,
        "title": live.title,
        "language": live.language,
        "status": p.consent_status,
        "notice": svc.ASSIST_NOTICE,
        "what_is_recorded": {
            "transcript": True,
            "audio_kept": False,
            "face": False,
            "tone_or_emotion": False,
        },
        "requires_otp": settings.public_link_otp,
    }


@router.post("/consents/{consent_token}/otp", operation_id="send_consent_code")
async def send_consent_code(
    consent_token: str,
    session: PublicDB,
    platform: PlatformDep,
    settings: SettingsDep,
    request: Request,
) -> dict[str, Any]:
    """A code to the phone the interviewer gave, so a forwarded link cannot be answered by someone else."""
    from sqlalchemy import text

    from sohbat_api import ratelimit

    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    p = await session.scalar(
        select(LiveParticipant).where(
            LiveParticipant.consent_token_hash == tokens.hash_link(consent_token)
        )
    )
    if p is None:
        raise Problem(404, "invitation-not-found", "This link is not valid")
    await bind_tenant(session, p.tenant_id)
    await session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
    if not settings.public_link_otp or not p.phone_enc:
        raise Problem(409, "invalid-transition", "No code is needed for this link")
    await ratelimit.check(request, None, "otp_phone", p.id)
    challenge = await platform.send_otp(
        destination=dec(p.tenant_id, p.phone_enc), purpose="sohbat.consent", binding=p.id
    )
    return {"otp_id": challenge.id, "destination": challenge.destination_masked}


@router.post("/consents/{consent_token}", operation_id="submit_consent")
async def submit_consent(
    consent_token: str,
    body: ConsentIn,
    session: PublicDB,
    platform: PlatformDep,
    settings: SettingsDep,
) -> dict[str, Any]:
    from sqlalchemy import text

    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    p = await session.scalar(
        select(LiveParticipant).where(
            LiveParticipant.consent_token_hash == tokens.hash_link(consent_token)
        )
    )
    if p is None:
        raise Problem(404, "invitation-not-found", "This link is not valid")
    await bind_tenant(session, p.tenant_id)
    await session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
    if settings.public_link_otp and (
        not body.otp_id
        or not await platform.verify_otp(otp_id=body.otp_id, code=body.code or "", binding=p.id)
    ):
        raise Problem(422, "otp-invalid", "Invalid or expired code")
    live = await svc.get_live(session, p.live_session_id)
    await svc.record_participant_consent(session, live, p, granted=body.granted, source="candidate")
    return {
        "status": p.consent_status,
        "recorded_at": p.consent_at.isoformat() if p.consent_at else None,
    }


# --- the room of a live session: the candidate's side (link = the live session's own id) -----
@router.get("/live-rooms/{live_id}", operation_id="get_live_room")
async def live_room(live_id: str, session: PublicDB, settings: SettingsDep) -> dict[str, Any]:
    from sqlalchemy import text

    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    live = await session.get(LiveSession, live_id)
    if live is None or live.status in {"cancelled"}:
        raise Problem(404, "invitation-not-found", "This link is not valid")
    await bind_tenant(session, live.tenant_id)
    await session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
    org = await org_settings(session, live.tenant_id)
    people = await svc.participants(session, live.id)
    mine = next((p for p in people if p.role == "candidate"), None)
    return {
        "title": live.title,
        "company": org.company_name,
        "language": live.language,
        "status": live.status,
        "notice": svc.ASSIST_NOTICE,
        "consent": mine.consent_status if mine else "pending",
        "what_is_recorded": {
            "transcript": True,
            "audio_kept": False,
            "face": False,
            "tone_or_emotion": False,
        },
    }


@router.post("/live-rooms/{live_id}/consent", operation_id="live_room_consent")
async def live_room_consent(live_id: str, body: ConsentIn, session: PublicDB) -> dict[str, Any]:
    """The candidate agrees (or declines) to the AI assistant's transcript on their own device."""
    from sqlalchemy import text

    await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
    live = await session.get(LiveSession, live_id)
    if live is None or live.status in {"cancelled", "ended"}:
        raise Problem(404, "invitation-not-found", "This link is not valid")
    await bind_tenant(session, live.tenant_id)
    await session.execute(text("SELECT set_config('app.bypass_rls', 'off', true)"))
    mine = next(
        (p for p in await svc.participants(session, live.id) if p.role == "candidate"), None
    )
    if mine is None:
        raise not_found("Participant not found")
    await svc.record_participant_consent(
        session, live, mine, granted=body.granted, source="candidate"
    )
    return {"status": mine.consent_status}
