"""The interviewer calendar and the candidate room must agree about an appointment."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from support import key, ok, published_round

from sohbat_api import clock

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
LIVE = "/v1/live-sessions"


async def schedule(client: AsyncClient, kit: str, interviewer: str, day: int) -> str:
    data = {
        "kit_id": kit,
        "title": "Implementation meeting",
        "source": "room",
        "interviewer_id": interviewer,
        "candidate_name": "Jordan M.",
        "scheduled_at": (clock.now() + timedelta(days=day)).isoformat(),
    }
    created = await ok(await client.post(LIVE, json=data, headers=key()), 201)
    assert created["status"] == "scheduled"
    return str(created["id"])


async def test_schedule_paging_reschedule_and_cancellation_are_interviewer_scoped(
    client: AsyncClient, anonymous: AsyncClient, as_user: Any
) -> None:
    version = await published_round(client)
    ids = [
        await schedule(
            client, version["kit_id"], "usr_interviewer" if n % 2 else "usr_interviewer2", n
        )
        for n in range(1, 4)
    ]
    rows = await ok(
        await client.get(
            LIVE,
            params={
                "from_": (clock.now() + timedelta(days=1)).isoformat(),
                "to": (clock.now() + timedelta(days=2)).isoformat(),
            },
        )
    )
    assert {row["id"] for row in rows["items"]} == set(ids[:2])
    as_user("usr_interviewer")
    mine = await ok(await client.get(LIVE, params={"limit": 1}))
    more = await ok(await client.get(LIVE, params={"cursor": mine["next_cursor"]}))
    assert {p["items"][0]["id"] for p in (mine, more)} == {ids[0], ids[2]}
    assert more["next_cursor"] is None
    assert (await client.get(LIVE + "/" + ids[1])).status_code == 403
    path = LIVE + "/" + ids[0]
    initial = await client.get(path)
    moved = await client.patch(
        path,
        json={"scheduled_at": (clock.now() + timedelta(days=5)).isoformat(), "title": "Friday"},
        headers={"If-Match": initial.headers["etag"]},
    )
    assert (await ok(moved))["title"] == "Friday"
    future = await ok(
        await client.get(LIVE, headers={"X-From": (clock.now() + timedelta(days=4)).isoformat()})
    )
    assert [j["id"] for j in future["items"]] == [ids[0]]
    room = "/v1/live-rooms/" + ids[0]
    assert (await ok(await anonymous.get(room)))["title"] == "Friday"
    await ok(await client.delete(path), 204)
    assert (await anonymous.get(room)).status_code == 404
    assert (await anonymous.post(room + "/consent", json={"granted": True})).status_code == 404
    assert (await client.post(path + "/start", headers=key())).status_code == 409
    changed = await client.patch(
        path, json={"title": "Too late"}, headers={"If-Match": moved.headers["etag"]}
    )
    assert changed.status_code == 412


async def test_candidate_room_consent_transcript_only_and_no_restart(
    client: AsyncClient, anonymous: AsyncClient
) -> None:
    first = await published_round(client)
    second = await published_round(client, title="Escalations")
    ident = await schedule(client, first["kit_id"], "usr_admin", 3)
    path = LIVE + "/" + ident
    initial = await client.get(path)
    edited = await client.patch(
        path,
        json={"kit_version_id": second["kit_version_id"]},
        headers={"If-Match": initial.headers["etag"]},
    )
    assert (await ok(edited))["kit_version_id"] == second["kit_version_id"]
    room = "/v1/live-rooms/" + ident
    facts = await ok(await anonymous.get(room))
    assert facts["what_is_recorded"] == {
        "transcript": True,
        "audio_kept": False,
        "face": False,
        "tone_or_emotion": False,
    }
    assert "candidate_name" not in facts
    assert (await ok(await anonymous.post(room + "/consent", json={"granted": False})))[
        "status"
    ] == "declined"
    await ok(await client.post(path + "/consent", json={"granted": True}, headers=key()))
    assert (await client.post(path + "/start", headers=key())).status_code == 409
    assert (await ok(await anonymous.post(room + "/consent", json={"granted": True})))[
        "status"
    ] == "granted"
    await ok(await client.post(path + "/start", headers=key()))
    latest = await client.get(path)
    assert (
        await client.patch(
            path,
            json={"kit_version_id": first["kit_version_id"]},
            headers={"If-Match": latest.headers["etag"]},
        )
    ).status_code == 409
    await ok(await client.post(path + "/stop", headers=key()))
    assert (await anonymous.post(room + "/consent", json={"granted": True})).status_code == 404
    assert (await client.post(path + "/start", headers=key())).status_code == 409
    assert (await client.delete(path)).status_code == 409
    assert (await ok(await client.get(path)))["status"] == "ended"
