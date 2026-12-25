"""Persist an evaluator's claim before returning work, even across worker restarts."""

import asyncio
from datetime import timedelta
from typing import Any

import anyio
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from support import AsgiApi

from sohbat_api import clock
from sohbat_api.db import system_session
from sohbat_api.jobs.tasks import Runtime, requeue_stale_evaluations
from sohbat_api.models.org import EvaluationJob
from sohbat_api.models.sessions import Session
from sohbat_api.platform.fake import FakePlatform
from sohbat_common.ai import AiUnavailable
from sohbat_common.bus import MemoryBus
from sohbat_conductor import worker as conductor
from sohbat_conductor.session import SessionRunner
from sohbat_conductor.settings import Settings as ConductorSettings
from sohbat_evaluator import worker

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def rt(app: FastAPI, platform: FakePlatform, bus: MemoryBus) -> Runtime:
    return Runtime(app.state.sessionmaker, platform, bus, app.state.blob, app.state.settings)


async def add_job(rt: Runtime, *, include_session: bool = False) -> None:
    async with system_session(rt.sessionmaker) as db:
        if include_session:
            db.add(
                Session(
                    id="ses_queue",
                    type="practice",
                    tenant_id="usr_sina",
                    user_id="usr_sina",
                    kit_version_id="kv_queue",
                    status="completed",
                )
            )
        db.add(
            EvaluationJob(
                id="job_queue",
                tenant_id="usr_sina",
                session_id="ses_queue",
                kind="practice_feedback",
                next_attempt_at=clock.now(),
            )
        )


async def saved(rt: Runtime) -> EvaluationJob:
    async with system_session(rt.sessionmaker) as db:
        row = await db.get(EvaluationJob, "job_queue")
        assert row is not None
        return row


async def run(rt: Runtime, job: EvaluationJob) -> str:
    return await worker.run_job(job, rt.sessionmaker, rt.platform, None, rt.settings)


async def test_one_worker_claims_and_an_old_attempt_cannot_finish_new_work(rt: Runtime) -> None:
    await add_job(rt)
    jobs = await asyncio.gather(worker.claim(rt.sessionmaker), worker.claim(rt.sessionmaker))
    [first] = [job for job in jobs if job is not None]
    row = await saved(rt)
    assert (row.status, row.locked_at, row.attempts) == ("running", clock.now(), 1)
    assert await worker.claim(rt.sessionmaker) is None
    clock.travel(timedelta(minutes=15))
    assert await requeue_stale_evaluations(rt) == {"requeued": 0}
    clock.travel(timedelta(seconds=1))
    assert await requeue_stale_evaluations(rt) == {"requeued": 1}
    assert (await saved(rt)).locked_at is None
    second = await worker.claim(rt.sessionmaker)
    assert second is not None
    assert second.attempts == 2
    assert await run(rt, first) == "stale"
    row = await saved(rt)
    assert row.status == "running"
    assert row.locked_at == second.locked_at
    # The session was deleted. The second worker can retire its job exactly once.
    assert await run(rt, second) == "done"
    assert await run(rt, second) == "stale"
    assert (await saved(rt)).finished_at == clock.now()


async def test_model_outage_backs_off_and_stops_at_the_attempt_limit(
    rt: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    await add_job(rt, include_session=True)
    attempts = 0

    async def unavailable(*args: Any) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise AiUnavailable
        raise TimeoutError

    monkeypatch.setattr(worker, "build_feedback", unavailable)
    for attempt in range(1, worker.MAX_ATTEMPTS + 1):
        job = await worker.claim(rt.sessionmaker)
        assert job is not None
        assert job.attempts == attempt
        result = await run(rt, job)
        row = await saved(rt)
        assert row.locked_at is None
        assert row.attempts == attempt
        assert await worker.claim(rt.sessionmaker) is None
        if attempt == worker.MAX_ATTEMPTS:
            assert row.status == result == "dead"
        else:
            assert result == "retry"
            assert row.status == "queued"
            assert row.next_attempt_at == clock.now() + worker.backoff(attempt)
            clock.travel(worker.backoff(attempt))
    assert attempts == worker.MAX_ATTEMPTS


async def test_sweep_skips_an_evaluation_still_in_progress(
    rt: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    await add_job(rt, include_session=True)
    job = await worker.claim(rt.sessionmaker)
    assert job is not None

    async def computing(*args: Any) -> None:
        clock.travel(timedelta(minutes=16))
        with anyio.fail_after(3):
            assert await requeue_stale_evaluations(rt) == {"requeued": 0}
            assert await worker.claim(rt.sessionmaker) is None

    monkeypatch.setattr(worker, "build_feedback", computing)
    assert await run(rt, job) == "done"
    assert (await saved(rt)).status == "done"


async def test_two_evaluators_remove_a_deleted_session_from_the_queue(
    rt: Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    await add_job(rt)
    stop = anyio.Event()
    original = worker.run_job

    async def observe(*args: Any) -> str:
        result = await original(*args)
        if result == "done":
            stop.set()
        return result

    monkeypatch.setattr(worker, "run_job", observe)
    with anyio.fail_after(5):
        async with anyio.create_task_group() as group:
            group.start_soon(worker.serve, rt.sessionmaker, rt.platform, None, rt.settings, stop)
            await stop.wait()
    async with system_session(rt.sessionmaker) as db:
        assert (await db.scalars(select(EvaluationJob.attempts))).all() == [1]


async def test_conductor_does_not_overbook_a_worker_when_rooms_are_already_waiting(
    bus: MemoryBus, anonymous: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    stop, entered, release = anyio.Event(), anyio.Event(), anyio.Event()
    settings = ConductorSettings(ai_enabled=False, probe_selector="rules", max_sessions=1)
    active = seen = peak = 0

    async def interview(self: Any) -> str:
        nonlocal active, seen, peak
        active += 1
        seen += 1
        peak = max(peak, active)
        entered.set()
        try:
            await release.wait()
            return "completed"
        finally:
            active -= 1
            if seen == 3 and not active:
                stop.set()

    monkeypatch.setattr(SessionRunner, "run", interview)
    for ident in ("one", "two", "three"):
        await bus.enqueue(ident)
    with anyio.fail_after(5):
        task = asyncio.create_task(
            conductor.run_worker(settings, api=AsgiApi(anonymous), bus=bus, ai=None, stop=stop)
        )
        try:
            await entered.wait()
            await anyio.lowlevel.checkpoint()
            assert await bus.depth() == 2
        finally:
            release.set()
            await task
    assert peak == 1
    assert seen == 3
