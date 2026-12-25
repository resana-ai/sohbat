"""A job seeker practises end to end: template, room, the interviewer (in-process), feedback."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from support import ANSWERS, Candidate, conductor, key, ok, validate_event

from sohbat_api.db import system_session
from sohbat_api.models.platform import OutboxEvent
from sohbat_api.platform.fake import FakePlatform
from sohbat_common.bus import MemoryBus
from sohbat_common.cloudevents import loads
from sohbat_evaluator.worker import drain

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_templates_are_public_and_filterable(anonymous: AsyncClient) -> None:
    all_templates = await ok(await anonymous.get("/v1/practice/templates"))
    assert len(all_templates["items"]) == 12
    english = await ok(await anonymous.get("/v1/practice/templates", params={"language": "en"}))
    assert english["items"], "the role templates exist in English"
    first = all_templates["items"][0]["id"]
    detail = await ok(await anonymous.get(f"/v1/practice/templates/{first}"))
    assert detail["competencies"]


async def start_practice(client: AsyncClient, **extra: object) -> dict:
    body = {
        "template_id": "tpl_customer_support",
        "language": "en",
        "mode": "text",
        "duration_min": 10,
        **extra,
    }
    return await ok(await client.post("/v1/practice/sessions", json=body, headers=key()), 201)


async def practise(anonymous: AsyncClient, bus: MemoryBus, started: dict) -> Candidate:
    token = started["room_url"].rsplit("/", 1)[1]
    candidate = Candidate(anonymous, token)
    view = await candidate.open()
    assert "AI" in view["disclosure"]["en"]
    assert (await candidate.consent()).status_code == 200
    await candidate.join()
    async with conductor(anonymous, bus, candidate.session_id):
        first = await candidate.until("question")
        assert any(e.get("role") == "disclosure" for e in first), "the AI says what it is first"
        for number in range(12):
            assert (await candidate.answer(ANSWERS[number % len(ANSWERS)])).status_code == 202
            got = await candidate.events(wait=3)
            if any(e.get("type") == "end" or e.get("role") == "closing" for e in got):
                break
        else:
            await candidate.end()
    return candidate


async def test_full_practice_session_with_feedback(
    client: AsyncClient,
    anonymous: AsyncClient,
    as_user,
    bus: MemoryBus,
    platform: FakePlatform,
    app,
) -> None:
    as_user("usr_sina", org=None)
    started = await start_practice(client)
    assert started["quota"]["practice_remaining"] == 2
    candidate = await practise(anonymous, bus, started)

    await drain(app.state.sessionmaker, platform, None, app.state.settings)
    feedback = await ok(await client.get(f"/v1/practice/sessions/{candidate.session_id}/feedback"))
    assert feedback["status"] == "ready"
    assert feedback["source"] == "rules"
    assert feedback["items"], "one entry per answered question"
    for item in feedback["items"]:
        assert item["quotes"]
        assert all(q["verified"] for q in item["quotes"]), "every quote is verified"
        assert item["star"]["words"] > 0
        if item["better_answer"]:
            assert "As a result, As a result" not in item["better_answer"]
    assert any(n.template == "sohbat.feedback_ready" for n in platform.notifications)
    async with system_session(app.state.sessionmaker) as db:
        published = [
            loads(r.payload)
            for r in (await db.scalars(select(OutboxEvent))).all()
            if r.topic.startswith("sohbat.")
        ]
    done = [e for e in published if e["type"] == "sohbat.practice.completed"]
    assert len(done) == 1
    validate_event(done[0])
    assert "quote" not in str(done[0])
    assert "score" not in str(done[0])


async def test_the_person_can_rate_keep_and_delete_their_practice(
    client: AsyncClient,
    anonymous: AsyncClient,
    as_user,
    bus: MemoryBus,
    platform: FakePlatform,
    app,
) -> None:
    as_user("usr_sina", org=None)
    candidate = await practise(anonymous, bus, await start_practice(client))
    await drain(app.state.sessionmaker, platform, None, app.state.settings)
    sid = candidate.session_id
    rated = await client.post(
        f"/v1/practice/sessions/{sid}/feedback-rating",
        json={"rating": 5, "reason": "clear"},
        headers=key(),
    )
    assert rated.status_code in {200, 201, 204}
    assert (
        await client.post(
            f"/v1/practice/sessions/{sid}/feedback-rating", json={"rating": 9}, headers=key()
        )
    ).status_code == 422
    kept = await client.post(f"/v1/practice/sessions/{sid}/keep-audio", headers=key())
    assert kept.status_code in {200, 204}
    history = await ok(await client.get("/v1/practice/sessions"))
    assert [i["id"] if "id" in i else i["session_id"] for i in history["items"]] == [sid]
    deleted = await client.delete(f"/v1/practice/sessions/{sid}")
    assert deleted.status_code == 204
    assert (await client.get(f"/v1/practice/sessions/{sid}")).status_code == 404
    other = await client.get(f"/v1/practice/sessions/{sid}/feedback")
    assert other.status_code == 404


async def test_one_person_cannot_read_another_one_s_practice(
    client: AsyncClient,
    anonymous: AsyncClient,
    as_user,
    bus: MemoryBus,
    platform: FakePlatform,
    app,
) -> None:
    as_user("usr_sina", org=None)
    candidate = await practise(anonymous, bus, await start_practice(client))
    await drain(app.state.sessionmaker, platform, None, app.state.settings)
    as_user("usr_sara", org=None)
    assert (
        await client.get(f"/v1/practice/sessions/{candidate.session_id}/feedback")
    ).status_code == 404
    assert (await client.get(f"/v1/practice/sessions/{candidate.session_id}")).status_code == 404
    assert (await ok(await client.get("/v1/practice/sessions")))["items"] == []


async def test_the_free_plan_allows_three_practice_sessions_a_month(
    client: AsyncClient, as_user
) -> None:
    as_user("usr_sina", org=None)
    for remaining in (2, 1, 0):
        assert (await start_practice(client))["quota"]["practice_remaining"] == remaining
    refused = await client.post(
        "/v1/practice/sessions",
        json={
            "template_id": "tpl_customer_support",
            "language": "en",
            "mode": "text",
            "duration_min": 10,
        },
        headers=key(),
    )
    assert refused.status_code == 402
    assert refused.json()["type"].endswith("/problems/quota-exceeded")


async def test_a_pasted_job_ad_makes_questions_the_person_can_see_and_remove(
    client: AsyncClient, as_user
) -> None:
    as_user("usr_sina", org=None)
    ad = (
        "We are hiring a backend engineer. You will design REST APIs, work with PostgreSQL, "
        "review code and mentor juniors. We value ownership, clear written communication and "
        "calm incident handling. Experience with Python and queues is a plus."
    )
    imported = await ok(
        await client.post(
            "/v1/practice/job-imports", json={"text": ad, "language": "en"}, headers=key()
        ),
        201,
    )
    questions = imported.get("questions") or imported.get("preview", {}).get("questions")
    assert questions
    assert len(questions) >= 3
    first_id = questions[0]["id"]
    assert (await client.get(f"/v1/practice/job-imports/{imported['id']}")).status_code == 200
    started = await ok(
        await client.post(
            "/v1/practice/sessions",
            json={
                "job_import_id": imported["id"],
                "removed_question_ids": [first_id],
                "language": "en",
                "mode": "text",
                "duration_min": 10,
            },
            headers=key(),
        ),
        201,
    )
    assert started["questions"] == len(questions) - 1
    gone = await client.get(f"/v1/practice/job-imports/{imported['id']}")
    assert gone.status_code == 404, "the pasted ad is kept only for that one session"


async def test_a_plan_is_made_moved_and_closed_and_progress_is_the_person_s_own(
    client: AsyncClient, as_user
) -> None:
    as_user("usr_sina", org=None)
    plan = await ok(
        await client.post(
            "/v1/practice/plans",
            json={
                "interview_date": "2026-11-10",
                "daily_minutes": 15,
                "free_weekdays": [0, 1, 2, 3, 4, 5, 6],
                "template_id": "tpl_customer_support",
                "channel": "email",
                "reminder_time": "18:00",
            },
            headers=key(),
        ),
        201,
    )
    assert plan["days"]
    assert sum(1 for d in plan["days"]) <= 10
    etag = (await client.get(f"/v1/practice/plans/{plan['id']}")).headers.get("etag")
    moved = await client.patch(
        f"/v1/practice/plans/{plan['id']}",
        json={"interview_date": "2026-11-20"},
        headers={"If-Match": etag} if etag else {},
    )
    assert moved.status_code == 200, moved.text
    assert len(moved.json()["days"]) >= len(plan["days"])
    progress = await ok(await client.get("/v1/practice/progress"))
    assert progress == {"sessions": 0, "competencies": []}, "nothing is practised yet"
    as_user("usr_sara", org=None)
    assert (await client.get(f"/v1/practice/plans/{plan['id']}")).status_code == 404


async def test_two_finishers_at_once_publish_one_event(
    client: AsyncClient, anonymous: AsyncClient, as_user, bus: MemoryBus, app
) -> None:
    """The room's end call and the conductor's complete call race; the second waits and changes nothing."""
    import asyncio

    from sohbat_api.models.sessions import Session
    from sohbat_api.services import sessions as sessions_service

    as_user("usr_sina", org=None)
    started = await start_practice(client)
    candidate = Candidate(anonymous, started["room_url"].rsplit("/", 1)[1])
    await candidate.open()
    await candidate.consent()
    await candidate.join()
    session_id = candidate.session_id

    first_in = asyncio.Event()
    release = asyncio.Event()
    results: list[bool] = []

    async def finisher(wait_for_release: bool) -> None:
        async with system_session(app.state.sessionmaker) as db:
            sess = await db.get(Session, session_id)
            assert sess is not None
            changed = await sessions_service.finalize(db, sess, bus, completion="partial")
            results.append(changed)
            if wait_for_release:
                first_in.set()
                await release.wait()  # the first transaction stays open (uncommitted) meanwhile

    first = asyncio.create_task(finisher(True))
    await first_in.wait()
    second = asyncio.create_task(finisher(False))
    await asyncio.sleep(0.4)  # the second one is blocked on the row lock
    assert not second.done()
    release.set()
    await asyncio.gather(first, second)

    assert sorted(results) == [False, True]
    async with system_session(app.state.sessionmaker) as db:
        rows = (
            await db.scalars(select(OutboxEvent).where(OutboxEvent.topic == "sohbat.practice"))
        ).all()
    assert len(rows) == 1
