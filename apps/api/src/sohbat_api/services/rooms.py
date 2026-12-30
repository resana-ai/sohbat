"""The candidate's side of an interview or a practice: the invitation page, the pre-check,
consents, accommodations, the alternative path, joining (and resuming) and withdrawing."""

import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.errors import Problem
from sohbat_api.models.interviews import (
    AlternativeRequest,
    Interview,
    Invitation,
    PublicLink,
)
from sohbat_api.models.kits import KitVersion
from sohbat_api.models.org import OrgSettings
from sohbat_api.models.sessions import Accommodation, Consent, Session
from sohbat_api.platform import Platform
from sohbat_api.platform.models import Notification, Recipient
from sohbat_api.services import media as media_service
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services import tokens
from sohbat_api.services.common import bind_tenant, contact_hmac, dec, enc, now
from sohbat_api.services.events import audit, invitation_changed
from sohbat_api.settings import Settings
from sohbat_common import disclosure
from sohbat_common.bus import Bus
from sohbat_common.ids import new_id
from sohbat_common.media import Media

TEXT_VERSION = "2026-12"
ACCOMMODATIONS = ("extra_time", "text_mode", "slow_tts", "captions", "breaks", "human_alt")
# spec §3: the extra time is 1.5x, the text mode and slow TTS change the mode, none changes a score
PRACTICE_LABEL = "practice"
LOW_DOWNLINK_KBPS = 128
SLOW_ROUND_TRIP_MS = 600


@dataclass(slots=True)
class RoomContext:
    kind: str  # invitation | public_link | practice
    tenant_id: str
    token: str
    kit_version: KitVersion
    invitation: Invitation | None = None
    link: PublicLink | None = None
    interview: Interview | None = None
    session: Session | None = None
    org: OrgSettings | None = None

    @property
    def language(self) -> str:
        if self.session is not None:
            return self.session.language
        return self.interview.language if self.interview else self.kit_version.language


async def resolve(session: AsyncSession, token: str, *, for_update: bool = False) -> RoomContext:
    """Find what a link points to (any tenant, a system lookup), then scope RLS to its tenant."""
    kind = tokens.link_kind(token)
    digest = tokens.hash_link(token)
    invitation = link = practice = None
    if kind == "invitation":
        stmt = select(Invitation).where(Invitation.token_hash == digest)
        invitation = await session.scalar(stmt.with_for_update() if for_update else stmt)
    elif kind == "public_link":
        link = await session.scalar(select(PublicLink).where(PublicLink.token_hash == digest))
    elif kind == "practice":
        practice = await session.scalar(select(Session).where(Session.room_token_hash == digest))
    found = invitation or link or practice
    if kind is None or found is None:
        raise Problem(404, "invitation-not-found", "This link is not valid")
    tenant_id = found.tenant_id
    await bind_tenant(session, tenant_id)
    interview = None
    open_session: Session | None = practice
    if invitation is not None:
        interview = await session.get(Interview, invitation.interview_id)
        open_session = await session.scalar(
            select(Session)
            .where(Session.invitation_id == invitation.id, Session.deleted_at.is_(None))
            .order_by(Session.created_at.desc())
        )
    elif link is not None:
        interview = await session.get(Interview, link.interview_id)
    kit_version_id = (
        practice.kit_version_id if practice else interview.kit_version_id if interview else ""
    )
    kit_version = await session.get(KitVersion, kit_version_id)
    if kit_version is None:
        raise Problem(404, "invitation-not-found", "This link is not valid")
    org = await session.get(OrgSettings, tenant_id) if interview else None
    return RoomContext(
        kind="invitation" if invitation else "public_link" if link else "practice",
        tenant_id=tenant_id,
        token=token,
        kit_version=kit_version,
        invitation=invitation,
        link=link,
        interview=interview,
        session=open_session,
        org=org,
    )


def ensure_usable(ctx: RoomContext) -> None:
    """A link works until the deadline, unless it was withdrawn, revoked or already finished."""
    inv = ctx.invitation
    if inv is not None:
        if inv.status == "revoked":
            raise Problem(410, "invitation-revoked", "This invitation was withdrawn")
        if inv.status == "withdrawn":
            raise Problem(410, "invitation-revoked", "This invitation was withdrawn")
        if inv.status == "expired" or (inv.status != "paused_alt" and inv.expires_at < now()):
            raise Problem(410, "invitation-expired", "This interview's deadline has passed")
    if ctx.kind == "practice" and ctx.session is not None:
        if ctx.session.deleted_at is not None:
            raise Problem(404, "invitation-not-found", "This link is not valid")
        if (
            ctx.session.expires_at
            and ctx.session.expires_at < now()
            and ctx.session.status == "waiting"
        ):
            raise Problem(410, "invitation-expired", "This practice link has expired")


def allowed_modes(ctx: RoomContext) -> list[str]:
    modes = set(ctx.kit_version.modes or ["text"])
    if ctx.interview and ctx.interview.allowed_modes:
        modes &= set(ctx.interview.allowed_modes)
    if ctx.org and ctx.org.allowed_modes:
        modes &= set(ctx.org.allowed_modes)
    modes.add("text")  # text mode is always open (spec §3 "allowed_modes")
    order = ["voice", "audio_low", "text", "async"]
    return [m for m in order if m in modes]


def disclosure_text(ctx: RoomContext) -> dict[str, str]:
    notice = (ctx.interview.notice_text if ctx.interview else "") or ""
    extra = (ctx.org.disclosure_text if ctx.org else "") or ""
    merged = "\n".join(t for t in (extra, notice) if t.strip())
    return {lang: disclosure.compose(lang, merged) for lang in ("fa", "en")}


def competency_names(ctx: RoomContext, language: str) -> list[str]:
    return [
        c["name_en" if language == "en" and c.get("name_en") else "name_fa"]
        for c in ctx.kit_version.rubric_json
    ]


def view(ctx: RoomContext, settings: Settings) -> dict[str, Any]:
    """The invitation page: who is asking, what is measured, the AI disclosure and the choices."""
    language = ctx.language
    questions = ctx.kit_version.questions_json
    inv, interview, sess = ctx.invitation, ctx.interview, ctx.session
    status = (
        "link"
        if ctx.kind == "public_link"
        else (inv.status if inv else (sess.status if sess else "waiting"))
    )
    return {
        "kind": ctx.kind,
        "status": status,
        "company": (interview.company_name if interview else "") or "",
        "title": (interview.title if interview else ctx.kit_version.title),
        "language": language,
        "duration_min": interview.duration_min if interview else ctx.kit_version.duration_min,
        "questions": len(sess.custom_kit["questions"])
        if sess and sess.custom_kit
        else len(questions),
        "competencies": competency_names(ctx, language),
        "disclosure": disclosure_text(ctx),
        "ai_badge": disclosure.SHORT_BADGE,
        "modes": allowed_modes(ctx),
        "accommodations": [a for a in ACCOMMODATIONS if a != "human_alt"]
        if ctx.kind != "practice"
        else ["extra_time", "text_mode", "slow_tts", "captions", "breaks"],
        "alt_path": {
            "available": ctx.kind != "practice",
            "contact": (interview.alt_path_contact if interview else None),
        },
        "deadline": inv.expires_at.isoformat() if inv else None,
        "paused": inv is not None and inv.status == "paused_alt",
        "recording": {
            "retention_days": interview.retention_days if interview else 1,
            "default": False,
        },
        "preview": bool(sess and sess.preview),
        "requires_claim": ctx.kind == "public_link",
        "requires_otp": ctx.kind == "public_link" and settings.public_link_otp,
        "session_id": sess.id if sess else None,
        "consents": {
            "disclosure_confirmed": bool(sess and sess.disclosure_confirmed_at),
            "recording": bool(sess and sess.recording_consent),
        },
        "tavan": bool(settings.tavan_enabled and settings.tavan_url)
        and any(q.get("type") == "technical" for q in questions),
    }


async def mark_opened(session: AsyncSession, ctx: RoomContext) -> None:
    inv = ctx.invitation
    if inv is not None and inv.status in {"created", "sent"}:
        inv.status = "opened"
        invitation_changed(session, inv, "opened")


def recommend_mode(check: dict[str, Any], allowed: list[str]) -> tuple[str, str]:
    """(mode, net profile) from the 20-second pre-check; the candidate may change it."""
    mic = bool(check.get("microphone", True))
    kbps = float(check.get("downlink_kbps") or 0)
    rtt = float(check.get("rtt_ms") or 0)
    udp_blocked = check.get("udp") is False
    browser_speech = bool(check.get("speech_recognition", False))
    if not mic:
        profile, mode = "no_microphone", "text"
    elif udp_blocked and kbps and kbps < 256:
        profile, mode = "tcp_only_low", "audio_low"
    elif udp_blocked:
        profile, mode = "tcp_only", "voice"
    elif kbps and (kbps < LOW_DOWNLINK_KBPS or rtt > SLOW_ROUND_TRIP_MS):
        profile, mode = "low", "audio_low"
    elif kbps == 0 and rtt == 0:
        profile, mode = "unknown", "voice" if browser_speech else "text"
    else:
        profile, mode = "good", "voice"
    if mode in {"voice", "audio_low"} and not browser_speech and not check.get("livekit", False):
        mode = "text"  # no speech engine in the browser and no media server: type
    if mode not in allowed:
        mode = "text"
    return mode, profile


async def record_consents(
    session: AsyncSession, platform: Platform, ctx: RoomContext, body: dict[str, Any]
) -> Session:
    """The AI disclosure and the choices on recording and model improvement, kept apart."""
    if not body.get("ai_disclosure"):
        raise Problem(
            403, "disclosure-not-confirmed", "Confirm that this interview is run by an AI first"
        )
    sess = ctx.session
    if sess is None:
        sess = await create_session_for(session, ctx, mode=body.get("mode") or "text")
        ctx.session = sess
    if sess.status in {"completed", "partial", "evaluated"}:
        raise Problem(409, "session-already-completed", "This session is already finished")
    recording = bool(body.get("recording"))
    training = bool(body.get("model_improvement"))
    grants: dict[str, str] = {}
    user_id = ctx.invitation.resana_user_id if ctx.invitation else sess.user_id
    stamp = now()
    consent_ids: list[str] = []
    for purpose, granted in (
        ("ai_disclosure", True),
        ("ai_processing", True),
        ("recording", recording),
        ("model_improvement", training),
    ):
        consent = Consent(
            id=new_id("con"),
            tenant_id=ctx.tenant_id,
            session_id=sess.id,
            invitation_id=ctx.invitation.id if ctx.invitation else None,
            purpose=purpose,
            granted=granted,
            text_version=TEXT_VERSION,
            recorded_at=stamp,
        )
        if granted and user_id and purpose in {"recording", "model_improvement"}:
            try:  # a person with a Resana account also gets a Grant they can revoke in Core
                consent.core_grant_id = await platform.create_grant(
                    subject=user_id,
                    audience="sohbat",
                    purpose=f"sohbat.{purpose}",
                    data=[sess.id],
                    org_id=sess.tenant_id if ctx.invitation is not None else None,
                )
            except Problem:
                consent.core_grant_id = None
        session.add(consent)
        consent_ids.append(consent.id)
        if consent.core_grant_id:
            grants[purpose] = consent.core_grant_id
    sess.consent_ids = [*sess.consent_ids, *consent_ids]
    sess.disclosure_confirmed_at = stamp
    sess.recording_consent = recording
    sess.training_consent = training and ctx.kind != "practice"
    await session.flush()
    return sess


async def create_session_for(session: AsyncSession, ctx: RoomContext, *, mode: str) -> Session:
    """The session row of an invitation, made when the candidate first answers the disclosure."""
    if ctx.invitation is None or ctx.interview is None:
        raise Problem(404, "invitation-not-found", "This link is not valid")
    interview = ctx.interview
    sess = Session(
        id=new_id("ses"),
        tenant_id=ctx.tenant_id,
        type="ai_interview",
        kit_version_id=ctx.kit_version.id,
        interview_id=interview.id,
        invitation_id=ctx.invitation.id,
        external_ref=ctx.invitation.external_ref,
        language=interview.language,
        mode=mode,
        status="waiting",
        preview=ctx.invitation.source == "preview",
        retention_until=now() + timedelta(days=interview.retention_days),
        user_id=ctx.invitation.resana_user_id,
    )
    # what the candidate asked for on the invitation page, before there was a session to put it on
    earlier = (
        await session.scalars(
            select(Accommodation).where(
                Accommodation.invitation_id == ctx.invitation.id, Accommodation.session_id.is_(None)
            )
        )
    ).all()
    sess.accommodations = sorted({row.type for row in earlier})
    session.add(sess)
    await session.flush()
    for row in earlier:
        row.session_id = sess.id
    return sess


async def apply_accommodations(
    session: AsyncSession, ctx: RoomContext, types: list[str]
) -> list[str]:
    """Recorded, applied at once, never asked to be proven, never in a score (spec §3)."""
    sess = ctx.session
    clean = [t for t in dict.fromkeys(types) if t in ACCOMMODATIONS and t != "human_alt"]
    for t in clean:
        session.add(
            Accommodation(
                id=new_id("acc"),
                tenant_id=ctx.tenant_id,
                session_id=sess.id if sess else None,
                invitation_id=ctx.invitation.id if ctx.invitation else None,
                type=t,
                status="applied",
            )
        )
    if sess is not None:
        sess.accommodations = sorted({*sess.accommodations, *clean})
    return clean


async def alternative_request(
    session: AsyncSession,
    platform: Platform,
    ctx: RoomContext,
    *,
    preferred_contact: str | None,
    note: str | None,
) -> AlternativeRequest:
    """ "I want an interview with a person": the deadline pauses until the recruiter answers; no
    reason is asked for (spec §3 "مسیر جایگزین")."""
    inv = ctx.invitation
    if inv is None or ctx.interview is None:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    if inv.status in {"completed", "revoked", "withdrawn", "expired"}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    request = AlternativeRequest(
        id=new_id("alt"),
        tenant_id=ctx.tenant_id,
        invitation_id=inv.id,
        interview_id=inv.interview_id,
        preferred_contact_enc=enc(ctx.tenant_id, preferred_contact),
        note_enc=enc(ctx.tenant_id, note),
        status="open",
    )
    session.add(request)
    inv.status = "paused_alt"
    inv.paused_at = now()
    invitation_changed(session, inv, "alternative_requested")
    audit(
        session,
        None,
        tenant_id=ctx.tenant_id,
        actor="candidate",
        action="alternative.requested",
        target=inv.id,
    )
    await session.flush()
    recruiters = [
        m
        for m in await platform.org_members(ctx.tenant_id)
        if m.role in {"owner", "admin", "recruiter"}
    ]
    for member in recruiters[:10]:
        await platform.notify(
            Notification(
                recipient=Recipient(user_id=member.user_id),
                template="sohbat.alternative_requested",
                data={
                    "interview_id": inv.interview_id,
                    "request_id": request.id,
                    "title": "درخواست مصاحبه با انسان",
                    "message": "یک متقاضی خواسته با یک انسان مصاحبه کند.",
                },
                channels=["in_app", "email"],
                org_id=ctx.tenant_id,
                idempotency_key=f"alt:{request.id}:{member.user_id}",
            )
        )
    return request


async def resolve_alternative(
    session: AsyncSession, request: AlternativeRequest, *, resolution: str, user_id: str
) -> AlternativeRequest:
    request.status = "closed" if resolution != "offered" else "offered"
    request.resolution = resolution
    request.resolved_by = user_id
    request.resolved_at = now()
    inv = await session.get(Invitation, request.invitation_id)
    if inv is not None and inv.status == "paused_alt":
        paused = inv.paused_at or now()
        if resolution in {"ai_path_kept", "other"}:
            inv.status = "opened"
            inv.expires_at = inv.expires_at + (now() - paused)  # the clock was stopped meanwhile
        else:  # a person will interview them: the AI invitation is done
            inv.status = "withdrawn"
            invitation_changed(session, inv, "withdrawn")
        inv.paused_at = None
    return request


async def join(
    session: AsyncSession,
    bus: Bus,
    settings: Settings,
    ctx: RoomContext,
    *,
    device_id: str,
    mode: str,
    net_profile: str | None,
    media: Media | None = None,
) -> dict[str, Any]:
    """Join (or resume) the session: checks, a session token, and the conductor is called in."""
    ensure_usable(ctx)
    sess = ctx.session
    inv = ctx.invitation
    if inv is not None and inv.status == "paused_alt":
        raise Problem(
            409, "invalid-transition", "The deadline is paused until the recruiter replies"
        )
    if sess is None or sess.disclosure_confirmed_at is None:
        raise Problem(
            403, "disclosure-not-confirmed", "Confirm that this interview is run by an AI first"
        )
    if sess.status in {"completed", "partial", "evaluated", "withdrawn"}:
        raise Problem(409, "session-already-completed", "This session is already finished")
    if mode not in allowed_modes(ctx):
        raise Problem(409, "mode-not-allowed", "This mode is not allowed here")
    resuming = sess.status in {"live", "reconnecting", "interrupted"} or sess.started_at is not None
    if sess.status == "interrupted" or (
        resuming and sess.device_id and sess.device_id == device_id and sess.status != "live"
    ):
        if sess.resume_count >= settings.resume_limit:
            raise Problem(409, "resume-limit-reached", "A session can be resumed at most twice")
        sess.resume_count += 1
    if mode != "async" and not await sessions_service.has_capacity(bus):
        raise Problem(503, "media-capacity", "Interviewer capacity is full", retry_after=30)
    sess.device_id = device_id  # opening it on a second device closes the first one
    sess.mode = mode
    sess.net_profile = net_profile or sess.net_profile
    sess.last_heartbeat_at = now()
    first_time = sess.started_at is None
    if first_time:
        sess.started_at = now()
        if inv is not None:
            inv.status = "in_progress"
            invitation_changed(session, inv, "started")
    elif inv is not None and inv.status == "interrupted":
        inv.status = "in_progress"
    if sess.status in {"interrupted", "reconnecting"}:
        sess.status = "live"
    token, ttl = tokens.issue_session_token(
        session_id=sess.id, tenant_id=ctx.tenant_id, device_id=device_id, kind=ctx.kind
    )
    await session.flush()
    if mode == "async":
        sess.status = "live"
    else:
        await bus.push(sess.id, "out", {"type": "joined", "device": device_id[:6]})
        await bus.heartbeat(sess.id, "room", settings.heartbeat_ttl_seconds)
        if first_time or not await bus.alive(sess.id, "conductor"):
            await bus.enqueue(sess.id)
    livekit = await media_service.join_room(media, settings, sess, mode=mode, device_id=device_id)
    return {
        "session_id": sess.id,
        "session_token": token,
        "expires_in": ttl,
        "mode": mode,
        "transport": "livekit" if livekit else "text",
        "livekit": livekit,
        "resumed": not first_time,
        "resume_count": sess.resume_count,
        "status": sess.status,
        "question_index": sess.question_index,
        "recording": sess.recording_consent,
    }


async def withdraw(session: AsyncSession, ctx: RoomContext, bus: Bus, blob: Any) -> None:
    """The candidate leaves, before or during the session: it closes and its data is deleted."""
    inv = ctx.invitation
    sess = ctx.session
    if inv is not None:
        if inv.status in {"completed", "revoked", "expired"}:
            raise Problem(409, "invalid-transition", "Not allowed in the current status")
        inv.status = "withdrawn"
        invitation_changed(session, inv, "withdrawn")
    if sess is not None and sess.status not in {"evaluated"}:
        await sessions_service.erase(session, sess, bus, blob, status="withdrawn")


def new_device_id() -> str:
    return secrets.token_hex(8)


def normalize_candidate(body: dict[str, Any], tenant_id: str) -> dict[str, Any]:
    name = str(body.get("name", "")).strip()
    phone = body.get("phone")
    email = body.get("email")
    key_source = phone or email
    if not name or not key_source:
        raise Problem(422, "validation-error", "A name and a phone or e-mail are required")
    return {
        "name_enc": enc(tenant_id, name),
        "phone_enc": enc(tenant_id, phone),
        "email_enc": enc(tenant_id, email),
        "hmac": contact_hmac(tenant_id, str(key_source)),
    }


def candidate_name(inv: Invitation) -> str:
    return dec(inv.tenant_id, inv.candidate_name_enc)
