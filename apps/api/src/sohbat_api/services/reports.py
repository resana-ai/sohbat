"""Reports, transcripts, playback, reviews, corrections, comparisons and CSV export.

Every report carries ``needs_human_review: true`` and no overall score; the decision is a person's
``Review``. Playback is a five-minute signed link, never a download, and each one is audited.
"""

import csv
import io
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.access import Access
from sohbat_api.errors import Problem
from sohbat_api.models.interviews import Interview, Invitation
from sohbat_api.models.kits import KitVersion
from sohbat_api.models.reports import CompetencyScore, Evidence, Report, Review
from sohbat_api.models.sessions import Recording, Session, TranscriptCorrection, TranscriptSegment
from sohbat_api.problems import not_found
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services.blob import BlobStore
from sohbat_api.services.common import dec, enc, now
from sohbat_api.services.events import audit
from sohbat_api.settings import Settings
from sohbat_common.ids import new_id

DECISIONS = ("advance", "hold", "decline")
REVIEW_WINDOW_DAYS = 14


async def get_session_for(session: AsyncSession, session_id: str, who: Access) -> Session:
    sess = await session.get(Session, session_id)
    if sess is None or sess.deleted_at is not None or sess.preview or sess.type == "practice":
        raise not_found("Session not found")
    if who.level < 3:  # an interviewer sees only their own live sessions' material
        raise Problem(403, "review-not-allowed", "Your role cannot see this session")
    return sess


async def latest_report(session: AsyncSession, session_id: str) -> Report | None:
    return await session.scalar(
        select(Report)
        .where(Report.session_id == session_id, Report.status != "superseded")
        .order_by(Report.revision.desc(), Report.created_at.desc())
        .limit(1)
    )


async def latest_review(session: AsyncSession, session_id: str) -> Review | None:
    return await session.scalar(
        select(Review)
        .where(Review.session_id == session_id)
        .order_by(Review.decided_at.desc())
        .limit(1)
    )


def review_view(review: Review | None) -> dict[str, Any] | None:
    if review is None:
        return None
    return {
        "id": review.id,
        "reviewer_id": review.reviewer_id,
        "decision": review.decision,
        "final_scores": review.final_scores,
        "changes": review.changes,
        "notes": review.notes,
        "decided_at": review.decided_at.isoformat(),
    }


async def report_view(
    session: AsyncSession, sess: Session, report: Report | None
) -> dict[str, Any]:
    version = await session.get(KitVersion, sess.kit_version_id)
    rubric = {c["id"]: c for c in (version.rubric_json if version else [])}
    probe_rows = (
        await session.scalars(
            select(TranscriptSegment)
            .where(TranscriptSegment.session_id == sess.id, TranscriptSegment.kind == "probe")
            .order_by(TranscriptSegment.seq)
        )
    ).all()
    probes = [{"question_id": r.question_id, "probe_id": r.probe_id} for r in probe_rows]
    base: dict[str, Any] = {
        "session_id": sess.id,
        "needs_human_review": True,
        "mode": sess.mode,
        "kit_version": {"id": version.id, "hash": version.content_hash[:19]} if version else None,
        "external_ref": sess.external_ref,
        "completion": sess.completion,
        "language": sess.language,
        "probes_asked": probes,
        "review": review_view(await latest_review(session, sess.id)),
    }
    if report is None:
        base.update(status="pending", report_id=None, competencies=[], summary=None)
        return base
    scores = {
        s.competency_id: s
        for s in (
            await session.scalars(
                select(CompetencyScore).where(CompetencyScore.report_id == report.id)
            )
        ).all()
    }
    evidence: dict[str, list[Evidence]] = {}
    for e in (
        await session.scalars(
            select(Evidence).where(Evidence.report_id == report.id).order_by(Evidence.start_ms)
        )
    ).all():
        evidence.setdefault(e.competency_id, []).append(e)
    corrections = (
        await session.scalars(
            select(TranscriptCorrection)
            .where(TranscriptCorrection.session_id == sess.id)
            .order_by(TranscriptCorrection.created_at)
        )
    ).all()
    items = []
    for cid, comp in rubric.items():
        s = scores.get(cid)
        if s is None:
            continue
        items.append(
            {
                "competency_id": cid,
                "name_fa": comp["name_fa"],
                "name_en": comp.get("name_en", ""),
                "score": "insufficient_evidence"
                if s.insufficient_evidence or s.score is None
                else s.score,
                "rationale": s.rationale,
                "evidence": [
                    {
                        "segment_id": e.segment_id,
                        "quote": e.quote,
                        "start_ms": e.start_ms,
                        "end_ms": e.end_ms,
                        "verified": e.verified,
                    }
                    for e in evidence.get(cid, [])
                ],
            }
        )
    base.update(
        report_id=report.id,
        status=report.status,
        rubric_version=report.rubric_version,
        scoring_mode=report.scoring_mode,
        model_route=report.model_route,
        prompt_version=report.prompt_version,
        summary=report.summary,
        flags=report.flags,
        asr_quality=report.asr_quality,
        competencies=items,
        corrections=[
            {
                "segment_id": c.segment_id,
                "corrected_by": c.corrected_by,
                "reason": c.reason,
                "at": c.created_at.isoformat(),
            }
            for c in corrections
        ],
        notice="rules" if report.scoring_mode == "rules" else None,
    )
    return base


async def latest_sessions(
    session: AsyncSession, invitation_ids: Sequence[str]
) -> dict[str, Session]:
    """The newest session of each invitation of a page, in one query."""
    found = await session.scalars(
        select(Session)
        .ext(distinct_on(Session.invitation_id))
        .where(Session.invitation_id.in_(invitation_ids), Session.deleted_at.is_(None))
        .order_by(Session.invitation_id, Session.created_at.desc())
    )
    return {str(s.invitation_id): s for s in found}


async def list_sessions(
    session: AsyncSession,
    interview_id: str,
    *,
    status: str | None,
    limit: int,
    cursor: str | None,
    external_ref: str | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """The round's invitations with the state of their session, report and review."""
    from sohbat_api.pagination import paginate

    stmt = select(Invitation).where(Invitation.interview_id == interview_id)
    if external_ref:
        stmt = stmt.where(Invitation.external_ref == external_ref)
    if status == "invited":
        stmt = stmt.where(
            Invitation.status.in_(
                ("created", "sent", "opened", "in_progress", "interrupted", "paused_alt")
            )
        )
    elif status in {"completed", "reviewed"}:
        stmt = stmt.where(Invitation.status == "completed")
    rows, next_cursor = await paginate(
        session,
        stmt,
        created_at=Invitation.created_at,
        id_=Invitation.id,
        limit=limit,
        cursor=cursor,
    )
    sessions = await latest_sessions(session, [inv.id for inv in rows])
    ids = [sess.id for sess in sessions.values()]
    reports = {
        r.session_id: r
        for r in await session.scalars(
            select(Report)
            .ext(distinct_on(Report.session_id))
            .where(Report.session_id.in_(ids), Report.status != "superseded")
            .order_by(Report.session_id, Report.revision.desc(), Report.created_at.desc())
        )
    }
    reviews = {
        r.session_id: r
        for r in await session.scalars(
            select(Review)
            .ext(distinct_on(Review.session_id))
            .where(Review.session_id.in_(ids))
            .order_by(Review.session_id, Review.decided_at.desc())
        )
    }
    items = []
    for inv in rows:
        sess = sessions.get(inv.id)
        report = reports.get(sess.id) if sess else None
        review = reviews.get(sess.id) if sess else None
        if status == "reviewed" and review is None:
            continue
        items.append(
            {
                "session_id": sess.id if sess else None,
                "invitation_id": inv.id,
                "external_ref": inv.external_ref,
                "candidate_name": dec(inv.tenant_id, inv.candidate_name_enc),
                "invitation_status": inv.status,
                "status": sess.status if sess else "not_started",
                "mode": sess.mode if sess else None,
                "completed_at": sess.ended_at.isoformat() if sess and sess.ended_at else None,
                "report_status": report.status
                if report
                else ("pending" if sess and sess.status in {"completed", "partial"} else None),
                "scoring_mode": report.scoring_mode if report else None,
                "review_decision": review.decision if review else None,
            }
        )
    return items, next_cursor


async def transcript_view(session: AsyncSession, sess: Session) -> dict[str, Any]:
    segments = await sessions_service.load_segments(session, sess)
    corrections = (
        await session.scalars(
            select(TranscriptCorrection)
            .where(TranscriptCorrection.session_id == sess.id)
            .order_by(TranscriptCorrection.created_at)
        )
    ).all()
    return {
        "session_id": sess.id,
        "segments": [{k: v for k, v in s.items() if True} for s in segments],
        "corrections": [
            {
                "segment_id": c.segment_id,
                "reason": c.reason,
                "corrected_by": c.corrected_by,
                "at": c.created_at.isoformat(),
            }
            for c in corrections
        ],
    }


def _playable_recordings(sess: Session) -> Select[Recording]:
    return select(Recording).where(
        Recording.session_id == sess.id,
        Recording.tenant_id == sess.tenant_id,
        Recording.deleted_at.is_(None),
        Recording.retention_until > now(),
    )


async def playback_available(session: AsyncSession, sess: Session) -> bool:
    """A report can offer playback only while the consent and recording are current."""
    if not sess.recording_consent:
        return False
    return bool(await session.scalar(select(_playable_recordings(sess).exists())))


async def media_url(
    session: AsyncSession,
    sess: Session,
    blob: BlobStore,
    settings: Settings,
    who: Access,
    *,
    start_ms: int,
    question_id: str | None,
) -> dict[str, Any]:
    """A five-minute link that starts playing at ``start_ms``; no recording without consent."""
    if not sess.recording_consent:
        raise Problem(404, "recording-unavailable", "There is no recording to play")
    stmt = _playable_recordings(sess).order_by(Recording.start_offset_ms)
    recs = (await session.scalars(stmt)).all()
    if question_id:
        recs = [r for r in recs if r.question_id == question_id] or list(recs)
    pick = None
    for r in recs:
        if r.start_offset_ms <= start_ms:
            pick = r
    pick = pick or (recs[0] if recs else None)
    if pick is None:
        raise Problem(404, "recording-unavailable", "There is no recording to play")
    offset_s = max(0.0, (start_ms - pick.start_offset_ms) / 1000.0)
    ttl = min(settings.playback_url_seconds, int((pick.retention_until - now()).total_seconds()))
    if ttl < 1:
        raise Problem(404, "recording-unavailable", "There is no recording to play")
    url = await blob.url(pick.s3_key, seconds=ttl, start_s=offset_s)
    audit(
        session,
        who.principal,
        tenant_id=sess.tenant_id,
        action="recording.played",
        target=sess.id,
        details={"recording_id": pick.id, "start_ms": start_ms},
    )
    return {
        "url": url,
        "expires_in": ttl,
        "start_s": offset_s,
        "download": False,
    }


async def create_review(
    session: AsyncSession,
    sess: Session,
    report: Report | None,
    who: Access,
    *,
    decision: str,
    scores: dict[str, Any] | None,
    notes: str | None,
    reasons: dict[str, str] | None,
    for_candidate_request: str | None = None,
) -> Review:
    """A person accepts the scores or changes them (with a reason) and records the decision. A
    ``decline`` sends nothing to the candidate."""
    if decision not in DECISIONS:
        raise Problem(422, "validation-error", "decision must be advance, hold or decline")
    previous = await latest_review(session, sess.id)
    ai_scores: dict[str, Any] = {}
    if report is not None:
        for s in (
            await session.scalars(
                select(CompetencyScore).where(CompetencyScore.report_id == report.id)
            )
        ).all():
            ai_scores[s.competency_id] = (
                "insufficient_evidence" if s.insufficient_evidence or s.score is None else s.score
            )
    final = dict(previous.final_scores) if previous else dict(ai_scores)
    changes: list[dict[str, Any]] = []
    for cid, value in (scores or {}).items():
        before = final.get(cid, ai_scores.get(cid))
        if value != before:
            reason = (reasons or {}).get(cid, "").strip()
            if not reason:
                raise Problem(
                    422, "validation-error", "Changing a score needs a reason", competency_id=cid
                )
            changes.append({"competency_id": cid, "from": before, "to": value, "reason": reason})
            final[cid] = value
    review = Review(
        id=new_id("rev"),
        tenant_id=sess.tenant_id,
        session_id=sess.id,
        report_id=report.id if report else "",
        reviewer_id=who.user_id,
        final_scores=final,
        changes=changes,
        notes=notes,
        decision=decision,
        decided_at=now(),
        for_candidate_request=for_candidate_request,
    )
    session.add(review)
    if report is not None:
        report.status = "reviewed"
    audit(
        session,
        who.principal,
        tenant_id=sess.tenant_id,
        action="review.recorded",
        target=sess.id,
        details={"decision": decision, "changed": len(changes)},
    )
    return review


async def apply_correction(
    session: AsyncSession,
    sess: Session,
    who: Access,
    *,
    segment_id: str,
    new_text: str,
    reason: str | None,
) -> dict[str, Any]:
    """Fix a wrong piece of the transcript (history kept). If a quote came from it, that
    competency is scored again; the old report is superseded by the new one."""
    import hashlib

    seg = await session.get(TranscriptSegment, segment_id)
    if seg is None or seg.session_id != sess.id:
        raise not_found("Segment not found")
    old_plain = dec(sess.tenant_id, seg.text)
    new_text = new_text.strip()
    if not new_text or new_text == old_plain:
        raise Problem(422, "validation-error", "Give the corrected text")
    session.add(
        TranscriptCorrection(
            id=new_id("tc"),
            tenant_id=sess.tenant_id,
            session_id=sess.id,
            segment_id=seg.id,
            previous_text_hash=hashlib.sha256(old_plain.encode()).hexdigest(),
            previous_text_enc=seg.text,
            new_text_enc=enc(sess.tenant_id, new_text) or "",
            corrected_by=who.user_id,
            reason=(reason or None),
            created_at=now(),
        )
    )
    seg.text = enc(sess.tenant_id, new_text) or ""
    seg.corrected = True
    seg.flags = [f for f in seg.flags if f != "low_confidence"]
    affected: list[str] = []
    report = await latest_report(session, sess.id)
    if report is not None:
        rows = (
            await session.scalars(select(Evidence).where(Evidence.report_id == report.id))
        ).all()
        affected = sorted(
            {
                e.competency_id
                for e in rows
                if e.segment_id == seg.id or e.competency_id in _question_competencies(seg, rows)
            }
        )
    if report is None or not affected:
        # nothing quoted from this piece, but its question's competency may now have evidence
        affected = await _competency_of_question(session, sess, seg)
    for cid in affected:
        await sessions_service.enqueue_eval(session, sess, "reeval", competency_id=cid)
    audit(
        session,
        who.principal,
        tenant_id=sess.tenant_id,
        action="transcript.corrected",
        target=sess.id,
        details={"segment_id": seg.id, "competencies": affected},
    )
    return {"segment_id": seg.id, "re_evaluating": affected}


def _question_competencies(seg: TranscriptSegment, evidence: Any) -> set[str]:
    return set()


async def _competency_of_question(
    session: AsyncSession, sess: Session, seg: TranscriptSegment
) -> list[str]:
    version = await session.get(KitVersion, sess.kit_version_id)
    if version is None or seg.question_id is None:
        return []
    doc = sessions_service.kit_doc_for(sess, version)
    return [q["competency_id"] for q in doc["questions"] if q["id"] == seg.question_id]


async def compare(
    session: AsyncSession, interview: Interview, session_ids: list[str]
) -> dict[str, Any]:
    """Side by side, by competency only: no total, no ranking; warns when kit versions differ."""
    if len(session_ids) > 5 or not session_ids:
        raise Problem(422, "too-many-sessions", "Compare between one and five sessions")
    columns: list[dict[str, Any]] = []
    hashes: set[str] = set()
    competencies: dict[str, dict[str, str]] = {}
    for sid in session_ids:
        sess = await session.get(Session, sid)
        if sess is None or sess.interview_id != interview.id or sess.deleted_at is not None:
            raise not_found("Session not found")
        version = await session.get(KitVersion, sess.kit_version_id)
        if version:
            hashes.add(version.content_hash)
            for c in version.rubric_json:
                competencies.setdefault(
                    c["id"], {"name_fa": c["name_fa"], "name_en": c.get("name_en", "")}
                )
        report = await latest_report(session, sess.id)
        review = await latest_review(session, sess.id)
        view = await report_view(session, sess, report) if report else None
        ai = {c["competency_id"]: c["score"] for c in (view or {}).get("competencies", [])}
        inv = await session.get(Invitation, sess.invitation_id) if sess.invitation_id else None
        columns.append(
            {
                "session_id": sess.id,
                "external_ref": sess.external_ref,
                "candidate_name": dec(sess.tenant_id, inv.candidate_name_enc) if inv else "",
                "kit_hash": version.content_hash[:19] if version else None,
                "scores": ai,
                "final_scores": review.final_scores if review else None,
                "decision": review.decision if review else None,
                "mode": sess.mode,
            }
        )
    return {
        "competencies": [{"id": k, **v} for k, v in competencies.items()],
        "sessions": columns,
        "warnings": ["kit_versions_differ"] if len(hashes) > 1 else [],
    }


def _cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in {"=", "+", "-", "@", "\t", "\r"} else text


async def export_csv(session: AsyncSession, interview: Interview) -> bytes:
    """Status, competency scores and the human decision per session; no transcript, no contact."""
    version = await session.get(KitVersion, interview.kit_version_id)
    comps = version.rubric_json if version else []
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "session_id",
            "external_ref",
            "candidate_name",
            "status",
            "mode",
            "completed_at",
            *[c.get("name_en") or c["name_fa"] for c in comps],
            "decision",
            "reviewed_by",
        ]
    )
    page: str | None = None
    while True:
        items, page = await list_sessions(
            session, interview.id, status=None, limit=100, cursor=page
        )
        for item in items:
            row_scores: dict[str, Any] = {}
            decision = reviewer = None
            if item["session_id"]:
                sess = await session.get(Session, item["session_id"])
                report = await latest_report(session, sess.id) if sess else None
                review = await latest_review(session, item["session_id"])
                if review is not None:
                    row_scores = dict(review.final_scores)
                    decision, reviewer = review.decision, review.reviewer_id
                elif report is not None and sess is not None:
                    row_scores = {
                        c["competency_id"]: c["score"]
                        for c in (await report_view(session, sess, report))["competencies"]
                    }
            writer.writerow(
                [
                    _cell(item["session_id"]),
                    _cell(item["external_ref"]),
                    _cell(item["candidate_name"]),
                    _cell(item["status"]),
                    _cell(item["mode"]),
                    _cell(item["completed_at"]),
                    *[_cell(row_scores.get(c["id"], "")) for c in comps],
                    _cell(decision),
                    _cell(reviewer),
                ]
            )
        if page is None:
            break
    return ("﻿" + out.getvalue()).encode("utf-8")


async def count_unreviewed(
    session: AsyncSession, tenant_id: str, older_than_hours: int
) -> list[str]:
    """Session ids with a ready report no human has reviewed after ``older_than_hours``."""
    from datetime import timedelta

    cutoff = now() - timedelta(hours=older_than_hours)
    reviewed = select(Review.session_id)
    rows = (
        await session.scalars(
            select(Report.session_id).where(
                Report.tenant_id == tenant_id,
                Report.status == "ready",
                Report.created_at < cutoff,
                Report.session_id.not_in(reviewed),
            )
        )
    ).all()
    return list(rows)


def _unused() -> Any:  # pragma: no cover
    return func
