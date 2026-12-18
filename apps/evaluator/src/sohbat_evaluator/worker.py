"""The evaluator's work queue: sessions that ended, waiting for a report, practice feedback or a
scorecard draft. A job is taken with ``FOR UPDATE SKIP LOCKED``, retried with backoff, and after
five tries parked as ``dead`` with an alert (spec §4 "تلاش دوباره‌ی ارزیابی")."""

import time
from datetime import timedelta

import anyio
import structlog
from prometheus_client import Counter, Gauge, Histogram
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api import clock
from sohbat_api.db import SessionMaker, system_session, tenant_session
from sohbat_api.models.org import EvaluationJob
from sohbat_api.models.sessions import Session
from sohbat_api.platform import Platform
from sohbat_api.services import metering
from sohbat_api.settings import Settings
from sohbat_common.ai import AiUnavailable, CoreAi
from sohbat_evaluator.copilot import build_scorecard
from sohbat_evaluator.practice import build_feedback
from sohbat_evaluator.report import build_report

log = structlog.get_logger()
JOBS = Counter(
    "sohbat_evaluator_jobs_total", "Evaluation jobs by kind and result", ["kind", "result"]
)
QUEUE = Gauge("sohbat_evaluator_queue_depth", "Jobs waiting", ["status"])
SECONDS = Histogram(
    "sohbat_evaluator_job_seconds",
    "Time to produce a report or feedback",
    ["kind"],
    buckets=(1, 5, 15, 60, 180, 600, 1800),
)
MAX_ATTEMPTS = 5


def backoff(attempts: int) -> timedelta:
    return timedelta(minutes=min(10 * attempts, 60))


async def claim(sessionmaker: SessionMaker) -> EvaluationJob | None:
    async with system_session(sessionmaker) as session:
        job = await session.scalar(
            select(EvaluationJob)
            .where(EvaluationJob.status == "queued", EvaluationJob.next_attempt_at <= clock.now())
            .order_by(EvaluationJob.next_attempt_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            return None
        job.status, job.locked_at, job.attempts = "running", clock.now(), job.attempts + 1
        await session.flush()
        session.expunge(job)
        return job


async def _claimed(session: AsyncSession, job: EvaluationJob) -> EvaluationJob | None:
    """Lock only the attempt this worker claimed. An expired claim cannot publish."""
    return await session.scalar(
        select(EvaluationJob)
        .where(
            EvaluationJob.id == job.id,
            EvaluationJob.tenant_id == job.tenant_id,
            EvaluationJob.status == "running",
            EvaluationJob.locked_at == job.locked_at,
            EvaluationJob.attempts == job.attempts,
        )
        .with_for_update()
    )


async def run_job(
    job: EvaluationJob,
    sessionmaker: SessionMaker,
    platform: Platform,
    ai: CoreAi | None,
    settings: Settings,
) -> str:
    """Commit the result and completion together, or leave superseded work untouched."""
    started = time.perf_counter()
    try:
        async with tenant_session(sessionmaker, job.tenant_id) as session:
            row = await _claimed(session, job)
            if row is None:
                return "stale"
            sess = await session.get(Session, job.session_id)
            if sess is not None and sess.deleted_at is None:
                if job.kind == "report":
                    await build_report(session, platform, ai, settings, sess)
                elif job.kind == "reeval":
                    await build_report(
                        session, platform, ai, settings, sess, only_competency=job.competency_id
                    )
                elif job.kind == "practice_feedback":
                    await build_feedback(session, platform, ai, settings, sess)
                elif job.kind == "scorecard":
                    await build_scorecard(session, platform, ai, settings, sess)
            row.status, row.finished_at = "done", clock.now()
            row.locked_at, row.error = None, None
    except AiUnavailable:
        # the organisation chose "queue" instead of rules: the report waits until a model answers
        return await _retry(sessionmaker, job, "no model available (queue mode)")
    except Exception as exc:
        log.exception("evaluation_failed", job=job.id, kind=job.kind)
        return await _retry(sessionmaker, job, f"{type(exc).__name__}: {exc}"[:500])
    SECONDS.labels(job.kind).observe(time.perf_counter() - started)
    JOBS.labels(job.kind, "done").inc()
    return "done"


async def _retry(sessionmaker: SessionMaker, job: EvaluationJob, error: str) -> str:
    async with tenant_session(sessionmaker, job.tenant_id) as session:
        row = await _claimed(session, job)
        if row is None:
            return "stale"
        row.locked_at = None
        if row.attempts >= MAX_ATTEMPTS:
            row.status, row.error = "dead", error
            log.error(
                "evaluation_dead", job=job.id, kind=job.kind, session=job.session_id, error=error
            )
            outcome = "dead"
        else:
            row.status, row.error, row.next_attempt_at = (
                "queued",
                error,
                clock.now() + backoff(row.attempts),
            )
            outcome = "retry"
    JOBS.labels(job.kind, outcome).inc()
    return outcome


async def drain(
    sessionmaker: SessionMaker,
    platform: Platform,
    ai: CoreAi | None,
    settings: Settings,
    *,
    limit: int = 100,
) -> int:
    """Process due jobs until none is due (tests and the one-shot job)."""
    done = 0
    for _ in range(limit):
        job = await claim(sessionmaker)
        if job is None:
            break
        await run_job(job, sessionmaker, platform, ai, settings)
        done += 1
    return done


async def report_usage_pending(sessionmaker: SessionMaker, platform: Platform) -> dict[str, int]:
    async with system_session(sessionmaker) as session:
        return await metering.report_pending(session, platform)


async def serve(
    sessionmaker: SessionMaker,
    platform: Platform,
    ai: CoreAi | None,
    settings: Settings,
    stop: anyio.Event,
    *,
    concurrency: int = 2,
) -> None:
    last_usage = 0.0

    async def one() -> None:
        while not stop.is_set():
            job = await claim(sessionmaker)
            if job is None:
                with anyio.move_on_after(2.0):
                    await stop.wait()
                continue
            await run_job(job, sessionmaker, platform, ai, settings)

    async def depth() -> None:
        while not stop.is_set():
            async with system_session(sessionmaker) as session:
                rows = (
                    await session.execute(
                        select(EvaluationJob.status, func.count()).group_by(EvaluationJob.status)
                    )
                ).all()
            counts = {r[0]: r[1] for r in rows}
            for status in ("queued", "running", "dead", "failed"):
                QUEUE.labels(status).set(counts.get(status, 0))
            if time.monotonic() - last_usage > 60:  # completed interviews → billing, once each
                await report_usage_pending(sessionmaker, platform)
            with anyio.move_on_after(15):
                await stop.wait()

    async with anyio.create_task_group() as tg:
        for _ in range(concurrency):
            tg.start_soon(one)
        tg.start_soon(depth)
        await stop.wait()
        tg.cancel_scope.cancel()


_ = update
