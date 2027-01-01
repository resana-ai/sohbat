"""The scheduled and background jobs (spec §4 "کارهای پس‌زمینه و زمان‌بندی‌شده").

Each task is a function ``(Runtime) -> dict`` that does one pass and says what it did; Kubernetes
CronJobs run one by name (``python -m sohbat_api.jobs <name>``) and the dev scheduler runs them on
their interval. Every task is idempotent: running it twice does nothing the second time.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import and_, func, or_, select

from sohbat_api import clock
from sohbat_api.db import SessionMaker, system_session
from sohbat_api.domain.plan import reminder_clock
from sohbat_api.domain.quiet_hours import defer_invitation, in_quiet_hours
from sohbat_api.models.interviews import Interview, Invitation
from sohbat_api.models.kits import Kit, KitVersion
from sohbat_api.models.org import EvaluationJob, OrgSettings
from sohbat_api.models.practice import PracticePlan
from sohbat_api.models.sessions import Session
from sohbat_api.platform import Platform
from sohbat_api.platform.models import Notification, Recipient
from sohbat_api.services import invites, metering, privacy, reports
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services.blob import BlobStore
from sohbat_api.services.events import audit
from sohbat_api.settings import Settings
from sohbat_common.bus import Bus
from sohbat_common.jalali import TEHRAN, format_jalali

log = structlog.get_logger()


@dataclass
class Runtime:
    sessionmaker: SessionMaker
    platform: Platform
    bus: Bus
    blob: BlobStore
    settings: Settings


type Task = Callable[[Runtime], Awaitable[dict[str, Any]]]


async def expire_invitations(rt: Runtime) -> dict[str, Any]:
    """Hourly: an invitation not started by its deadline expires (and the event goes out)."""
    async with system_session(rt.sessionmaker) as session:
        return {"expired": await invites.expire_due(session)}


INVITATION_SWEEP_SECONDS = 15 * 60


async def send_invitations(rt: Runtime) -> dict[str, Any]:
    """Every 15 minutes: invitations that waited for quiet hours to end are sent now."""
    async with system_session(rt.sessionmaker) as session:
        return {"sent": await invites.deliver_pending(session, rt.platform, rt.settings)}


async def remind_invitations(rt: Runtime) -> dict[str, Any]:
    """Every 15 minutes: 24 hours before the deadline (and again 3 hours before), outside quiet
    hours, at most two reminders in all (spec §3)."""
    sent = 0
    async with system_session(rt.sessionmaker) as session:
        rows = (
            await session.scalars(
                select(Invitation)
                .where(
                    # The first delivery and reminder workers run independently. Never send a
                    # reminder before a delayed invitation or in the same sweep as its delivery.
                    Invitation.status.in_(("sent", "opened", "interrupted")),
                    Invitation.last_sent_at
                    <= clock.now() - timedelta(seconds=INVITATION_SWEEP_SECONDS),
                    Invitation.reminders_sent < 2,
                    Invitation.channel != "link",
                    Invitation.expires_at > clock.now(),
                    Invitation.expires_at < clock.now() + timedelta(hours=24),
                )
                .with_for_update(skip_locked=True)
            )
        ).all()
        for inv in rows:
            remaining = inv.expires_at - clock.now()
            due = inv.reminders_sent == 0 or remaining <= timedelta(hours=3)
            org = await session.get(OrgSettings, inv.tenant_id)
            if not due or defer_invitation(clock.now(), org.quiet_hours if org else None):
                continue
            interview = await session.get(Interview, inv.interview_id)
            if interview is not None and await invites.remind(
                session, rt.platform, rt.settings, inv, interview
            ):
                sent += 1
    return {"reminded": sent}


async def remind_plans(rt: Runtime) -> dict[str, Any]:
    """Every 15 minutes: today's practice at the hour each person chose, outside quiet hours; three
    unanswered reminders pause the plan with one "shall we continue?" message; after the interview
    day the plan closes and "how did it go?" is asked."""
    stats = {"reminded": 0, "paused": 0, "closed": 0}
    local_now = clock.now().astimezone(TEHRAN)
    today = local_now.date()
    # Interview dates are stored as UTC midnights. Retry a failed follow-up only
    # on the day after the interview, without reopening a completed plan.
    yesterday = datetime.combine(today - timedelta(days=1), datetime.min.time(), UTC)
    async with system_session(rt.sessionmaker) as session:
        plans = (
            await session.scalars(
                select(PracticePlan).where(
                    or_(
                        PracticePlan.status.in_(("active", "paused")),
                        and_(
                            PracticePlan.status == "closed",
                            PracticePlan.interview_date == yesterday,
                            PracticePlan.followup_sent.is_(False),
                        ),
                    )
                )
            )
        ).all()
        for plan in plans:
            link = f"{str(rt.settings.web_url).rstrip('/')}/practice/plan"
            if plan.interview_date.date() < today:
                if plan.status != "closed":
                    plan.status = "closed"
                    plan.version += 1
                    stats["closed"] += 1
                if not plan.followup_sent and not in_quiet_hours(local_now):
                    plan.followup_sent = await _notify(
                        rt,
                        plan,
                        "sohbat.plan_followup",
                        "مصاحبه چطور بود؟",
                        "اگر دوست داری تجربه‌ات را بنویس یا یک تمرین جدید شروع کن.",
                        link,
                    )
                continue
            if plan.status != "active" or plan.last_reminded_on == today:
                continue
            reminder = reminder_clock(plan.reminder_time)
            if reminder is None:
                continue
            slot = local_now.replace(
                hour=reminder.hour, minute=reminder.minute, second=0, microsecond=0
            )
            # Allow one more 15-minute sweep after a rejected notification.
            if not slot <= local_now < slot + timedelta(minutes=30):
                continue
            if in_quiet_hours(clock.now()):
                continue
            day = next(
                (d for d in plan.days if d["date"] == today.isoformat() and not d.get("done")), None
            )
            if day is None:
                continue
            practiced = await session.scalar(
                select(func.count())
                .select_from(Session)
                .where(
                    Session.user_id == plan.user_id,
                    Session.type == "practice",
                    Session.created_at > clock.now() - timedelta(hours=26),
                )
            )
            unanswered = 0 if practiced else plan.unanswered_reminders + 1
            if unanswered >= 3:
                sent = await _notify(
                    rt,
                    plan,
                    "sohbat.plan_continue",
                    "ادامه بدهیم؟",
                    "چند روز تمرین نکردی؛ برنامه متوقف شد. هر وقت خواستی ادامه بده.",
                    link,
                )
            else:
                sent = await _notify(
                    rt,
                    plan,
                    "sohbat.plan_reminder",
                    "تمرین امروز",
                    f"امروز {day['minutes']} دقیقه تمرین داری.",
                    link,
                )
            if not sent:
                continue
            plan.unanswered_reminders = unanswered
            plan.last_reminded_on = today
            if unanswered >= 3:
                plan.status = "paused"
                plan.version += 1
                stats["paused"] += 1
            else:
                stats["reminded"] += 1
    return stats


async def _notify(
    rt: Runtime, plan: PracticePlan, template: str, title: str, message: str, link: str
) -> bool:
    channel = (
        plan.channel if plan.channel in {"email", "sms", "telegram", "bale", "push"} else "email"
    )
    try:
        receipt = await rt.platform.notify(
            Notification(
                recipient=Recipient(user_id=plan.user_id),
                template=template,
                data={"title": title, "message": message, "link": link},
                channels=["in_app", channel],
                respect_quiet_hours=True,
                idempotency_key=f"sohbat:{template}:{plan.id}:{clock.now().date().isoformat()}",
            )
        )
    except Exception as exc:
        log.warning("plan_notification_failed", error=type(exc).__name__)
        return False
    return bool(receipt)


async def close_orphans(rt: Runtime) -> dict[str, Any]:
    """Every 5 minutes: a live session whose room and interviewer are both silent for more than 120
    seconds is interrupted (the candidate gets a resume link); a session whose room is still here
    but whose conductor vanished goes back to the waiting queue."""
    interrupted = requeued = 0
    async with system_session(rt.sessionmaker) as session:
        rows = (
            await session.scalars(
                select(Session).where(
                    Session.status.in_(("live", "reconnecting")),
                    Session.type != "live",
                    Session.mode != "async",
                )
            )
        ).all()
        for sess in rows:
            if sess.updated_at and clock.now() - sess.updated_at < timedelta(
                seconds=rt.settings.heartbeat_ttl_seconds
            ):
                continue
            room, conductor = (
                await rt.bus.alive(sess.id, "room"),
                await rt.bus.alive(sess.id, "conductor"),
            )
            if not room and not conductor:
                if await sessions_service.set_open_status(session, sess, "interrupted", rt.bus):
                    interrupted += 1
            elif room and not conductor:
                await rt.bus.enqueue(sess.id)
                requeued += 1
    return {"interrupted": interrupted, "requeued": requeued}


async def delete_practice_audio(rt: Runtime) -> dict[str, Any]:
    """Hourly: practice audio goes 24 hours after its feedback (30 days if the person asked)."""
    async with system_session(rt.sessionmaker) as session:
        return {
            "deleted": await privacy.delete_practice_audio(session, rt.blob),
            "ads": await privacy.expire_practice_text(session),
        }


async def apply_retention(rt: Runtime) -> dict[str, Any]:
    """Nightly: recordings, transcripts and reports past their organisation's retention, and the
    candidates' deletion requests; each deletion is audited (spec §4)."""
    async with system_session(rt.sessionmaker) as session:
        return {
            "recordings": await privacy.delete_expired_recordings(session, rt.blob),
            "reports": await privacy.delete_expired_reports(session, rt.bus, rt.blob),
            "requests": await privacy.purge_requests(session),
            "deletions": await privacy.execute_deletion_requests(session, rt.bus, rt.blob),
        }


async def reconcile_usage(rt: Runtime) -> dict[str, Any]:
    """Nightly: every completed interview reported to billing exactly once (idempotent keys)."""
    async with system_session(rt.sessionmaker) as session:
        return await metering.report_pending(session, rt.platform, limit=1000)


async def remind_reviews(rt: Runtime) -> dict[str, Any]:
    """Daily: reports nobody reviewed for longer than the organisation's ``review_reminder_hours``."""
    sent = 0
    async with system_session(rt.sessionmaker) as session:
        orgs = (await session.scalars(select(OrgSettings))).all()
        for org in orgs:
            pending = await reports.count_unreviewed(
                session, org.tenant_id, org.review_reminder_hours
            )
            if not pending or not org.new_report_notice:
                continue
            try:
                members = [
                    m
                    for m in await rt.platform.org_members(org.tenant_id)
                    if m.role in {"owner", "admin", "recruiter", "hiring_manager"}
                ]
            except Exception as exc:
                log.warning("review_reminder_members_failed", error=type(exc).__name__)
                continue
            for member in members[:20]:
                await rt.platform.notify(
                    Notification(
                        recipient=Recipient(user_id=member.user_id),
                        template="sohbat.review_reminder",
                        data={
                            "title": "گزارش‌های بررسی‌نشده",
                            "message": f"{len(pending)} گزارش بیش از {org.review_reminder_hours} ساعت منتظر بررسی است.",
                            "link": f"{str(rt.settings.web_url).rstrip('/')}/org/interviews",
                        },
                        channels=["email"],
                        org_id=org.tenant_id,
                        idempotency_key=f"sohbat:reviewreminder:{org.tenant_id}:{member.user_id}:{clock.now().date().isoformat()}",
                    )
                )
                sent += 1
            audit(
                session,
                None,
                tenant_id=org.tenant_id,
                actor="system",
                action="review.reminder",
                target=org.tenant_id,
                details={"pending": len(pending)},
            )
    return {"notified": sent}


async def prebuild_audio(rt: Runtime) -> dict[str, Any]:
    """After a kit is published: the audio of every question and probe is built once through Core's
    speech endpoints and cached, so the voice loop needs no live synthesis for them. With speech not
    available (today) nothing is built and publishing completes at once (the room uses the
    browser's own voice, marked as such)."""
    from sohbat_common.speech import SpeechUnavailable

    built = 0
    async with system_session(rt.sessionmaker) as session:
        versions = (
            await session.scalars(select(KitVersion).where(KitVersion.audio_status == "pending"))
        ).all()
        for version in versions:
            keys: dict[str, str] = {}
            try:
                for q in version.questions_json:
                    for lang, text in (("fa", q["text_fa"]), ("en", q.get("text_en") or "")):
                        if not text:
                            continue
                        audio = await rt.platform.speech.synthesize(text, language=lang)
                        key = f"{version.tenant_id}/kitaudio/{version.id}/{q['id']}.{lang}.ogg"
                        await rt.blob.put(key, audio.data, audio.content_type)
                        keys[f"{q['id']}.{lang}"] = key
                version.probe_audio_keys, version.audio_status = keys, "ready"
                built += 1
            except SpeechUnavailable:
                version.audio_status = "not_required"
            kit = await session.get(Kit, version.kit_id)
            if kit is not None and kit.status == "publishing":
                kit.status = "published"
    return {"built": built}


async def requeue_stale_evaluations(rt: Runtime) -> dict[str, Any]:
    """Every 10 minutes: a job left ``running`` by a crashed worker goes back to the queue."""
    async with system_session(rt.sessionmaker) as session:
        stale = (
            await session.scalars(
                select(EvaluationJob)
                .where(
                    EvaluationJob.status == "running",
                    EvaluationJob.locked_at < clock.now() - timedelta(minutes=15),
                )
                .with_for_update(skip_locked=True)
            )
        ).all()
        for job in stale:
            job.status, job.next_attempt_at = "queued", clock.now()
            job.locked_at = None
        return {"requeued": len(stale)}


TASKS: dict[str, tuple[int, Task]] = {
    "expire_invitations": (3600, expire_invitations),
    "send_invitations": (INVITATION_SWEEP_SECONDS, send_invitations),
    "remind_invitations": (INVITATION_SWEEP_SECONDS, remind_invitations),
    "remind_plans": (900, remind_plans),
    "close_orphans": (300, close_orphans),
    "delete_practice_audio": (3600, delete_practice_audio),
    "apply_retention": (86400, apply_retention),
    "reconcile_usage": (86400, reconcile_usage),
    "remind_reviews": (86400, remind_reviews),
    "prebuild_audio": (60, prebuild_audio),
    "requeue_stale_evaluations": (600, requeue_stale_evaluations),
}

_ = format_jalali
