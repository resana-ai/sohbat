"""Recruiters must be able to match each manual invitation to exactly one input record."""

import asyncio
import json
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from support import invite, key, ok, published_round

from sohbat_api import clock
from sohbat_api.platform.fake import FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_csv_matching_survives_missing_ids_repeated_refs_and_invalid_rows(
    client: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    path = f"/v1/interviews/{round_['interview_id']}/invitation-imports"
    csv = (
        "name,email,external_ref\n"
        "Quinn,quinn@example.test,ref-a\n"
        "Avery,,\n"
        "Morgan,morgan@example.test,ref-a\n"
        "Duplicate,quinn@example.test,ref-a\n"
        "Rowan,rowan@example.test,\n"
        "Reese,rowan@example.test,\n"
        "Taylor,taylor@example.test,ref-b,unexpected\n"
    )
    receipt = await ok(
        await client.post(path, json={"channel": "link", "csv": csv}, headers=key()), 201
    )
    assert [item["csv_row"] for item in receipt["items"]] == [2, 4, 6]
    assert len({item["link"] for item in receipt["items"]}) == 3
    assert [item["csv_row"] for item in receipt["skipped"]] == [5, 7]
    assert [item["row"] for item in receipt["row_errors"]] == [3, 8]
    assert not platform.sent


@pytest.mark.parametrize("as_csv", [True, False])
async def test_manual_receipt_requires_the_original_authorised_recruiter(
    client: AsyncClient, app: FastAPI, as_user: Any, as_csv: bool
) -> None:
    round_ = await published_round(client)
    endpoint = "invitation-imports" if as_csv else "invitations"
    path = f"/v1/interviews/{round_['interview_id']}/{endpoint}"
    payload = (
        {"csv": "name,email\nJordan,jordan@example.test"}
        if as_csv
        else {"candidates": [{"name": "Jordan", "email": "jordan@example.test"}]}
    )
    body = {"channel": "link", **payload}
    headers = key()
    created = await ok(await client.post(path, json=body, headers=headers), 201)
    [item] = created["items"]
    assert item["link"]
    [store_key] = [
        key_ for key_ in app.state.idempotency._data if key_.endswith(headers["Idempotency-Key"])
    ]
    _, record = app.state.idempotency._data[store_key]
    assert item["link"] not in json.dumps(record)
    replay = await client.post(path, json=body, headers=headers)
    assert replay.headers.get("Idempotent-Replayed") == "true"
    assert await ok(replay, 201) == created
    # The ASGI fixture swaps principals independently of the token cache key.
    as_user("usr_recruiter")
    denied = await client.post(path, json=body, headers=headers)
    assert denied.status_code in {403, 409}
    assert item["link"] not in denied.text
    as_user("usr_admin", scopes=frozenset())
    assert (await client.post(path, json=body, headers=headers)).status_code == 403
    as_user()
    assert await ok(await client.post(path, json=body, headers=headers), 201) == created
    # A requester with a prior-release receipt can recover it for the original TTL.
    record.pop("sealed_body")
    record["body"] = json.dumps(created, ensure_ascii=False).encode().decode("latin-1")
    assert await ok(await client.post(path, json=body, headers=headers), 201) == created
    listing = await ok(await client.get(f"/v1/interviews/{round_['interview_id']}/invitations"))
    assert len(listing["items"]) == 1
    assert "link" not in listing["items"][0]


async def test_closed_round_does_not_reopen_expired_links(
    client: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client, public_link=True)
    path = f"/v1/interviews/{round_['interview_id']}"
    first = await invite(client, round_["interview_id"])
    second = await invite(
        client, round_["interview_id"], "Riley", email="riley@example.test", channel="link"
    )
    invited = f"/v1/invitations/{first['items'][0]['id']}"
    initial = await client.get(path)
    original = await ok(await client.get(invited))
    assert "pending_token" not in str(original["delivery"])
    page = await ok(await client.get(path + "/invitations", params={"status": "sent", "limit": 1}))
    following = await ok(
        await client.get(
            path + "/invitations",
            params={"status": "sent", "limit": 1, "cursor": page["next_cursor"]},
        )
    )
    assert {p["items"][0]["id"] for p in (page, following)} == {
        original["id"],
        second["items"][0]["id"],
    }
    assert "contact" not in page["items"][0]
    extended = await ok(await client.post(invited + "/extend", json={"days": 2}, headers=key()))
    assert datetime.fromisoformat(extended["expires_at"]) == datetime.fromisoformat(
        original["expires_at"]
    ) + timedelta(days=2)
    closed = await ok(await client.post(path + "/close", headers=key()))
    assert closed["status"] == "closed"
    assert (
        await client.post(invited + "/extend", json={"days": 2}, headers=key())
    ).status_code == 409
    assert (await client.post(invited + "/remind", headers=key())).status_code == 409
    assert (await client.post(path + "/public-link/rotate", headers=key())).status_code == 409
    assert (
        await client.patch(
            path, headers={"If-Match": initial.headers["etag"]}, json={"public_link_enabled": True}
        )
    ).status_code == 412
    assert (await ok(await client.get(invited)))["status"] == "expired"
    assert len(platform.sent) == 1


async def test_manual_reminder_does_not_bypass_delivery_order_or_deadline(
    client: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    created = await invite(client, round_["interview_id"])
    path = f"/v1/invitations/{created['items'][0]['id']}/remind"
    clock.travel(timedelta(hours=1))
    sent = await ok(await client.post(path, headers=key()))
    assert sent["reminders_sent"] == 1
    clock.travel(timedelta(hours=12))
    quiet = await invite(client, round_["interview_id"], "Casey", email="casey@example.test")
    quiet_path = f"/v1/invitations/{quiet['items'][0]['id']}/remind"
    assert (await client.post(path, headers=key())).status_code == 409
    assert (await client.post(quiet_path, headers=key())).status_code == 409
    assert len(platform.sent) == 2
    clock.travel(timedelta(hours=11, days=7))
    assert (await client.post(path, headers=key())).status_code == 409
    assert len(platform.sent) == 2


async def test_stale_edits_and_rotation_require_a_fresh_round(client: AsyncClient) -> None:
    round_ = await published_round(client)
    path = f"/v1/interviews/{round_['interview_id']}"
    etag = (await client.get(path)).headers["etag"]
    updates = await asyncio.gather(
        *(
            client.patch(
                path,
                json={"title": title, "public_link_enabled": True, "allowed_modes": ["voice"]},
                headers={"If-Match": etag},
            )
            for title in ("Monday", "Wednesday")
        )
    )
    assert sorted(edit.status_code for edit in updates) == [200, 412]
    current = next(edit for edit in updates if edit.status_code == 200)
    assert "text" in current.json()["allowed_modes"]
    rotated = await ok(await client.post(path + "/public-link/rotate", headers=key()))
    assert rotated["url"] != current.json()["public_link"]["url"]
    assert (
        await client.patch(
            path, json={"title": "Friday"}, headers={"If-Match": current.headers["etag"]}
        )
    ).status_code == 412
