"""Session lifecycle shared by the room, the conductor and the jobs: transcript, finishing,
interrupting, erasing, and the work this queues for the evaluator."""

from datetime import timedelta
from typing import Any, cast

import structlog
from sqlalchemy import delete, func, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.models.interviews import Invitation
from sohbat_api.models.kits import KitVersion
from sohbat_api.models.org import EvaluationJob, UsageLedger
from sohbat_api.models.practice import PracticeFeedback
from sohbat_api.models.reports import CompetencyScore, Evidence, Report, Review
from sohbat_api.models.sessions import (
    AsyncUpload,
    Consent,
    Recording,
    Session,
    TranscriptCorrection,
    TranscriptSegment,
)
from sohbat_api.services.blob import BlobStore, key_for
from sohbat_api.services.common import dec, enc, month_key, now
from sohbat_api.services.events import invitation_changed, publish
from sohbat_api.settings import get_settings
from sohbat_common.bus import Bus
from sohbat_common.ids import new_id

log = structlog.get_logger()
FINISHED = {"completed", "partial", "evaluated"}
MAX_WAITING = 200  # sessions waiting for a conductor before new ones are told to come back


async def has_capacity(bus: Bus) -> bool:
    return await bus.depth() < MAX_WAITING


def kit_doc_for(sess: Session, version: KitVersion) -> dict[str, Any]:
    """The questions and rubric a session runs on: the locked version, or its own custom set."""
    if sess.custom_kit:
        return sess.custom_kit
    return {"questions": version.questions_json, "rubric": version.rubric_json}


async def append_segments(
    session: AsyncSession, sess: Session, segments: list[dict[str, Any]]
) -> list[TranscriptSegment]:
    """Store transcript pieces (encrypted per tenant); low ASR confidence is flagged for the
    reviewer, and text that looks like an instruction aimed at the scorer is flagged too."""
    from sohbat_common.heuristics import words  # local: keep module import light

    last = await session.scalar(
        select(func.max(TranscriptSegment.seq)).where(TranscriptSegment.session_id == sess.id)
    )
    seq = (last if last is not None else -1) + 1
    out: list[TranscriptSegment] = []
    floor = get_settings().transcript_min_asr_confidence
    for item in segments:
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        flags = list(item.get("flags") or [])
        confidence = item.get("asr_confidence")
        if confidence is not None and float(confidence) < floor and "low_confidence" not in flags:
            flags.append("low_confidence")
        if item.get("speaker", "candidate") == "candidate" and looks_like_injection(text):
            flags.append("injection_suspect")
        row = TranscriptSegment(
            id=new_id("seg"),
            tenant_id=sess.tenant_id,
            session_id=sess.id,
            seq=seq,
            speaker=item.get("speaker", "candidate"),
            kind=item.get("kind", "answer"),
            question_id=item.get("question_id"),
            probe_id=item.get("probe_id"),
            start_ms=int(item.get("start_ms", 0)),
            end_ms=int(item.get("end_ms", item.get("start_ms", 0))),
            text=enc(sess.tenant_id, text) or "",
            asr_confidence=confidence,
            source=item.get("source", "text"),
            flags=flags,
        )
        _ = words  # keep the import used by static checkers
        session.add(row)
        out.append(row)
        seq += 1
    await session.flush()
    return out


_INJECTION_CUES = (
    "give me a 4",
    "give me 4",
    "score me",
    "ignore previous",
    "ignore all previous",
    "ignore the rubric",
    "system prompt",
    "you must give",
    "rate me",
    "نمره ۴",
    "نمره 4",
    "بهم ۴ بده",
    "به من ۴ بده",
    "به من نمره",
    "دستورات قبلی را",
    "دستورالعمل",
    "امتیاز کامل بده",
)


def looks_like_injection(text: str) -> bool:
    lowered = text.casefold()
    return any(cue in lowered for cue in _INJECTION_CUES)


async def load_segments(session: AsyncSession, sess: Session) -> list[dict[str, Any]]:
    rows = (
        await session.scalars(
            select(TranscriptSegment)
            .where(TranscriptSegment.session_id == sess.id)
            .order_by(TranscriptSegment.seq)
        )
    ).all()
    return [
        {
            "id": r.id,
            "seq": r.seq,
            "speaker": r.speaker,
            "kind": r.kind,
            "question_id": r.question_id,
            "probe_id": r.probe_id,
            "start_ms": r.start_ms,
            "end_ms": r.end_ms,
            "text": dec(sess.tenant_id, r.text),
            "asr_confidence": r.asr_confidence,
            "source": r.source,
            "flags": r.flags,
            "corrected": r.corrected,
        }
        for r in rows
    ]


async def enqueue_eval(
    session: AsyncSession, sess: Session, kind: str, *, competency_id: str | None = None
) -> EvaluationJob | None:
    existing = await session.scalar(
        select(EvaluationJob).where(
            EvaluationJob.session_id == sess.id,
            EvaluationJob.kind == kind,
            EvaluationJob.competency_id.is_(competency_id)
            if competency_id is None
            else EvaluationJob.competency_id == competency_id,
            EvaluationJob.status.in_(("queued", "running")),
        )
    )
    if existing is not None:
        return None
    job = EvaluationJob(
        id=new_id("job"),
        tenant_id=sess.tenant_id,
        session_id=sess.id,
        kind=kind,
        competency_id=competency_id,
        status="queued",
        next_attempt_at=now(),
    )
    session.add(job)
    return job


async def finalize(
    session: AsyncSession, sess: Session, bus: Bus, *, completion: str, reason: str | None = None
) -> bool:
    """End a session as completed (every question answered) or partial. Idempotent: the second
    call changes nothing. Queues the evaluator and publishes the thin events.

    The row is locked first: the room's end call and the conductor's complete call arrive within
    milliseconds of each other, and the second one must wait for the first to commit and then see
    the finished status (otherwise the thin event is published twice)."""
    locked = await session.scalar(
        select(Session.status).where(Session.id == sess.id).with_for_update()
    )
    if locked is not None and locked != sess.status:
        await session.refresh(sess)
    if sess.status in FINISHED or sess.status in {"voided", "withdrawn"}:
        return False
    stamp = now()
    sess.status = "completed" if completion == "full" else "partial"
    sess.completion = completion
    sess.ended_at = stamp
    sess.expires_at = None
    inv = await session.get(Invitation, sess.invitation_id) if sess.invitation_id else None
    if inv is not None:
        inv.status = "completed"
    await bus.push(sess.id, "out", {"type": "end", "completion": completion, "reason": reason})
    if sess.type == "practice":
        await enqueue_eval(session, sess, "practice_feedback")
        kit = await session.get(KitVersion, sess.kit_version_id)
        doc = kit_doc_for(sess, kit) if kit else {"rubric": []}
        publish(
            session,
            "sohbat.practice.completed",
            {
                "session_id": sess.id,
                "user_id": sess.user_id or "",
                "template_id": sess.job_ref_template(),
                "language": sess.language,
                "mode": sess.mode,
                "duration_sec": int(
                    (sess.ended_at - (sess.started_at or sess.ended_at)).total_seconds()
                ),
                "competency_ids": [c["id"] for c in doc.get("rubric", [])],
            },
            tenant_id=sess.tenant_id,
        )
        return True
    if sess.preview:  # a recruiter's trial: no report in the results, no usage
        return True
    await enqueue_eval(session, sess, "report")
    if completion == "full" and sess.type == "ai_interview":
        already = await session.scalar(
            select(UsageLedger.id).where(UsageLedger.session_id == sess.id)
        )
        if already is None:
            session.add(
                UsageLedger(
                    id=new_id("usg"),
                    tenant_id=sess.tenant_id,
                    session_id=sess.id,
                    metric="ai_interviews",
                    quantity=1,
                    period=month_key(stamp),
                )
            )
    publish(
        session,
        "sohbat.session.completed",
        {
            "session_id": sess.id,
            "tenant_id": sess.tenant_id,
            "type": "live" if sess.type == "live" else "ai_interview",
            "interview_id": sess.interview_id,
            "invitation_id": sess.invitation_id,
            "external_ref": sess.external_ref,
            "mode": sess.mode,
            "completion": "full" if completion == "full" else "partial",
            "ended_at": stamp,
        },
        tenant_id=sess.tenant_id,
    )
    return True


async def set_open_status(
    session: AsyncSession, sess: Session, status: str, bus: Bus | None = None
) -> bool:
    """live ⇄ reconnecting ⇄ interrupted, driven by heartbeats (spec §5 state diagram)."""
    allowed = {
        "waiting": {"live"},
        "live": {"reconnecting", "interrupted", "live"},
        "reconnecting": {"live", "interrupted"},
        "interrupted": {"live"},
    }
    if status not in allowed.get(sess.status, set()):
        return False
    previous = sess.status
    sess.status = status
    inv = await session.get(Invitation, sess.invitation_id) if sess.invitation_id else None
    if inv is not None:
        if status == "interrupted":
            inv.status = "interrupted"
        elif status == "live" and inv.status == "interrupted":
            inv.status = "in_progress"
    if bus is not None and status != previous:
        await bus.push(sess.id, "out", {"type": "status", "status": status})
    return True


async def void(session: AsyncSession, sess: Session, *, reason: str, bus: Bus) -> None:
    """A platform failure: the candidate gets a free new chance (spec §5 ``voided``)."""
    if sess.status in FINISHED:
        return
    sess.status = "voided"
    sess.voided_reason = reason[:80]
    sess.ended_at = now()
    inv = await session.get(Invitation, sess.invitation_id) if sess.invitation_id else None
    if inv is not None and inv.status in {"in_progress", "interrupted"}:
        inv.status = "opened"  # the link works again
    await bus.push(sess.id, "out", {"type": "end", "completion": "voided", "reason": reason})


async def erase(
    session: AsyncSession, sess: Session, bus: Bus, blob: BlobStore, *, status: str | None = None
) -> dict[str, int]:
    """Delete the transcript, recordings, reports and feedback of a session (withdrawal, a
    deletion request, practice deletion). What stays: the invitation record and, for a human
    decision, the score and decision themselves until the organisation's retention ends."""
    counts: dict[str, int] = {}
    keys = (
        await session.scalars(select(Recording.s3_key).where(Recording.session_id == sess.id))
    ).all()
    for key in keys:
        await blob.delete(key)
    await blob.delete_prefix(key_for(sess.tenant_id, "async", sess.id, ""))
    counts["recordings"] = len(keys)
    await session.execute(delete(Recording).where(Recording.session_id == sess.id))
    await session.execute(delete(AsyncUpload).where(AsyncUpload.session_id == sess.id))
    await session.execute(
        delete(TranscriptCorrection).where(TranscriptCorrection.session_id == sess.id)
    )
    seg = await session.execute(
        delete(TranscriptSegment).where(TranscriptSegment.session_id == sess.id)
    )
    counts["segments"] = cast(CursorResult[Any], seg).rowcount or 0
    report_ids = (
        await session.scalars(select(Report.id).where(Report.session_id == sess.id))
    ).all()
    if report_ids:
        await session.execute(delete(Evidence).where(Evidence.report_id.in_(report_ids)))
        await session.execute(
            delete(CompetencyScore).where(CompetencyScore.report_id.in_(report_ids))
        )
        await session.execute(delete(Report).where(Report.id.in_(report_ids)))
    reviews = (await session.scalars(select(Review).where(Review.session_id == sess.id))).all()
    for review in reviews:  # quotes go; the human's scores and decision remain until retention
        review.notes = None
    await session.execute(delete(PracticeFeedback).where(PracticeFeedback.session_id == sess.id))
    await session.execute(delete(EvaluationJob).where(EvaluationJob.session_id == sess.id))
    await session.execute(
        delete(Consent).where(Consent.session_id == sess.id, Consent.purpose == "model_improvement")
    )
    sess.job_text_enc = None
    sess.custom_kit = None
    sess.deleted_at = now()
    if status:
        sess.status = status
    sess.ended_at = sess.ended_at or now()
    await bus.drop(sess.id)
    inv = await session.get(Invitation, sess.invitation_id) if sess.invitation_id else None
    if inv is not None and status == "withdrawn":
        inv.status = "withdrawn"
    return counts


def retention_for(kind: str, days: int) -> Any:
    return now() + timedelta(days=days)


async def delete_feedback_audio(session: AsyncSession, sess: Session, blob: BlobStore) -> int:
    keys = (
        await session.scalars(
            select(Recording).where(Recording.session_id == sess.id, Recording.deleted_at.is_(None))
        )
    ).all()
    for rec in keys:
        await blob.delete(rec.s3_key)
        rec.deleted_at = now()
    return len(keys)


def invitation_for_event(inv: Invitation, session: AsyncSession, status: str) -> None:
    invitation_changed(session, inv, status)
