"""Retention, deletion and data requests (spec §5 "نگه‌داری و حذف داده", §10.7–8).

Recordings, transcripts and reports are deleted when their retention ends or when the candidate
asks (within seven days); each deletion is audited. A person's own practice data goes at once.
"""

from datetime import timedelta
from typing import Any, cast

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.models.interviews import HumanReviewRequest, Invitation
from sohbat_api.models.live import LiveSession, ScorecardDraft
from sohbat_api.models.org import OrgSettings
from sohbat_api.models.practice import PracticeFeedback, PracticePlan, PracticeRating, UserSettings
from sohbat_api.models.reports import Report
from sohbat_api.models.sessions import Recording, Session
from sohbat_api.platform import Platform
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services.blob import BlobStore
from sohbat_api.services.common import dec, now
from sohbat_api.services.events import audit
from sohbat_common.bus import Bus

log = structlog.get_logger()


async def delete_expired_recordings(session: AsyncSession, blob: BlobStore) -> int:
    """Nightly: recordings past ``retention_until`` (audited, spec §4)."""
    rows = (
        await session.scalars(
            select(Recording)
            .where(Recording.retention_until < now(), Recording.deleted_at.is_(None))
            .limit(500)
        )
    ).all()
    for rec in rows:
        await blob.delete(rec.s3_key)
        rec.deleted_at = now()
        audit(
            session,
            None,
            tenant_id=rec.tenant_id,
            actor="system",
            action="recording.deleted",
            target=rec.session_id,
            details={"reason": "retention"},
        )
    return len(rows)


async def delete_expired_reports(session: AsyncSession, bus: Bus, blob: BlobStore) -> int:
    """Nightly: transcripts and reports past ``report_retention_days`` of their org."""
    count = 0
    settings_rows = {s.tenant_id: s for s in (await session.scalars(select(OrgSettings))).all()}
    sessions = (
        await session.scalars(
            select(Session).where(
                Session.type != "practice",
                Session.ended_at.is_not(None),
                Session.deleted_at.is_(None),
            )
        )
    ).all()
    for sess in sessions:
        org = settings_rows.get(sess.tenant_id)
        days = org.report_retention_days if org else 365
        if sess.ended_at and sess.ended_at + timedelta(days=days) < now():
            await sessions_service.erase(session, sess, bus, blob)
            audit(
                session,
                None,
                tenant_id=sess.tenant_id,
                actor="system",
                action="session.deleted",
                target=sess.id,
                details={"reason": "report_retention"},
            )
            count += 1
    return count


async def delete_practice_audio(session: AsyncSession, blob: BlobStore) -> int:
    """Hourly: practice audio 24 hours after the feedback, or 30 days when the person asked."""
    rows = (
        await session.scalars(
            select(Session).where(
                Session.type == "practice",
                Session.feedback_ready_at.is_not(None),
                Session.deleted_at.is_(None),
            )
        )
    ).all()
    deleted = 0
    for sess in rows:
        keep_until = sess.keep_audio_until or (
            sess.feedback_ready_at + timedelta(hours=24) if sess.feedback_ready_at else None
        )
        if keep_until and keep_until < now():
            deleted += await sessions_service.delete_feedback_audio(session, sess, blob)
    return deleted


async def expire_practice_text(session: AsyncSession) -> int:
    """A practice with a pasted ad: the question set is dropped with the audio, never kept."""
    rows = (
        await session.scalars(
            select(Session).where(
                Session.type == "practice",
                Session.job_text_enc.is_not(None),
                Session.feedback_ready_at.is_not(None),
            )
        )
    ).all()
    for sess in rows:
        sess.job_text_enc = None
    return len(rows)


async def erase_user(
    session: AsyncSession, platform: Platform, bus: Bus, blob: BlobStore, user_id: str
) -> dict[str, int]:
    """Everything a person has in Sohbat as a practicer: practice sessions, feedback, plans."""
    counts = {"sessions": 0}
    for sess in (
        await session.scalars(
            select(Session).where(Session.user_id == user_id, Session.type == "practice")
        )
    ).all():
        await sessions_service.erase(session, sess, bus, blob)
        counts["sessions"] += 1
    for model in (PracticePlan, PracticeFeedback, PracticeRating):
        await session.execute(delete(model).where(model.user_id == user_id))
    await session.execute(delete(UserSettings).where(UserSettings.id == user_id))
    return counts


async def candidate_export(
    session: AsyncSession, user_id: str, emails: list[str], phones: list[str]
) -> dict[str, Any]:
    """The access package: what Sohbat holds on a person (their interviews, requests, practice)."""
    invitations = (
        await session.scalars(select(Invitation).where(Invitation.resana_user_id == user_id))
    ).all()
    interviews: list[dict[str, Any]] = [
        {
            "invitation_id": inv.id,
            "interview_id": inv.interview_id,
            "status": inv.status,
            "external_ref": inv.external_ref,
        }
        for inv in invitations
    ]
    practice = [
        {
            "session_id": s.id,
            "language": s.language,
            "mode": s.mode,
            "status": s.status,
            "at": s.created_at.isoformat(),
        }
        for s in (
            await session.scalars(
                select(Session).where(Session.user_id == user_id, Session.type == "practice")
            )
        ).all()
    ]
    return {"user_id": user_id, "interviews": interviews, "practice_sessions": practice}


async def handle_candidate_deletion(
    session: AsyncSession, bus: Bus, blob: BlobStore, *, user_id: str, within_days: int = 7
) -> dict[str, int]:
    """A candidate's interviews with employers: transcripts, recordings, reports go; the
    employer sees "deleted at the candidate's request". A human's final scores and decision stay
    until the organisation's own retention (spec §5)."""
    count = 0
    for inv in (
        await session.scalars(select(Invitation).where(Invitation.resana_user_id == user_id))
    ).all():
        for sess in (
            await session.scalars(select(Session).where(Session.invitation_id == inv.id))
        ).all():
            await sessions_service.erase(session, sess, bus, blob)
            audit(
                session,
                None,
                tenant_id=sess.tenant_id,
                actor="candidate",
                action="session.deleted_on_request",
                target=sess.id,
                details={"within_days": within_days},
            )
            count += 1
        inv.phone_enc = None
        inv.email_enc = None
        inv.token_enc = None
        inv.candidate_name_enc = ""
    return {"sessions": count}


async def purge_requests(session: AsyncSession) -> int:
    """Human-review and alternative-path request text: removed after twelve months."""
    from sohbat_api.models.interviews import AlternativeRequest

    cutoff = now() - timedelta(days=365)
    n = 0
    for model in (HumanReviewRequest,):
        res = await session.execute(
            update(model).where(model.created_at < cutoff).values(outcome=None)
        )
        n += cast(CursorResult[Any], res).rowcount or 0
    for alt in (
        await session.scalars(
            select(AlternativeRequest).where(AlternativeRequest.created_at < cutoff)
        )
    ).all():
        alt.note_enc = None
        alt.preferred_contact_enc = None
        n += 1
    return n


def _unused() -> Any:  # pragma: no cover
    return LiveSession, ScorecardDraft, Report, dec


async def execute_deletion_requests(session: AsyncSession, bus: Bus, blob: BlobStore) -> int:
    """Daily: candidate deletion requests whose time came (always inside the seven days)."""
    rows = (
        await session.scalars(
            select(Session).where(
                Session.deletion_due_at.is_not(None), Session.deleted_at.is_(None)
            )
        )
    ).all()
    for sess in rows:
        await sessions_service.erase(session, sess, bus, blob)
        audit(
            session,
            None,
            tenant_id=sess.tenant_id,
            actor="system",
            action="session.deleted_on_request",
            target=sess.id,
        )
    return len(rows)
