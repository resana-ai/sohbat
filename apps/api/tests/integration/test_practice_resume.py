"""A preview belongs to its applicant and is consumed by one accepted practice only."""

import asyncio
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import func, select
from support import key, ok

from sohbat_api import clock
from sohbat_api.db import system_session
from sohbat_api.models.practice import UserSettings
from sohbat_api.models.sessions import Session
from sohbat_api.platform.fake import FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
IMPORTS = "/v1/practice/job-imports"
START = "/v1/practice/sessions"
AD = {
    "language": "en",
    "text": "Lead customer support training for an international shipping team. Work with warehouse leads on delivery timelines.",
}
TEMPLATE = {"template_id": "tpl_customer_support", "language": "en", "mode": "text"}


async def preview(client: AsyncClient) -> dict[str, Any]:
    return dict(await ok(await client.post(IMPORTS, json=AD, headers=key()), 201))


async def usage(app: FastAPI) -> tuple[int, float]:
    async with system_session(app.state.sessionmaker) as db:
        sessions = await db.scalar(
            select(func.count(Session.id)).where(Session.user_id == "usr_sina")
        )
        account = await db.get(UserSettings, "usr_sina")
        return int(sessions or 0), account.practice_quota_used if account else 0


@pytest.mark.parametrize(("language", "prefix"), [("fa", "/r/"), ("en", "/en/r/")])
async def test_selected_language_reaches_a_new_practice_room(
    client: AsyncClient, as_user: Any, language: str, prefix: str
) -> None:
    as_user("usr_sina", org=None)
    body = {**TEMPLATE, "language": language}
    started = await ok(await client.post(START, json=body, headers=key()), 201)
    assert urlsplit(started["room_url"]).path.startswith(prefix)
    detail = await ok(await client.get(START + "/" + started["session_id"]))
    assert detail["language"] == language


async def test_unaccepted_preview_stays_with_its_owner(
    client: AsyncClient, as_user: Any, app: FastAPI
) -> None:
    as_user("usr_sina", org=None)
    doc = await preview(client)
    path = IMPORTS + "/" + doc["id"]
    body = {"job_import_id": doc["id"]}
    as_user("usr_sara", org=None)
    assert (await client.get(path)).status_code == 404
    assert (await client.post(START, headers=key(), json=body)).status_code == 404
    as_user("usr_sina", org=None)
    assert (
        await client.post(
            START,
            headers=key(),
            json={**body, "removed_question_ids": [q["id"] for q in doc["questions"]]},
        )
    ).status_code == 422
    assert (await ok(await client.get(path)))["questions"] == doc["questions"]
    for _ in range(3):
        await ok(await client.post(START, headers=key(), json=TEMPLATE), 201)
    assert (await client.post(START, headers=key(), json=body)).status_code == 402
    assert (await ok(await client.get(path)))["questions"] == doc["questions"]
    assert await usage(app) == (3, 3.0)


async def test_concurrent_practice_sessions_use_only_available_starts(
    client: AsyncClient, as_user: Any, app: FastAPI
) -> None:
    as_user("usr_sina", org=None)
    for _ in range(2):
        await ok(await client.post(START, json=TEMPLATE, headers=key()), 201)
    results = await asyncio.gather(
        *(client.post(START, json=TEMPLATE, headers=key()) for _ in range(4))
    )
    assert sorted(r.status_code for r in results) == [201, 402, 402, 402]
    assert await usage(app) == (3, 3.0)
    clock.travel(timedelta(days=31))
    new_month = await ok(await client.post(START, json=TEMPLATE, headers=key()), 201)
    assert new_month["quota"]["practice_remaining"] == 2
    assert await usage(app) == (4, 1.0)


async def test_one_preview_in_two_tabs_and_idempotent_question_retry(
    client: AsyncClient, as_user: Any, app: FastAPI
) -> None:
    as_user("usr_sina", org=None)
    doc = await preview(client)
    headers = [key(), key()]
    body = {"job_import_id": doc["id"]}
    results = await asyncio.gather(*(client.post(START, headers=h, json=body) for h in headers))
    assert sorted(r.status_code for r in results) == [201, 404]
    assert await usage(app) == (1, 1.0)
    winner = next(i for i, r in enumerate(results) if r.status_code == 201)
    repeated = await ok(await client.post(START, headers=headers[winner], json=body), 201)
    assert repeated["session_id"] == results[winner].json()["session_id"]
    assert (await client.get(IMPORTS + "/" + doc["id"])).status_code == 404
    retry = START + "/" + repeated["session_id"] + "/retry"
    attempt = {"question_id": doc["questions"][0]["id"], "mode": "text"}
    assert (
        await client.post(retry, headers=key(), json={"question_id": "absent"})
    ).status_code == 404
    as_user("usr_sara", org=None)
    assert (await client.post(retry, headers=key(), json=attempt)).status_code == 404
    as_user("usr_sina", org=None)
    replay_key = key()
    one = await ok(await client.post(retry, headers=replay_key, json=attempt), 201)
    replay = await ok(await client.post(retry, headers=replay_key, json=attempt), 201)
    assert replay["session_id"] == one["session_id"]
    assert urlsplit(repeated["room_url"]).path.startswith("/en/r/")
    assert urlsplit(one["room_url"]).path.startswith("/en/r/")
    assert replay["room_url"] == one["room_url"]
    assert one["questions"] == 1
    assert await usage(app) == (2, 1.2)


async def test_model_adapter_keeps_the_source_private_and_uses_rules_if_incomplete(
    client: AsyncClient, as_user: Any, platform: FakePlatform
) -> None:
    as_user("usr_sina", org=None)
    answer = {
        "competencies": [{"key": "support", "name_en": "Support", "name_fa": "پشتیبانی"}],
        "questions": [
            {
                "competency_key": "support",
                "text_en": f"How would you handle delay number {n}?",
                "text_fa": f"با تأخیر شماره {n} چه می‌کنید؟",
                "probes": [{"text_en": "What did you measure?"}],
            }
            for n in range(6)
        ],
    }
    platform.ai_handlers["practice.job_template.v1"] = lambda _: answer
    data = {
        "language": "en",
        "text": AD["text"] + " Contact jane@example.test for more information.",
    }
    imported = await ok(await client.post(IMPORTS, json=data, headers=key()), 201)
    assert imported["source"] == "model"
    assert "jane@example.test" not in str(platform.ai_calls)
    assert imported["questions"][0]["text_en"].startswith("How would you handle")
    platform.ai_handlers["practice.job_template.v1"] = lambda _: {
        **answer,
        "questions": [{"competency_key": "unknown"}],
    }
    fallback = await preview(client)
    assert fallback["source"] == "rules"
    assert fallback["notice"] == "rules"
    assert fallback["questions"]
