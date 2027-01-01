"""Personal schedules in Tehran, with a real database and captured notifications."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from support import key, ok

from sohbat_api import clock
from sohbat_api.db import system_session
from sohbat_api.jobs.tasks import Runtime, remind_plans
from sohbat_api.models.practice import PracticePlan
from sohbat_api.platform.fake import FakePlatform
from sohbat_api.platform.models import Notification
from sohbat_common.bus import MemoryBus

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
PLANS = "/v1/practice/plans"


async def test_editing_a_plan_uses_the_tehran_day_and_invalid_input_keeps_the_schedule(
    client: AsyncClient, as_user: Any
) -> None:
    as_user("usr_sina", org=None)
    clock.freeze(datetime(2026, 11, 1, 20, 35, tzinfo=UTC))  # 00:05 the following day
    base = {"interview_date": "2026-11-10", "reminder_time": "17:15"}
    invalid: list[dict[str, Any]] = [
        {"interview_date": "2026-11-02"},
        {"reminder_time": "24:00"},
        {"reminder_time": "18:60"},
        {"free_weekdays": [0, 7]},
    ]
    for change in invalid:
        response = await client.post(PLANS, json={**base, **change}, headers=key())
        assert response.status_code == 422, change
    plan = await ok(await client.post(PLANS, json=base, headers=key()), 201)
    assert plan["days"][0]["date"] == "2026-11-02"
    url = f"{PLANS}/{plan['id']}"
    headers = {"If-Match": (await client.get(url)).headers["etag"]}
    for change in [*invalid, {"interview_date": None}]:
        assert (await client.patch(url, headers=headers, json=change)).status_code == 422
    assert await ok(await client.get(url)) == plan
    moved = await ok(await client.patch(url, headers=headers, json={"reminder_time": "18:00"}))
    assert moved["days"][0]["date"] == "2026-11-02"
    assert moved["reminder_time"] == "18:00"
    assert (await client.patch(url, headers=headers, json=base)).status_code == 412
    assert (await ok(await client.get(PLANS)))["items"] == [moved]
    as_user("usr_sara", org=None)
    assert (await client.delete(url)).status_code == 404
    as_user("usr_sina", org=None)
    assert (await client.delete(url)).status_code == 204
    assert not (await ok(await client.get(PLANS)))["items"]


async def test_one_bad_legacy_reminder_does_not_block_other_people_or_repeat_delivery(
    app: Any, client: AsyncClient, as_user: Any, bus: MemoryBus, platform: FakePlatform
) -> None:
    rt = Runtime(app.state.sessionmaker, platform, bus, app.state.blob, app.state.settings)
    base = {"interview_date": "2026-11-06", "reminder_time": "10:00"}
    as_user("usr_sara", org=None)
    old = await ok(await client.post(PLANS, json=base, headers=key()), 201)
    async with system_session(rt.sessionmaker) as db:
        legacy = await db.get(PracticePlan, old["id"])
        assert legacy is not None
        legacy.reminder_time = "09:90"
    as_user("usr_sina", org=None)
    plan = await ok(await client.post(PLANS, json=base, headers=key()), 201)
    path = f"{PLANS}/{plan['id']}"
    stale = (await client.get(path)).headers["etag"]
    idle = {"reminded": 0, "paused": 0, "closed": 0}
    for day in (1, 2, 3):
        clock.freeze(datetime(2026, 11, day, 6, 29, tzinfo=UTC))
        assert await remind_plans(rt) == idle
        clock.travel(timedelta(minutes=1))
        result = await remind_plans(rt)
        assert result == {**idle, ("paused" if day == 3 else "reminded"): 1}
        assert await remind_plans(rt) == idle
    assert [n.template for n in platform.notifications] == [
        "sohbat.plan_reminder",
        "sohbat.plan_reminder",
        "sohbat.plan_continue",
    ]
    assert all(n.recipient.user_id == "usr_sina" for n in platform.notifications)
    current = await client.get(path)
    assert (await ok(current))["status"] == "paused"
    edit = {"status": "active"}
    conflict = await client.patch(path, json=edit, headers={"If-Match": stale})
    assert conflict.status_code == 412
    changed = await client.patch(path, json=edit, headers={"If-Match": current.headers["etag"]})
    assert (await ok(changed))["status"] == "active"
    assert await remind_plans(rt) == idle
    clock.freeze(datetime(2026, 11, 7, 7, 0, tzinfo=UTC))
    assert await remind_plans(rt) == {**idle, "closed": 2}
    assert await remind_plans(rt) == idle
    assert (await ok(await client.get(path)))["status"] == "closed"
    assert [n.template for n in platform.notifications].count("sohbat.plan_followup") == 2


async def test_rejected_practice_notifications_do_not_count_as_unanswered(
    app: Any,
    client: AsyncClient,
    as_user: Any,
    bus: MemoryBus,
    platform: FakePlatform,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rt = Runtime(app.state.sessionmaker, platform, bus, app.state.blob, app.state.settings)
    as_user("usr_sina", org=None)
    body = {"interview_date": "2026-11-06", "reminder_time": "10:00"}
    plan = await ok(await client.post(PLANS, json=body, headers=key()), 201)
    idle = {"reminded": 0, "paused": 0, "closed": 0}
    attempted: list[Notification] = []

    async def unavailable(notification: Notification) -> str:
        attempted.append(notification)
        raise RuntimeError("temporary delivery outage")

    for day in (1, 2, 3):
        clock.freeze(datetime(2026, 11, day, 6, 30, tzinfo=UTC))
        with monkeypatch.context() as patch:
            patch.setattr(platform, "notify", unavailable)
            assert await remind_plans(rt) == idle
        async with system_session(rt.sessionmaker) as db:
            stored = await db.get(PracticePlan, plan["id"])
            assert stored is not None
            assert stored.status == "active"
            assert stored.unanswered_reminders == day - 1
            assert stored.last_reminded_on != clock.now().date()
        clock.travel(timedelta(minutes=15))
        result = await remind_plans(rt)
        assert result == {**idle, ("paused" if day == 3 else "reminded"): 1}
        assert attempted[-1].idempotency_key == platform.notifications[-1].idempotency_key
        assert await remind_plans(rt) == idle
    assert [n.template for n in platform.notifications] == [
        "sohbat.plan_reminder",
        "sohbat.plan_reminder",
        "sohbat.plan_continue",
    ]

    clock.freeze(datetime(2026, 11, 7, 0, tzinfo=UTC))
    assert await remind_plans(rt) == {**idle, "closed": 1}
    assert len(platform.notifications) == 3  # closed at night, wait for daylight
    clock.travel(timedelta(hours=6))
    with monkeypatch.context() as patch:
        patch.setattr(platform, "notify", unavailable)
        assert await remind_plans(rt) == idle
    assert attempted[-1].template == "sohbat.plan_followup"
    clock.travel(timedelta(minutes=15))
    assert await remind_plans(rt) == idle
    assert await remind_plans(rt) == idle
    assert [n.template for n in platform.notifications].count("sohbat.plan_followup") == 1
    async with system_session(rt.sessionmaker) as db:
        stored = await db.get(PracticePlan, plan["id"])
        assert stored is not None
        assert stored.status == "closed"
        assert stored.followup_sent
        assert stored.version == plan["version"] + 2
