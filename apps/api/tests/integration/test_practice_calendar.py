"""Personal progress and edits use the same calendar and saved revision after reload."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from support import key, ok

from sohbat_api import clock
from sohbat_api.api.v1 import practice
from sohbat_api.db import tenant_session
from sohbat_api.models.practice import PracticeFeedback, PracticePlan

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_progress_groups_by_local_session_day_and_does_not_move_on_reload(
    app: Any, client: AsyncClient, as_user: Any
) -> None:
    user = "usr_sina"
    as_user(user, org=None)
    midnight = datetime(2026, 11, 1, 20, 30, tzinfo=UTC)
    async with tenant_session(app.state.sessionmaker, user) as db:
        # UTC midnight falls inside the same local practice day. Older feedback
        # without a session timestamp still has an immutable creation time.
        for index, (offset, score) in enumerate([(-1, 1), (0, 4), (220, 2), (None, 3)]):
            db.add(
                PracticeFeedback(
                    id=f"pf_day_{index}",
                    tenant_id=user,
                    user_id=user,
                    session_id=f"ses_day_{index}",
                    question_id="q1",
                    competency_key="service",
                    score=score,
                    session_at=midnight + timedelta(minutes=offset) if offset is not None else None,
                    created_at=midnight + timedelta(days=1),
                )
            )
    clock.freeze(midnight + timedelta(days=5))
    path = "/v1/practice/progress"
    progress = await ok(await client.get(path))
    item = progress["competencies"][0]
    assert item["points"] == [
        {"date": "2026-11-01", "score": 1},
        {"date": "2026-11-02", "score": 3},
        {"date": "2026-11-03", "score": 3},
    ]
    assert (item["first"], item["latest"]) == (1, 3)
    clock.travel(timedelta(days=2))
    assert await ok(await client.get(path)) == progress


async def test_two_calendar_edits_from_one_revision_cannot_overwrite_each_other(
    client: AsyncClient, as_user: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    as_user("usr_sina", org=None)
    clock.freeze(datetime(2026, 11, 1, 8, tzinfo=UTC))
    base = "/v1/practice/plans"
    created = await client.post(base, json={"interview_date": "2026-11-10"}, headers=key())
    plan = await ok(created, 201)
    path = f"{base}/{plan['id']}"
    headers = {"If-Match": created.headers["etag"]}
    read = practice._plan
    ready = asyncio.Barrier(2)

    async def simultaneous_read(*args: Any, **kwargs: Any) -> PracticePlan:
        row = await read(*args, **kwargs)
        await asyncio.wait_for(ready.wait(), timeout=5)
        return row

    with monkeypatch.context() as patch:
        patch.setattr(practice, "_plan", simultaneous_read)
        results = await asyncio.gather(
            client.patch(path, json={"interview_date": "2026-11-14"}, headers=headers),
            client.patch(path, json={"interview_date": "2026-11-16"}, headers=headers),
        )
    assert sorted(result.status_code for result in results) == [200, 412]
    saved = next(result for result in results if result.status_code == 200)
    current = await ok(await client.get(path))
    assert current == saved.json()
    assert current["version"] == plan["version"] + 1
    assert current["days"][-1]["date"] in {"2026-11-13", "2026-11-15"}
