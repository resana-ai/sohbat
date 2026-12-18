"""The human interview assistant: live sessions, consent of everyone present, transcript pieces,
coverage of the kit's questions and the scorecard the interviewer edits and submits.

Nothing is transcribed before every participant consented, and nothing is recorded as a decision
without the interviewer submitting it (spec §3, §10).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.domain import messages
from sohbat_api.errors import Problem
from sohbat_api.models.kits import KitVersion
from sohbat_api.models.live import LiveParticipant, LiveSession, ScorecardDraft
from sohbat_api.models.sessions import Consent, Session
from sohbat_api.platform import Platform
from sohbat_api.problems import not_found
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services import tokens
from sohbat_api.services.common import dec, enc, now
from sohbat_api.services.events import audit
from sohbat_api.settings import Settings
from sohbat_common.heuristics import keywords
from sohbat_common.ids import new_id
from sohbat_common.persian import search_key

ASSIST_NOTICE = {
    "fa": "یک دستیار هوش مصنوعی این گفت‌وگو را رونوشت می‌کند و برای مصاحبه‌گر خلاصه و پیش‌نویس scorecard می‌سازد؛ تصمیم و امتیاز نهایی با انسان است. چهره، لحن و احساس شما بررسی نمی‌شود.",
    "en": "An AI assistant transcribes this conversation and drafts a summary and scorecard for the interviewer; scores and decisions stay with the person. Your face, tone and emotion are not analysed.",
}


async def get_live(session: AsyncSession, live_id: str) -> LiveSession:
    live = await session.get(LiveSession, live_id)
    if live is None:
        raise not_found("Live session not found")
    return live


async def create_live(
    session: AsyncSession,
    settings: Settings,
    *,
    tenant_id: str,
    kit_version: KitVersion,
    title: str,
    interviewer_id: str | None,
    candidate_name: str | None,
    scheduled_at: datetime | None,
    source: str,
    external_ref: str | None,
    language: str,
    candidate_phone: str | None = None,
) -> LiveSession:
    live_id = new_id("lv")
    sess = Session(
        id=new_id("ses"),
        tenant_id=tenant_id,
        type="live",
        kit_version_id=kit_version.id,
        external_ref=external_ref,
        language=language,
        mode="text",
        status="waiting",
        retention_until=now(),
    )
    session.add(sess)
    live = LiveSession(
        id=live_id,
        tenant_id=tenant_id,
        session_id=sess.id,
        kit_version_id=kit_version.id,
        title=title or kit_version.title,
        interviewer_id=interviewer_id,
        candidate_name_enc=enc(tenant_id, candidate_name),
        scheduled_at=scheduled_at,
        room_url=f"{str(settings.room_url).rstrip('/')}/live/{live_id}",
        source=source,
        external_ref=external_ref,
        language=language,
        status="scheduled",
    )
    session.add(live)
    await session.flush()
    session.add(
        LiveParticipant(
            id=new_id("lpt"),
            tenant_id=tenant_id,
            live_session_id=live.id,
            role="interviewer",
            user_id=interviewer_id,
        )
    )
    session.add(
        LiveParticipant(
            id=new_id("lpt"),
            tenant_id=tenant_id,
            live_session_id=live.id,
            role="candidate",
            name_enc=enc(tenant_id, candidate_name),
            phone_enc=enc(tenant_id, candidate_phone),
        )
    )
    await session.flush()
    return live


async def participants(session: AsyncSession, live_id: str) -> list[LiveParticipant]:
    return list(
        (
            await session.scalars(
                select(LiveParticipant)
                .where(LiveParticipant.live_session_id == live_id)
                .order_by(LiveParticipant.created_at)
            )
        ).all()
    )


def live_view(live: LiveSession, people: list[LiveParticipant] | None = None) -> dict[str, Any]:
    return {
        "id": live.id,
        "title": live.title,
        "status": live.status,
        "source": live.source,
        "language": live.language,
        "scheduled_at": live.scheduled_at.isoformat() if live.scheduled_at else None,
        "room_url": live.room_url,
        "external_ref": live.external_ref,
        "interviewer_id": live.interviewer_id,
        "kit_version_id": live.kit_version_id,
        "candidate_name": dec(live.tenant_id, live.candidate_name_enc),
        "session_id": live.session_id,
        "started_at": live.started_at.isoformat() if live.started_at else None,
        "ended_at": live.ended_at.isoformat() if live.ended_at else None,
        "version": live.version,
        "needs_time": bool(live.covered.get("_needs_time")) if live.covered else False,
        "consents": [
            {"id": p.id, "role": p.role, "status": p.consent_status} for p in (people or [])
        ],
    }


async def send_consent_link(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    live: LiveSession,
    participant: LiveParticipant,
    *,
    company: str,
) -> str:
    """An in-person candidate confirms on their own phone: an SMS link to the consent page."""
    token = tokens.new_link_token("cs")
    participant.consent_token_hash = tokens.hash_link(token)
    link = f"{str(settings.room_url).rstrip('/')}/c/{token}"
    phone = dec(live.tenant_id, participant.phone_enc)
    if not phone:
        raise Problem(
            422, "validation-error", "The candidate's phone number is needed to send the link"
        )
    subject, body = messages.consent_link(language=live.language, company=company, link=link)
    await platform.send_message(
        channel="sms",
        to=phone,
        text=body,
        subject=subject,
        org_id=live.tenant_id,
        locale=live.language,
        idempotency_key=f"sohbat:consent:{participant.id}:{participant.sent_count + 1}",
    )
    participant.sent_count += 1
    return link if settings.env in {"dev", "test"} else ""


async def record_participant_consent(
    session: AsyncSession,
    live: LiveSession,
    participant: LiveParticipant,
    *,
    granted: bool,
    source: str,
) -> None:
    participant.consent_status = "granted" if granted else "declined"
    participant.consent_at = now()
    session.add(
        Consent(
            id=new_id("con"),
            tenant_id=live.tenant_id,
            session_id=live.session_id,
            live_participant_id=participant.id,
            purpose="live_transcription",
            granted=granted,
            text_version="2026-12",
            recorded_at=now(),
        )
    )
    audit(
        session,
        None,
        tenant_id=live.tenant_id,
        actor=source,
        action="live.consent",
        target=live.id,
        details={"participant": participant.id, "granted": granted},
    )


async def all_consented(session: AsyncSession, live: LiveSession) -> bool:
    people = await participants(session, live.id)
    return {"candidate", "interviewer"}.issubset({p.role for p in people}) and all(
        p.consent_status == "granted" for p in people
    )


async def start(session: AsyncSession, live: LiveSession) -> None:
    if live.status in {"ended", "cancelled"}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    if not await all_consented(session, live):
        raise Problem(
            409, "consent-missing", "Not everyone has consented yet; only manual notes are possible"
        )
    live.status = "live"
    live.started_at = live.started_at or now()
    sess = await session.get(Session, live.session_id) if live.session_id else None
    if sess is not None:
        sess.status = "live"
        sess.started_at = sess.started_at or now()
        sess.recording_consent = False  # live transcription only; audio is never kept in this mode


async def stop(session: AsyncSession, live: LiveSession) -> None:
    if live.status != "live":
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    live.status = "ended"
    live.ended_at = now()
    sess = await session.get(Session, live.session_id) if live.session_id else None
    if sess is not None and sess.status not in {"completed", "evaluated"}:
        sess.status = "completed"
        sess.completion = "full"
        sess.ended_at = now()
        await sessions_service.enqueue_eval(session, sess, "scorecard")


def coverage(
    version: KitVersion, segments: list[dict[str, Any]], manual: dict[str, Any]
) -> dict[str, Any]:
    """Which of the kit's questions were touched: an interviewer's words that share their key
    words, or a mark the interviewer made by hand. No score is ever shown while the session runs."""
    interviewer = [
        s["text"] for s in segments if s["speaker"] == "interviewer" and s["kind"] != "note"
    ]
    items = []
    for q in version.questions_json:
        wanted = keywords(q["text_fa"] + " " + q.get("text_en", ""))
        best = 0.0
        for said in interviewer:
            have = keywords(said, minimum=2)
            if wanted:
                best = max(best, len(wanted & have) / len(wanted))
        auto = best >= 0.4
        marked = bool(manual.get(q["id"]))
        items.append(
            {
                "question_id": q["id"],
                "text_fa": q["text_fa"],
                "text_en": q.get("text_en", ""),
                "covered": auto or marked,
                "by": "marked" if marked else ("detected" if auto else None),
                "suggested_probes": [] if (auto or marked) else [p for p in q["probes"][:2]],
            }
        )
    covered = sum(1 for i in items if i["covered"])
    return {"covered": covered, "total": len(items), "items": items}


async def get_scorecard(session: AsyncSession, live: LiveSession) -> ScorecardDraft | None:
    return await session.scalar(
        select(ScorecardDraft).where(ScorecardDraft.live_session_id == live.id)
    )


def edit_scorecard_items(card: ScorecardDraft, edits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Only the evaluator can attest to transcript excerpts. Reuse the original
    evidence even when an editing client leaves that read-only field out.
    """
    original = {item["competency_id"]: item for item in card.items if item.get("competency_id")}
    seen: set[str] = set()
    updated: list[dict[str, Any]] = []
    for edit in edits:
        cid = edit.get("competency_id")
        if not isinstance(cid, str) or not cid or cid in seen:
            raise Problem(422, "invalid-request", "Each score needs a unique competency")
        seen.add(cid)
        before = original.get(cid, {})
        evidence = before.get("evidence", [])
        if edit.get("evidence", evidence) != evidence:
            raise Problem(422, "invalid-request", "Transcript evidence is read-only")
        score = edit.get("score")
        if score != "insufficient_evidence" and not (type(score) is int and 1 <= score <= 4):
            raise Problem(
                422, "invalid-request", "Choose a score from 1 to 4 or insufficient evidence"
            )
        # A manual scorecard can have new competencies, but never invented quotes.
        item = {**before, **edit, "evidence": evidence, "edited": True}
        for field in ("name_fa", "name_en", "rationale"):
            if not isinstance(item.setdefault(field, ""), str):
                raise Problem(422, "invalid-request", "Competency labels and reasons must be text")
            if field.startswith("name_") and before:
                item[field] = before.get(field, "")
        updated.append(item)
    if card.source != "manual" and seen != original.keys():
        raise Problem(409, "invalid-transition", "The scorecard has changed. Reload to review it")
    return updated


def scorecard_view(card: ScorecardDraft | None, live: LiveSession) -> dict[str, Any]:
    if card is None:
        return {
            "live_session_id": live.id,
            "status": "pending",
            "items": [],
            "summary": None,
            "decision": None,
        }
    return {
        "live_session_id": live.id,
        "status": card.status,
        "items": card.items,
        "summary": card.summary,
        "source": card.source,
        "decision": card.decision,
        "edited_by": card.edited_by,
        "submitted_at": card.submitted_at.isoformat() if card.submitted_at else None,
        "notice": "rules" if card.source == "rules" else None,
        "needs_human_review": True,
    }


def search(value: str) -> str:
    return search_key(value)
