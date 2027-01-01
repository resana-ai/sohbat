"""The candidate's room API: the invitation page, consents, joining, the text and asynchronous
modes, uploads and ending (spec §6 "API اتاق و جلسه"). Candidates carry a link token and, after
joining, a short-lived session token bound to one device."""

import asyncio
import contextlib
from typing import Annotated, Any, Literal

import structlog
from fastapi import (
    APIRouter,
    Depends,
    Header,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
)
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api import ratelimit
from sohbat_api.db import set_tenant
from sohbat_api.deps import (
    BlobDep,
    BusDep,
    PlatformDep,
    PublicDB,
    SettingsDep,
    SystemDB,
    UserDB,
    get_sessionmaker,
)
from sohbat_api.errors import STANDARD_ERRORS, Problem, problem_responses
from sohbat_api.idempotency import IdempotentRoute
from sohbat_api.models.interviews import HumanReviewRequest, Interview, Invitation, PublicLink
from sohbat_api.models.kits import KitVersion
from sohbat_api.models.org import OrgSettings
from sohbat_api.models.sessions import AsyncUpload, Recording, Session
from sohbat_api.security import CurrentPrincipal
from sohbat_api.services import media as media_service
from sohbat_api.services import rooms, tavan, tokens
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services.blob import key_for
from sohbat_api.services.common import dec, enc, now
from sohbat_api.services.events import audit, invitation_changed
from sohbat_api.services.invites import room_link
from sohbat_common.ids import new_id
from sohbat_common.media import MediaUnavailable, verify_webhook

log = structlog.get_logger()
router = APIRouter(
    tags=["room"], route_class=IdempotentRoute, responses=problem_responses(*STANDARD_ERRORS)
)
MAX_ANSWER_CHARS = 6000
MAX_UPLOAD = 40 * 1024 * 1024


class RoomPreparation(BaseModel):
    text_always_available: Literal[True] = True
    max_answer_characters: int = Field(gt=0)
    max_recording_bytes: int = Field(gt=0)
    slow_round_trip_ms: int = Field(gt=0)
    low_downlink_kbps: int = Field(gt=0)


@router.get("/public/room-preparation", operation_id="room_preparation")
async def prepare_for_interview(response: Response) -> RoomPreparation:
    """Check the path to the interview service before opening a personal invitation.

    Time fresh requests from the same device you plan to use. Microphone samples and network
    measurements stay on that device. No invitation, consent, or interview session is created.
    These are service limits. The invitation determines which optional modes can be used.
    """
    response.headers["Cache-Control"] = "no-store"
    return RoomPreparation(
        max_answer_characters=MAX_ANSWER_CHARS,
        max_recording_bytes=MAX_UPLOAD,
        slow_round_trip_ms=rooms.SLOW_ROUND_TRIP_MS,
        low_downlink_kbps=rooms.LOW_DOWNLINK_KBPS,
    )


class NetworkIn(BaseModel):
    microphone: bool = True
    downlink_kbps: float | None = None
    rtt_ms: float | None = None
    udp: bool | None = None
    turn_tls: bool | None = None
    speech_recognition: bool = False
    speech_synthesis: bool = False
    browser: str | None = Field(default=None, max_length=120)


class ConsentIn(BaseModel):
    ai_disclosure: bool
    recording: bool = False
    model_improvement: bool = False
    mode: Literal["voice", "audio_low", "text", "async"] | None = None


class AccommodationIn(BaseModel):
    types: list[Literal["extra_time", "text_mode", "slow_tts", "captions", "breaks"]] = Field(
        max_length=5
    )


class AlternativeIn(BaseModel):
    preferred_contact: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=1000)


class JoinIn(BaseModel):
    device_id: str | None = Field(default=None, max_length=40)
    mode: Literal["voice", "audio_low", "text", "async"] = "text"
    net_profile: str | None = Field(default=None, max_length=16)


class ClaimIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=200)
    otp_id: str | None = None
    code: str | None = Field(default=None, max_length=10)


class TurnIn(BaseModel):
    kind: Literal["answer", "done", "repeat", "skip", "continue", "hello"] = "answer"
    text: str = Field(default="", max_length=MAX_ANSWER_CHARS)
    source: Literal["text", "browser_asr"] = "text"
    confidence: float | None = Field(default=None, ge=0, le=1)
    duration_ms: int | None = Field(default=None, ge=0, le=900_000)


class DraftIn(BaseModel):
    text: str = Field(max_length=MAX_ANSWER_CHARS)
    question_id: str | None = None


class AsyncAnswerIn(BaseModel):
    question_id: str
    bytes_total: int = Field(default=0, ge=0, le=MAX_UPLOAD)
    content_type: str = Field(default="audio/webm", max_length=80)
    text: str | None = Field(
        default=None, max_length=MAX_ANSWER_CHARS, description="typed or browser-recognised words"
    )
    source: Literal["text", "browser_asr"] = "text"
    duration_ms: int = Field(default=0, ge=0, le=900_000)


class EndIn(BaseModel):
    reason: Literal["finished", "stop"] = "stop"


class ReviewRequestIn(BaseModel):
    note: str | None = Field(default=None, max_length=500)


# ---------------------------------------------------------------------------------------------
async def _context(
    session: AsyncSession,
    token: str,
    request: Request,
    response: Response | None = None,
    *,
    limit: bool = True,
) -> rooms.RoomContext:
    if limit:
        await ratelimit.check(request, response, "room", tokens.hash_link(token)[:16])
        await ratelimit.check(request, None, "room", ratelimit.ip_hash(request))
    await session.execute(
        __import__("sqlalchemy").text("SELECT set_config('app.bypass_rls', 'on', true)")
    )
    ctx = await rooms.resolve(session, token)
    await session.execute(
        __import__("sqlalchemy").text("SELECT set_config('app.bypass_rls', 'off', true)")
    )
    if ctx.kind == "practice" and ctx.session and ctx.session.type != "practice":
        ctx.org = await session.get(OrgSettings, ctx.tenant_id)
    return ctx


@router.get("/room/{token}", operation_id="get_room")
async def get_room(
    token: str, session: PublicDB, settings: SettingsDep, request: Request, response: Response
) -> dict[str, Any]:
    ctx = await _context(session, token, request, response)
    if ctx.kind != "public_link":
        rooms.ensure_usable(ctx)
    else:
        link = ctx.link
        assert link is not None  # noqa: S101
        if link.status != "active" or (ctx.interview and ctx.interview.status != "open"):
            raise Problem(410, "link-rotated", "This public link was replaced")
    await rooms.mark_opened(session, ctx)
    return rooms.view(ctx, settings)


@router.post("/room/{token}/claim", operation_id="claim_public_link")
async def claim(
    token: str,
    body: ClaimIn,
    session: PublicDB,
    platform: PlatformDep,
    settings: SettingsDep,
    request: Request,
) -> dict[str, Any]:
    """A public link becomes a personal invitation: one phone, one session (spec §3)."""
    ctx = await _context(session, token, request)
    if ctx.kind != "public_link" or ctx.link is None or ctx.interview is None:
        raise Problem(409, "invalid-transition", "Only a public link can be claimed")
    link, interview = ctx.link, ctx.interview
    if link.status != "active" or interview.status != "open":
        raise Problem(410, "link-rotated", "This public link was replaced")
    candidate = rooms.normalize_candidate(body.model_dump(), ctx.tenant_id)
    if settings.public_link_otp:
        destination = body.phone or body.email or ""
        # the code proves this contact only: another number's code must not open its invitation
        binding = f"{link.id}:{candidate['hmac']}"
        if not body.otp_id:
            await ratelimit.check(request, None, "otp_phone", candidate["hmac"])
            challenge = await platform.send_otp(
                destination=destination, purpose="sohbat.public_link", binding=binding
            )
            return {
                "otp_id": challenge.id,
                "destination": challenge.destination_masked,
                "status": "otp_sent",
            }
        if not await platform.verify_otp(otp_id=body.otp_id, code=body.code or "", binding=binding):
            raise Problem(422, "otp-invalid", "Invalid or expired code")
    existing = await session.scalar(
        select(Invitation).where(
            Invitation.interview_id == interview.id,
            Invitation.contact_hmac == candidate["hmac"],
            Invitation.status.not_in(("revoked", "expired", "withdrawn")),
        )
    )
    if existing is not None and existing.token_enc:
        return {
            "invitation_token": dec(ctx.tenant_id, existing.token_enc),
            "status": existing.status,
            "existing": True,
            "room_url": room_link(
                settings, dec(ctx.tenant_id, existing.token_enc), interview.language
            ),
        }
    if link.used_count >= link.max_sessions:
        raise Problem(409, "link-capacity", "This public link has reached its limit")
    from datetime import timedelta

    from sohbat_api.services import metering

    await metering.ensure_can_invite(session, platform, ctx.tenant_id)
    new_token = tokens.new_link_token("iv")
    inv = Invitation(
        id=new_id("sinv"),
        tenant_id=ctx.tenant_id,
        interview_id=interview.id,
        candidate_name_enc=candidate["name_enc"],
        phone_enc=candidate["phone_enc"],
        email_enc=candidate["email_enc"],
        contact_hmac=candidate["hmac"],
        token_hash=tokens.hash_link(new_token),
        token_enc=enc(ctx.tenant_id, new_token),
        channel="link",
        source="public_link",
        expires_at=now() + timedelta(days=interview.deadline_days),
        status="opened",
        delivery=[],
    )
    session.add(inv)
    link.used_count += 1
    await session.flush()
    invitation_changed(session, inv, "opened")
    return {
        "invitation_token": new_token,
        "status": inv.status,
        "existing": False,
        "room_url": room_link(settings, new_token, interview.language),
    }


@router.post("/room/{token}/network-check", operation_id="room_network_check")
async def network_check(
    token: str, body: NetworkIn, session: PublicDB, request: Request
) -> dict[str, Any]:
    """The 20-second pre-check: a suggested mode, never a forced one."""
    ctx = await _context(session, token, request)
    rooms.ensure_usable(ctx)
    allowed = rooms.allowed_modes(ctx)
    mode, profile = rooms.recommend_mode(body.model_dump(), allowed)
    path = "turn_tls_443" if body.udp is False else "direct"
    if ctx.session is not None:
        ctx.session.net_profile = profile
    return {
        "recommended_mode": mode,
        "net_profile": profile,
        "allowed_modes": allowed,
        "media_path": path,
        "speech": "browser" if body.speech_recognition else "none",
        "text_always_available": True,
    }


@router.post("/room/{token}/consents", operation_id="record_room_consents")
async def consents(
    token: str, body: ConsentIn, session: PublicDB, platform: PlatformDep, request: Request
) -> dict[str, Any]:
    ctx = await _context(session, token, request)
    rooms.ensure_usable(ctx)
    if ctx.kind == "public_link":
        raise Problem(409, "invalid-transition", "Claim the link first")
    sess = await rooms.record_consents(session, platform, ctx, body.model_dump())
    return {
        "session_id": sess.id,
        "disclosure_confirmed": True,
        "recording": sess.recording_consent,
        "model_improvement": sess.training_consent,
    }


@router.post("/room/{token}/accommodations", operation_id="room_accommodations")
async def accommodations(
    token: str, body: AccommodationIn, session: PublicDB, request: Request
) -> dict[str, Any]:
    ctx = await _context(session, token, request)
    rooms.ensure_usable(ctx)
    applied = await rooms.apply_accommodations(session, ctx, list(body.types))
    return {"applied": applied, "affects_scores": False}


@router.post(
    "/room/{token}/alternative-request", status_code=201, operation_id="room_alternative_request"
)
async def alternative(
    token: str, body: AlternativeIn, session: PublicDB, platform: PlatformDep, request: Request
) -> dict[str, Any]:
    ctx = await _context(session, token, request)
    rooms.ensure_usable(ctx)
    alt = await rooms.alternative_request(
        session, platform, ctx, preferred_contact=body.preferred_contact, note=body.note
    )
    return {
        "id": alt.id,
        "status": alt.status,
        "deadline_paused": True,
        "contact": ctx.interview.alt_path_contact if ctx.interview else None,
    }


@router.post("/room/{token}/join", operation_id="join_room")
async def join(
    token: str,
    body: JoinIn,
    session: PublicDB,
    bus: BusDep,
    settings: SettingsDep,
    request: Request,
) -> dict[str, Any]:
    ctx = await _context(session, token, request)
    result = await rooms.join(
        session,
        bus,
        settings,
        ctx,
        device_id=body.device_id or rooms.new_device_id(),
        mode=body.mode,
        net_profile=body.net_profile,
        media=request.app.state.media,
    )
    result["device_id"] = body.device_id or result.get("device_id")
    return result


@router.post("/room/{token}/withdraw", status_code=204, operation_id="withdraw_from_room")
async def withdraw(
    token: str, session: PublicDB, bus: BusDep, blob: BlobDep, request: Request
) -> Response:
    ctx = await _context(session, token, request)
    await rooms.withdraw(session, ctx, bus, blob)
    return Response(status_code=204)


@router.post(
    "/media/webhook",
    status_code=204,
    operation_id="media_webhook",
    include_in_schema=False,
)
async def media_webhook(
    request: Request,
    session: SystemDB,
    blob: BlobDep,
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> Response:
    """LiveKit tells us a recording is complete. The call is signed with the media server's own
    key (HS256, the body's SHA-256); anything else is refused."""
    try:
        event = verify_webhook(settings.media, await request.body(), authorization or "")
    except MediaUnavailable as exc:
        raise Problem(401, "invalid-token", "Invalid or expired token", detail=str(exc)) from exc
    outcome = await media_service.on_event(session, blob, settings, event)
    log.info("media_event", kind=event.get("event"), outcome=outcome)
    return Response(status_code=204)


# --- session token endpoints -------------------------------------------------------------------
class CandidateSession:
    def __init__(self, session: AsyncSession, sess: Session, claims: dict[str, Any]) -> None:
        self.db, self.sess, self.claims = session, sess, claims


async def _upload_session(db: AsyncSession, claims: dict[str, Any]) -> Session:
    """Serialize audio writes with withdrawal, locking the session before any upload row."""
    sess = await db.get(Session, claims["sid"], with_for_update=True, populate_existing=True)
    if sess is None or sess.deleted_at is not None:
        raise Problem(404, "not-found", "Not found")
    if sess.device_id != claims["dev"]:
        raise Problem(409, "session-active-elsewhere", "This session was opened on another device")
    return sess


async def candidate_session(
    session_id: str,
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    token: str | None = None,
) -> Any:
    """A session token bound to one device; the second device closes the first with a clear
    message (spec §3 "یک دستگاه")."""
    raw = (authorization or "").removeprefix("Bearer ").strip() or (token or "")
    claims = tokens.read_session_token(raw)
    if claims["sid"] != session_id:
        raise Problem(403, "forbidden", "Not allowed")
    async with get_sessionmaker(request)() as db, db.begin():
        await set_tenant(db, claims["tid"])
        sess = await db.get(Session, session_id)
        if sess is None or sess.deleted_at is not None:
            raise Problem(404, "not-found", "Not found")
        if sess.device_id != claims["dev"]:
            raise Problem(
                409, "session-active-elsewhere", "This session was opened on another device"
            )
        yield CandidateSession(db, sess, claims)


Candidate = Annotated[CandidateSession, Depends(candidate_session, scope="function")]


async def _question_view(sess: Session, version: KitVersion | None) -> dict[str, Any] | None:
    if version is None:
        return None
    doc = sessions_service.kit_doc_for(sess, version)
    questions = doc["questions"]
    index = min(sess.question_index, max(len(questions) - 1, 0))
    if not questions:
        return None
    q = questions[index]
    return {
        "id": q["id"],
        "order": index + 1,
        "total": len(questions),
        "text_fa": q["text_fa"],
        "text_en": q.get("text_en", ""),
        "time_limit_sec": q.get("time_limit_sec", 120),
    }


@router.get("/sessions/{session_id}/state", operation_id="get_session_state")
async def state(
    session_id: str, c: Candidate, bus: BusDep, settings: SettingsDep
) -> dict[str, Any]:
    """Everything the room needs to continue after a drop: where the interview is, what was said
    and the unsent draft of the answer."""
    sess = c.sess
    version = await c.db.get(KitVersion, sess.kit_version_id)
    segments = await sessions_service.load_segments(c.db, sess)
    draft = await bus.get_state(f"draft:{sess.id}")
    all_questions: list[dict[str, Any]] | None = None
    if sess.mode == "async" and version is not None:  # all together, to answer in any order
        done = {
            s["question_id"]
            for s in segments
            if s["kind"] == "answer" and s["speaker"] == "candidate"
        }
        all_questions = [
            {
                "id": q["id"],
                "order": i + 1,
                "text_fa": q["text_fa"],
                "text_en": q.get("text_en", ""),
                "time_limit_sec": q.get("time_limit_sec", 120),
                "answered": q["id"] in done,
            }
            for i, q in enumerate(sessions_service.kit_doc_for(sess, version)["questions"])
        ]
    return {
        "coding_questions": tavan.available_questions(sess, version, settings),
        "questions": all_questions,
        "session_id": sess.id,
        "status": sess.status,
        "mode": sess.mode,
        "language": sess.language,
        "question": await _question_view(sess, version),
        "resume_count": sess.resume_count,
        "accommodations": sess.accommodations,
        "recording": sess.recording_consent,
        "cursor": await bus.last_id(sess.id, "out"),
        "conductor_alive": await bus.alive(sess.id, "conductor"),
        "messages": [
            {
                "seq": s["seq"],
                "speaker": s["speaker"],
                "kind": s["kind"],
                "text": s["text"],
                "question_id": s["question_id"],
                "start_ms": s["start_ms"],
            }
            for s in segments
            if s["kind"] in {"question", "probe", "answer", "system"}
        ],
        "draft": draft,
        "preview": sess.preview,
    }


@router.get("/sessions/{session_id}/events", operation_id="poll_session_events")
async def events(
    session_id: str,
    c: Candidate,
    bus: BusDep,
    settings: SettingsDep,
    after: str = "0-0",
    wait: Annotated[int, Query(ge=0, le=25)] = 20,
) -> dict[str, Any]:
    """Long-poll for what the interviewer says (the fallback of the WebSocket)."""
    await bus.heartbeat(c.sess.id, "room", settings.heartbeat_ttl_seconds)
    rows = await bus.read(c.sess.id, "out", after=after, block_ms=wait * 1000)
    return {"events": [{"id": i, **e} for i, e in rows], "cursor": rows[-1][0] if rows else after}


@router.post(
    "/sessions/{session_id}/code-runs", operation_id="start_interview_code_run", status_code=202
)
async def run_code(
    session_id: str, body: tavan.Snippet, c: Candidate, settings: SettingsDep
) -> dict[str, Any]:
    version = await c.db.get(KitVersion, c.sess.kit_version_id)
    return await tavan.run(c.sess, version, settings, body.question_id, snippet=body)


@router.get("/sessions/{session_id}/code-runs/{run_id}", operation_id="read_interview_code_run")
async def read_code_run(
    session_id: str, run_id: str, question_id: str, c: Candidate, settings: SettingsDep
) -> dict[str, Any]:
    version = await c.db.get(KitVersion, c.sess.kit_version_id)
    return await tavan.run(c.sess, version, settings, question_id, run_id=run_id)


@router.post("/sessions/{session_id}/heartbeat", status_code=204, operation_id="session_heartbeat")
async def heartbeat(session_id: str, c: Candidate, bus: BusDep, settings: SettingsDep) -> Response:
    await bus.heartbeat(c.sess.id, "room", settings.heartbeat_ttl_seconds)
    c.sess.last_heartbeat_at = now()
    return Response(status_code=204)


@router.put("/sessions/{session_id}/draft", status_code=204, operation_id="save_answer_draft")
async def save_draft(session_id: str, body: DraftIn, c: Candidate, bus: BusDep) -> Response:
    """A partly typed answer is kept, so a drop does not lose it."""
    await bus.set_state(
        f"draft:{c.sess.id}",
        {"text": body.text, "question_id": body.question_id, "at": now().isoformat()}
        if body.text
        else {},
    )
    return Response(status_code=204)


@router.post("/sessions/{session_id}/text-turns", status_code=202, operation_id="post_text_turn")
async def text_turn(
    session_id: str, body: TurnIn, c: Candidate, bus: BusDep, request: Request, response: Response
) -> dict[str, Any]:
    await ratelimit.check(request, response, "text_turn", c.sess.id)
    if c.sess.status in sessions_service.FINISHED:
        raise Problem(409, "session-already-completed", "This session is already finished")
    if body.kind == "answer" and not body.text.strip():
        raise Problem(422, "validation-error", "The answer is empty")
    entry = await bus.push(
        c.sess.id,
        "in",
        {
            "t": body.kind,
            "text": body.text.strip(),
            "source": body.source,
            "confidence": body.confidence,
            "duration_ms": body.duration_ms,
            "ts": int(now().timestamp() * 1000),
        },
    )
    if body.kind in {"answer", "skip", "done"}:
        await bus.set_state(f"draft:{c.sess.id}", {})
    return {"accepted": True, "id": entry}


@router.websocket("/sessions/{session_id}/text")
async def text_socket(
    websocket: WebSocket, session_id: str, token: str, after: str = "0-0"
) -> None:
    """Text mode over a WebSocket: interviewer events down, candidate answers up."""
    app = websocket.app
    try:
        claims = tokens.read_session_token(token)
    except Problem:
        await websocket.close(code=4401)
        return
    if claims["sid"] != session_id:
        await websocket.close(code=4403)
        return
    async with app.state.sessionmaker() as db:
        await set_tenant(db, claims["tid"])
        sess = await db.get(Session, session_id)
        if sess is None or sess.device_id != claims["dev"]:
            await websocket.close(code=4409)
            return
    bus = app.state.bus
    settings = app.state.settings
    await websocket.accept()
    cursor = after

    async def down() -> None:
        nonlocal cursor
        while True:
            rows = await bus.read(session_id, "out", after=cursor, block_ms=2000)
            for entry_id, event in rows:
                cursor = entry_id
                await websocket.send_json({"id": entry_id, **event})
            await bus.heartbeat(session_id, "room", settings.heartbeat_ttl_seconds)

    async def up() -> None:
        while True:
            message = await websocket.receive_json()
            kind = message.get("kind", "answer")
            if kind not in {"answer", "done", "repeat", "skip", "hello"}:
                continue
            await bus.push(
                session_id,
                "in",
                {
                    "t": kind,
                    "text": str(message.get("text", ""))[:MAX_ANSWER_CHARS],
                    "source": "text",
                    "ts": int(now().timestamp() * 1000),
                },
            )

    tasks = [asyncio.create_task(down()), asyncio.create_task(up())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except WebSocketDisconnect:
        pass
    finally:
        for task in tasks:
            task.cancel()
            with contextlib.suppress(BaseException):
                await task


@router.post(
    "/sessions/{session_id}/async-answers", status_code=201, operation_id="start_async_answer"
)
async def async_answer(
    session_id: str, body: AsyncAnswerIn, c: Candidate, blob: BlobDep
) -> dict[str, Any]:
    """Asynchronous mode: one answer per question, its words (typed or recognised in the browser)
    saved at once and its audio uploaded in pieces."""
    sess = await _upload_session(c.db, c.claims) if body.bytes_total else c.sess
    if sess.mode != "async":
        raise Problem(409, "invalid-transition", "This session is not in the asynchronous mode")
    if sess.status in sessions_service.FINISHED:
        raise Problem(409, "session-already-completed", "This session is already finished")
    version = await c.db.get(KitVersion, sess.kit_version_id)
    doc = sessions_service.kit_doc_for(sess, version) if version else {"questions": []}
    if body.question_id not in {q["id"] for q in doc["questions"]}:
        raise Problem(404, "not-found", "Question not found")
    start = int(await _session_clock_ms(c.db, sess))
    if body.text and body.text.strip():
        await sessions_service.append_segments(
            c.db,
            sess,
            [
                {
                    "speaker": "ai",
                    "kind": "question",
                    "question_id": body.question_id,
                    "start_ms": start,
                    "end_ms": start,
                    "text": next(
                        q["text_en" if sess.language == "en" and q.get("text_en") else "text_fa"]
                        for q in doc["questions"]
                        if q["id"] == body.question_id
                    ),
                },
                {
                    "speaker": "candidate",
                    "kind": "answer",
                    "question_id": body.question_id,
                    "start_ms": start,
                    "end_ms": start + body.duration_ms,
                    "text": body.text.strip(),
                    "source": body.source,
                },
            ],
        )
    out: dict[str, Any] = {"question_id": body.question_id, "upload_id": None}
    if body.bytes_total > 0 and sess.recording_consent:
        upload = AsyncUpload(
            id=new_id("up"),
            tenant_id=sess.tenant_id,
            session_id=sess.id,
            question_id=body.question_id,
            bytes_total=body.bytes_total,
            content_type=body.content_type,
            status="uploading",
        )
        c.db.add(upload)
        await c.db.flush()
        out["upload_id"] = upload.id
        out["tus"] = {"resumable": True, "path": f"/v1/uploads/{upload.id}"}
    answered = {
        s["question_id"]
        for s in await sessions_service.load_segments(c.db, sess)
        if s["kind"] == "answer"
    }
    sess.question_index = len(answered)
    sess.status = "live"
    out["answered"] = len(answered)
    out["total"] = len(doc["questions"])
    _ = blob
    return out


async def _session_clock_ms(db: AsyncSession, sess: Session) -> int:
    started = sess.started_at or now()
    return int((now() - started).total_seconds() * 1000)


@router.api_route(
    "/uploads/{upload_id}", methods=["HEAD"], operation_id="head_upload", include_in_schema=True
)
async def head_upload(
    upload_id: str, request: Request, authorization: Annotated[str | None, Header()] = None
) -> Response:
    """tus: how many bytes the server already has, so an interrupted upload resumes there."""
    claims = tokens.read_session_token((authorization or "").removeprefix("Bearer ").strip())
    async with get_sessionmaker(request)() as db, db.begin():
        await set_tenant(db, claims["tid"])
        upload = await db.get(AsyncUpload, upload_id)
        if upload is None or upload.session_id != claims["sid"]:
            raise Problem(404, "not-found", "Not found")
        return Response(
            status_code=200,
            headers={
                "Upload-Offset": str(upload.bytes_received),
                "Upload-Length": str(upload.bytes_total),
                "Tus-Resumable": "1.0.0",
                "Cache-Control": "no-store",
            },
        )


@router.patch("/uploads/{upload_id}", operation_id="patch_upload")
async def patch_upload(
    upload_id: str,
    request: Request,
    blob: BlobDep,
    authorization: Annotated[str | None, Header()] = None,
    upload_offset: Annotated[int, Header(alias="Upload-Offset")] = 0,
) -> Response:
    """tus: append a chunk at the stated offset (a wrong offset is 409 and the client asks HEAD)."""
    claims = tokens.read_session_token((authorization or "").removeprefix("Bearer ").strip())
    chunk = await request.body()
    async with get_sessionmaker(request)() as db, db.begin():
        await set_tenant(db, claims["tid"])
        sess = await _upload_session(db, claims)
        upload = await db.get(AsyncUpload, upload_id, with_for_update=True)
        if upload is None or upload.session_id != claims["sid"]:
            raise Problem(404, "not-found", "Not found")
        if not sess.recording_consent:
            raise Problem(403, "consent-required", "Recording was not agreed to")
        if upload.status == "complete":
            return Response(
                status_code=204,
                headers={"Upload-Offset": str(upload.bytes_received), "Tus-Resumable": "1.0.0"},
            )
        if upload_offset != upload.bytes_received:
            return Response(
                status_code=409,
                headers={"Upload-Offset": str(upload.bytes_received), "Tus-Resumable": "1.0.0"},
            )
        if upload.bytes_received + len(chunk) > upload.bytes_total:
            raise Problem(413, "too-large", "More bytes than announced")
        prefix = key_for(sess.tenant_id, "async", sess.id, f"{upload.id}/")
        await blob.put(f"{prefix}{upload.chunks:06d}", chunk, "application/octet-stream")
        upload.chunks += 1
        upload.bytes_received += len(chunk)
        if upload.bytes_received >= upload.bytes_total:
            parts = [await blob.get(f"{prefix}{i:06d}") for i in range(upload.chunks)]
            final_key = key_for(sess.tenant_id, "recording", sess.id, f"{upload.question_id}.webm")
            await blob.put(final_key, b"".join(parts), upload.content_type)
            await blob.delete_prefix(prefix)
            org = await db.get(OrgSettings, sess.tenant_id)
            days = (org.recording_retention_days if org else 90) if sess.type != "practice" else 30
            from datetime import timedelta

            db.add(
                Recording(
                    id=new_id("rec"),
                    tenant_id=sess.tenant_id,
                    session_id=sess.id,
                    kind="practice" if sess.type == "practice" else "interview",
                    question_id=upload.question_id,
                    s3_key=final_key,
                    content_type=upload.content_type,
                    bytes_total=upload.bytes_total,
                    retention_until=now() + timedelta(days=days),
                    start_offset_ms=0,
                )
            )
            upload.status = "complete"
        return Response(
            status_code=204,
            headers={"Upload-Offset": str(upload.bytes_received), "Tus-Resumable": "1.0.0"},
        )


@router.put(
    "/sessions/{session_id}/recording", status_code=201, operation_id="upload_session_recording"
)
async def upload_recording(
    session_id: str,
    request: Request,
    c: Candidate,
    blob: BlobDep,
    question_id: str | None = None,
    start_ms: int = 0,
) -> dict[str, Any]:
    """Audio of a text or voice session: stored only when the candidate agreed to keep audio."""
    sess = c.sess
    if not sess.recording_consent:
        raise Problem(403, "consent-required", "Recording was not agreed to")
    data = await request.body()
    if not data or len(data) > MAX_UPLOAD:
        raise Problem(413, "too-large", "The recording is empty or too large")
    sess = await _upload_session(c.db, c.claims)
    if not sess.recording_consent:
        raise Problem(403, "consent-required", "Recording was not agreed to")
    from datetime import timedelta

    org = await c.db.get(OrgSettings, sess.tenant_id)
    days = 30 if sess.type == "practice" else (org.recording_retention_days if org else 90)
    key = key_for(sess.tenant_id, "recording", sess.id, f"{new_id('a')}.webm")
    await blob.put(key, data, request.headers.get("content-type", "audio/webm"))
    rec = Recording(
        id=new_id("rec"),
        tenant_id=sess.tenant_id,
        session_id=sess.id,
        kind="practice" if sess.type == "practice" else "interview",
        question_id=question_id,
        s3_key=key,
        content_type=request.headers.get("content-type", "audio/webm"),
        bytes_total=len(data),
        retention_until=now() + timedelta(days=days),
        start_offset_ms=start_ms,
    )
    c.db.add(rec)
    return {"recording_id": rec.id, "retention_until": rec.retention_until.isoformat()}


@router.post("/sessions/{session_id}/end", operation_id="end_session")
async def end(
    session_id: str, body: EndIn, c: Candidate, bus: BusDep, blob: BlobDep, request: Request
) -> dict[str, Any]:
    """Finish: every question answered is a full interview, otherwise a partial one."""
    sess = c.sess
    if sess.status in sessions_service.FINISHED:
        raise Problem(409, "session-already-completed", "This session is already finished")
    version = await c.db.get(KitVersion, sess.kit_version_id)
    doc = sessions_service.kit_doc_for(sess, version) if version else {"questions": []}
    total = len(doc["questions"])
    segments = await sessions_service.load_segments(c.db, sess)
    answered = {
        s["question_id"] for s in segments if s["kind"] == "answer" and s["speaker"] == "candidate"
    }
    if sess.mode == "async":
        pending = (
            await c.db.scalars(
                select(AsyncUpload).where(
                    AsyncUpload.session_id == sess.id, AsyncUpload.status != "complete"
                )
            )
        ).all()
        if pending:
            raise Problem(409, "upload-incomplete", "Some answers are still uploading")
    completion = "full" if total and len(answered) >= total else "partial"
    await bus.push(sess.id, "in", {"t": "end", "ts": int(now().timestamp() * 1000)})
    await sessions_service.finalize(c.db, sess, bus, completion=completion, reason=body.reason)
    await media_service.close_room(request.app.state.media, sess)
    return {
        "session_id": sess.id,
        "status": sess.status,
        "completion": completion,
        "human_decides": True,
        "report_within": "10 minutes" if sess.type != "practice" else "5 minutes",
    }


@router.post(
    "/sessions/{session_id}/human-review-requests",
    status_code=201,
    operation_id="request_human_review",
)
async def human_review(
    session_id: str, body: ReviewRequestIn, principal: CurrentPrincipal, request: Request
) -> dict[str, Any]:
    """The candidate asks for a person to look at their interview again (within 14 days)."""
    from datetime import timedelta

    from sohbat_api.db import system_session

    async with system_session(get_sessionmaker(request)) as db:
        sess = await db.get(Session, session_id)
        inv = await db.get(Invitation, sess.invitation_id) if sess and sess.invitation_id else None
        if sess is None or inv is None or inv.resana_user_id != principal.sub:
            raise Problem(404, "not-found", "Not found")
        if sess.ended_at is None or sess.ended_at + timedelta(days=14) < now():
            raise Problem(409, "review-window-closed", "The window to ask for a review has passed")
        existing = await db.scalar(
            select(HumanReviewRequest).where(
                HumanReviewRequest.session_id == sess.id,
                HumanReviewRequest.requested_by == principal.sub,
            )
        )
        if existing is not None:
            return {"id": existing.id, "status": existing.status}
        row = HumanReviewRequest(
            id=new_id("hrr"),
            tenant_id=sess.tenant_id,
            session_id=sess.id,
            requested_by=principal.sub,
            status="open",
            due_at=now() + timedelta(days=7),
        )
        db.add(row)
        audit(
            db, principal, tenant_id=sess.tenant_id, action="human_review.requested", target=sess.id
        )
        return {
            "id": row.id,
            "status": row.status,
            "due_at": row.due_at.isoformat() if row.due_at else None,
        }


_ = (UserDB, Interview, PublicLink)
