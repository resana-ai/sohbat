"""Exercise the actual worker entry points and persisted time windows with private data."""

from datetime import timedelta
from typing import Any

import anyio
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from support import published_round

from sohbat_api import clock
from sohbat_api.db import system_session
from sohbat_api.jobs import runtime, scheduler, tasks
from sohbat_api.models.kits import Kit, KitVersion
from sohbat_api.models.org import OrgSettings
from sohbat_api.models.reports import Report
from sohbat_api.models.sessions import Recording, Session
from sohbat_api.platform.fake import FakePlatform
from sohbat_common.bus import MemoryBus

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def rt(app: FastAPI, platform: FakePlatform, bus: MemoryBus) -> tasks.Runtime:
    return tasks.Runtime(app.state.sessionmaker, platform, bus, app.state.blob, app.state.settings)


def practice(name: str, **extra: Any) -> Session:
    return Session(
        id=name,
        user_id="usr_sina",
        tenant_id="usr_sina",
        type="practice",
        kit_version_id="kv_practice",
        **extra,
    )


async def test_connection_loss_and_recovery_are_session_specific(rt: tasks.Runtime) -> None:
    early = clock.now() - timedelta(seconds=rt.settings.heartbeat_ttl_seconds + 1)
    async with system_session(rt.sessionmaker) as db:
        db.add_all(
            [
                practice("ses_fresh", status="live", updated_at=clock.now()),
                practice("ses_upload", status="live", updated_at=early, mode="async"),
                practice("ses_active", status="live", updated_at=early),
                practice("ses_room", status="reconnecting", updated_at=early),
                practice("ses_left", status="live", updated_at=early),
            ]
        )
    await rt.bus.heartbeat("ses_active", "conductor")
    await rt.bus.heartbeat("ses_room", "room")
    assert await tasks.close_orphans(rt) == {"interrupted": 1, "requeued": 1}
    token = await rt.bus.claim("new-conductor")
    assert token is not None
    assert token.partition("|")[0] == "ses_room"
    await rt.bus.ack(token)
    assert await rt.bus.depth() == 0
    await rt.bus.heartbeat("ses_room", "conductor")
    assert await tasks.close_orphans(rt) == {"interrupted": 0, "requeued": 0}
    [(_, update)] = await rt.bus.read("ses_left", "out")
    assert update == {"type": "status", "status": "interrupted"}
    async with system_session(rt.sessionmaker) as db:
        for name in ("ses_active", "ses_upload", "ses_fresh"):
            instance = await db.get(Session, name)
            assert instance is not None
            assert instance.status == "live"


async def test_audio_retention_is_measured_from_feedback_and_respects_opt_in(
    rt: tasks.Runtime,
) -> None:
    today = clock.now()
    async with system_session(rt.sessionmaker) as db:
        for suffix, age, days in (
            ("recent", 23, 0),
            ("overdue", 25, 0),
            ("longer", 25, 30),
            ("pending", 0, 0),
        ):
            name = "ses_" + suffix
            ready = today - timedelta(hours=age) if age else None
            db.add(
                practice(
                    name,
                    status="completed",
                    feedback_ready_at=ready,
                    keep_audio_until=today + timedelta(days=days) if days else None,
                    job_text_enc="placeholder",
                )
            )
            db.add(
                Recording(
                    id="rec_" + suffix,
                    tenant_id="usr_sina",
                    session_id=name,
                    kind="practice",
                    s3_key=name,
                    retention_until=today + timedelta(days=30),
                )
            )
            await rt.blob.put(name, b"private", "audio/ogg")
    assert await tasks.delete_practice_audio(rt) == {"deleted": 1, "ads": 3}
    assert not await rt.blob.exists("ses_overdue")
    for suffix in ("recent", "pending", "longer"):
        assert await rt.blob.exists("ses_" + suffix)
    assert await tasks.delete_practice_audio(rt) == {"deleted": 0, "ads": 0}
    clock.travel(timedelta(hours=2))
    assert await tasks.delete_practice_audio(rt) == {"deleted": 1, "ads": 0}
    assert not await rt.blob.exists("ses_recent")
    clock.travel(timedelta(days=30))
    assert await tasks.delete_practice_audio(rt) == {"deleted": 1, "ads": 0}
    assert not await rt.blob.exists("ses_longer")
    assert await rt.blob.exists("ses_pending")


async def test_review_notice_and_organisation_retention_use_their_own_deadlines(
    rt: tasks.Runtime, platform: FakePlatform
) -> None:
    created = clock.now() - timedelta(days=3)
    async with system_session(rt.sessionmaker) as db:
        for org, days in (("org_test", 10), ("org_other", 2)):
            db.add(
                OrgSettings(
                    tenant_id=org,
                    report_retention_days=days,
                    new_report_notice=org == "org_test",
                    review_reminder_hours=48,
                )
            )
            db.add(
                Session(
                    id="ses_" + org,
                    type="ai_interview",
                    tenant_id=org,
                    kit_version_id="kv_shared",
                    status="evaluated",
                    ended_at=created,
                )
            )
            db.add(
                Report(
                    id="rep_" + org,
                    session_id="ses_" + org,
                    tenant_id=org,
                    rubric_version="one",
                    status="ready",
                    created_at=created,
                )
            )
            db.add(
                Recording(
                    id="rec_" + org,
                    tenant_id=org,
                    session_id="ses_" + org,
                    s3_key=org,
                    retention_until=created + timedelta(days=1),
                )
            )
            await rt.blob.put(org, b"private", "audio/ogg")
    assert await tasks.remind_reviews(rt) == {"notified": 3}
    assert {n.recipient.user_id for n in platform.notifications} == {
        "usr_admin",
        "usr_recruiter",
        "usr_manager",
    }
    assert all(
        n.org_id == "org_test" and n.template == "sohbat.review_reminder"
        for n in platform.notifications
    )
    assert await tasks.apply_retention(rt) == {
        "recordings": 2,
        "reports": 1,
        "requests": 0,
        "deletions": 0,
    }
    async with system_session(rt.sessionmaker) as db:
        assert await db.get(Report, "rep_org_test") is not None
        assert await db.get(Report, "rep_org_other") is None
        assert not await rt.blob.exists("org_test")
        assert not await rt.blob.exists("org_other")
    assert not any((await tasks.apply_retention(rt)).values())
    clock.travel(timedelta(days=8))
    assert (await tasks.apply_retention(rt))["reports"] == 1
    assert await tasks.remind_reviews(rt) == {"notified": 0}


async def test_prebuild_without_speech_still_publishes_and_job_cli_uses_real_database(
    rt: tasks.Runtime, client: AsyncClient
) -> None:
    current = await published_round(client)
    async with system_session(rt.sessionmaker) as db:
        kit = await db.get(Kit, current["kit_id"])
        revision = await db.get(KitVersion, current["kit_version_id"])
        assert kit is not None
        assert revision is not None
        kit.status = "publishing"
        revision.audio_status = "pending"
    assert rt.settings.platform_mode == "fake"
    assert await runtime.run_task("prebuild_audio") == {"built": 0}
    async with system_session(rt.sessionmaker) as db:
        kit = await db.get(Kit, current["kit_id"])
        revision = await db.get(KitVersion, current["kit_version_id"])
        assert kit is not None
        assert revision is not None
        assert revision.audio_status == "not_required"
        assert kit.status == "published"
    with pytest.raises(SystemExit, match="prebuild_audio"):
        runtime.main(["unknown"])
    assert await tasks.prebuild_audio(rt) == {"built": 0}


async def test_one_transient_failure_does_not_disable_the_next_sweep(
    rt: tasks.Runtime, monkeypatch: pytest.MonkeyPatch
) -> None:
    attempts = 0
    stop = anyio.Event()

    async def run(current: tasks.Runtime) -> dict[str, Any]:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise TimeoutError("temporary")
        result = await tasks.requeue_stale_evaluations(current)
        stop.set()
        return result

    monkeypatch.setitem(tasks.TASKS, "requeue_stale_evaluations", (0, run))
    with anyio.fail_after(6):
        await scheduler.loop(rt, "requeue_stale_evaluations", 0, stop)
    assert attempts == 2
