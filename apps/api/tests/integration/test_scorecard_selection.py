"""Selecting an interview kit means choosing one immutable published scorecard."""

from datetime import timedelta

import pytest
from httpx import AsyncClient
from support import key, ok, published_round

from sohbat_api import clock
from sohbat_api.db import system_session
from sohbat_api.models.kits import Kit, KitVersion
from sohbat_api.models.sessions import Session

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_scorecard_search_crosses_pages_without_exposing_questions(
    client: AsyncClient, app
) -> None:
    target = await published_round(client, title="Evening shift")
    async with system_session(app.state.sessionmaker) as session:
        for n in range(56):
            tenant = "org_test" if n < 55 else "org_other"
            kid, vid = f"kit_other_{n}", f"kv_other_{n}"
            session.add(
                Kit(
                    id=kid,
                    tenant_id=tenant,
                    role="engineering",
                    title=f"Engineering {n}",
                    current_version_id=vid,
                    status="published",
                )
            )
            session.add(
                KitVersion(
                    id=vid,
                    tenant_id=tenant,
                    kit_id=kid,
                    title=f"Engineering {n}",
                    language="en",
                    version=2,
                    content_hash=f"hash-{n}",
                    questions_json=[{"secret": "private"}],
                    rubric_json=[],
                    published_at=clock.now() + timedelta(minutes=1),
                )
            )
    path = "/v1/kit-versions"
    first = await ok(await client.get(path, params={"limit": 50}))
    assert first["total"] == 56
    assert len(first["items"]) == 50
    assert target["kit_version_id"] not in str(first)
    assert "private" not in str(first)
    assert "rubric" not in str(first)
    second = await ok(await client.get(path, params={"cursor": first["next_cursor"]}))
    assert second["items"][-1]["id"] == target["kit_version_id"]
    for q in ("customer support", "پشتيباني", "Evening"):
        page = await ok(await client.get(path, params={"q": q, "version": 1}))
        assert page["total"] == 1
        assert page["items"][0]["kit_id"] == target["kit_id"]
        assert page["items"][0]["role_en"] == "Customer Support Specialist"
    assert (await client.get(path, params={"version": 0})).status_code == 422


async def test_new_round_rejects_stale_selection_and_existing_schedules_stay_pinned(
    client: AsyncClient,
) -> None:
    original = await published_round(client)
    path = "/v1/kits/" + original["kit_id"]
    stale = {"kit_id": original["kit_id"], "kit_version_id": original["kit_version_id"]}
    live = await ok(
        await client.post(
            "/v1/live-sessions",
            json={
                **stale,
                "source": "in_person",
                "scheduled_at": (clock.now() + timedelta(days=3)).isoformat(),
            },
            headers=key(),
        ),
        201,
    )
    await ok(await client.post(path + "/reopen", headers=key()))
    reopened = await client.get(path)
    doc = reopened.json()["doc"]
    doc["questions"][0]["text_en"] = "Describe a time you helped a frustrated customer."
    await ok(
        await client.patch(path, json={"doc": doc}, headers={"If-Match": reopened.headers["etag"]})
    )
    latest = (await ok(await client.post(path + "/publish", headers=key())))["version"]
    assert latest["version"] == 2
    old = await ok(await client.get("/v1/kit-versions?status=retired&version=1"))
    assert [v["id"] for v in old["items"]] == [stale["kit_version_id"]]
    assert old["items"][0]["status"] == "retired"
    current = await ok(await client.get("/v1/kit-versions?role=customer_support&version=2"))
    assert [v["id"] for v in current["items"]] == [latest["id"]]
    for route in ("/v1/interviews", "/v1/live-sessions"):
        rejected = await client.post(
            route, json={**stale, "alt_path_contact": "hr@example.test"}, headers=key()
        )
        assert rejected.status_code == 409
    selected = await ok(
        await client.post(
            "/v1/interviews",
            json={**stale, "kit_version_id": latest["id"], "alt_path_contact": "hr@example.test"},
            headers=key(),
        ),
        201,
    )
    assert selected["kit_version_id"] == latest["id"]
    await ok(await client.post(path + "/archive", headers=key()))
    assert (await ok(await client.get("/v1/kit-versions")))["items"] == []
    detail = await ok(await client.get("/v1/interviews/" + original["interview_id"]))
    assert detail["kit_version_id"] == stale["kit_version_id"]
    assert detail["kit"]["version"] == 1
    assert detail["kit"]["retired"]
    scheduled = await ok(await client.get("/v1/live-sessions/" + live["id"]))
    assert scheduled["kit_version_id"] == stale["kit_version_id"]
    assert scheduled["kit"]["version"] == 1
    assert scheduled["kit"]["retired"]


async def test_only_explicit_scheduled_replacement_changes_the_interview_and_session(
    client: AsyncClient, app
) -> None:
    source = await published_round(client, title="Initial")
    replacement = await published_round(client, title="Second")
    live = await ok(
        await client.post(
            "/v1/live-sessions",
            json={"kit_id": source["kit_id"], "source": "in_person"},
            headers=key(),
        ),
        201,
    )
    path = "/v1/live-sessions/" + live["id"]
    etag = (await client.get(path)).headers["etag"]
    headers = {"If-Match": etag}
    invalid = await client.patch(path, json={"kit_version_id": "kv_missing"}, headers=headers)
    assert invalid.status_code == 404
    changed = await client.patch(
        path, json={"kit_version_id": replacement["kit_version_id"]}, headers=headers
    )
    assert changed.status_code == 200
    assert changed.json()["kit_version_id"] == replacement["kit_version_id"]
    stale = await client.patch(
        path, json={"kit_version_id": source["kit_version_id"]}, headers=headers
    )
    assert stale.status_code == 412
    async with system_session(app.state.sessionmaker) as session:
        shared = await session.get(Session, live["session_id"])
        assert shared
        assert shared.kit_version_id == replacement["kit_version_id"]
