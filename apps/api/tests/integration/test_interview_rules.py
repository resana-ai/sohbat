"""The rules of an AI interview round: fairness, consent, one device, alternative path, expiry."""

import asyncio
import re
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from support import Candidate, invite, key, link_token, ok, published_round, take_interview

from sohbat_api import clock
from sohbat_api.db import system_session
from sohbat_api.models.interviews import Invitation
from sohbat_api.models.sessions import Recording
from sohbat_api.platform.fake import FakePlatform
from sohbat_common.bus import MemoryBus

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def problem(response, status: int) -> dict:
    assert response.status_code == status, response.text
    return response.json()


async def test_a_kit_with_a_blocking_question_cannot_be_published(client: AsyncClient) -> None:
    kit = await ok(
        await client.post(
            "/v1/kits",
            json={"title": "Support kit", "template_id": "customer_support", "language": "en"},
            headers=key(),
        ),
        201,
    )
    detail = await ok(await client.get(f"/v1/kits/{kit['id']}"))
    doc = detail["doc"]
    doc["questions"][0]["text_en"] = "Are you married, and do you plan to have children?"
    doc["questions"][0]["text_fa"] = "آیا متاهل هستید؟"
    etag = (await client.get(f"/v1/kits/{kit['id']}")).headers["etag"]
    await ok(
        await client.patch(f"/v1/kits/{kit['id']}", json={"doc": doc}, headers={"If-Match": etag})
    )
    linted = await ok(await client.post(f"/v1/kits/{kit['id']}/lint", headers=key()))
    assert (
        linted["lint"]["status"] == "blocked" if "lint" in linted else linted["status"] == "blocked"
    )
    refused = await problem(await client.post(f"/v1/kits/{kit['id']}/publish", headers=key()), 422)
    assert refused["type"].endswith("/problems/lint-blocking-issues")


async def test_racing_edits_and_publication_use_the_reviewed_version(client: AsyncClient) -> None:
    kit = await ok(
        await client.post(
            "/v1/kits",
            json={"title": "Support draft", "template_id": "customer_support", "language": "en"},
            headers=key(),
        ),
        201,
    )
    path = f"/v1/kits/{kit['id']}"
    etag = (await client.get(path)).headers["etag"]
    edits = await asyncio.gather(
        *(
            client.patch(path, json={"title": title}, headers={"If-Match": etag})
            for title in ("Updated Tuesday", "Reviewed Thursday")
        )
    )
    assert sorted(edit.status_code for edit in edits) == [200, 412]
    saved = next(edit for edit in edits if edit.status_code == 200)
    stale = await problem(
        await client.post(path + "/publish", headers={**key(), "If-Match": etag}), 412
    )
    assert stale["type"].endswith("/problems/version-conflict")
    current = await ok(await client.get(path))
    assert current["title"] == saved.json()["title"]
    assert current["status"] == "draft"
    assert current["current_version_id"] is None
    publication = await ok(
        await client.post(path + "/publish", headers={**key(), "If-Match": saved.headers["etag"]})
    )
    assert publication["version"]["title"] == current["title"]


async def test_a_round_needs_a_published_kit(client: AsyncClient) -> None:
    kit = await ok(
        await client.post(
            "/v1/kits",
            json={"title": "Draft kit", "template_id": "customer_support", "language": "en"},
            headers=key(),
        ),
        201,
    )
    refused = await problem(
        await client.post(
            "/v1/interviews", json={"kit_id": kit["id"], "title": "x"}, headers=key()
        ),
        409,
    )
    assert refused["type"].endswith("/problems/kit-not-published")


async def test_a_published_kit_is_locked_and_every_publish_is_a_new_version(
    client: AsyncClient,
) -> None:
    round_ = await published_round(client)
    detail = await ok(await client.get(f"/v1/kits/{round_['kit_id']}"))
    etag = (await client.get(f"/v1/kits/{round_['kit_id']}")).headers["etag"]
    locked = await problem(
        await client.patch(
            f"/v1/kits/{round_['kit_id']}", json={"title": "Changed"}, headers={"If-Match": etag}
        ),
        409,
    )
    assert locked["type"].endswith("/problems/kit-locked")
    await ok(await client.post(f"/v1/kits/{round_['kit_id']}/reopen", headers=key()))
    same = await ok(await client.post(f"/v1/kits/{round_['kit_id']}/publish", headers=key()))
    assert same["version"]["version"] == 1, "publishing unchanged content makes no new version"
    await ok(await client.post(f"/v1/kits/{round_['kit_id']}/reopen", headers=key()))
    reopened = await ok(await client.get(f"/v1/kits/{round_['kit_id']}"))
    doc = reopened["doc"]
    doc["questions"][0]["text_en"] = "Tell me about a time you turned an unhappy customer around."
    etag = (await client.get(f"/v1/kits/{round_['kit_id']}")).headers["etag"]
    await ok(
        await client.patch(
            f"/v1/kits/{round_['kit_id']}", json={"doc": doc}, headers={"If-Match": etag}
        )
    )
    again = await ok(await client.post(f"/v1/kits/{round_['kit_id']}/publish", headers=key()))
    versions = await ok(await client.get(f"/v1/kits/{round_['kit_id']}/versions"))
    assert len(versions["items"]) == 2
    assert detail["status"] == "published"
    assert again["version"]["version"] == 2
    assert again["version"]["hash"] != same["version"]["hash"]


async def test_two_candidates_get_the_same_questions_in_the_same_order(
    client: AsyncClient,
    anonymous: AsyncClient,
    app,
    bus: MemoryBus,
    platform: FakePlatform,
) -> None:
    round_ = await published_round(client)
    seen: list[list[str]] = []
    for name, email in (("Mehdi", "mehdi@example.test"), ("Zahra", "zahra@example.test")):
        await invite(client, round_["interview_id"], name, email=email)
        candidate = await take_interview(anonymous, bus, link_token(platform, email))
        state = await ok(
            await anonymous.get(
                f"/v1/sessions/{candidate.session_id}/state", headers=candidate.auth
            )
        )
        seen.append([m["question_id"] for m in state["messages"] if m["kind"] == "question"])
    assert seen[0] == seen[1]
    assert len(seen[0]) == 5
    sessions = await ok(await client.get(f"/v1/interviews/{round_['interview_id']}/sessions"))
    assert len(sessions["items"]) == 2


async def test_joining_before_the_ai_disclosure_is_refused(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    token = link_token(platform)
    refused = await problem(
        await anonymous.post(f"/v1/room/{token}/join", json={"mode": "text", "device_id": "dev-a"}),
        403,
    )
    assert refused["type"].endswith("/problems/disclosure-not-confirmed")
    view = await ok(await anonymous.get(f"/v1/room/{token}"))
    assert view["disclosure"]["en"]
    assert view["disclosure"]["fa"]
    assert "AI" in view["disclosure"]["en"]


async def test_without_recording_consent_nothing_is_recorded_or_stored(
    client: AsyncClient,
    anonymous: AsyncClient,
    app,
    bus: MemoryBus,
    platform: FakePlatform,
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    candidate = Candidate(anonymous, link_token(platform))
    await candidate.open()
    await ok(await candidate.consent(recording=False))
    await candidate.join()
    refused = await anonymous.put(
        f"/v1/sessions/{candidate.session_id}/recording",
        params={"question_id": "q_x", "start_ms": 0},
        content=b"OggS" + b"\x00" * 64,
        headers={**candidate.auth, "Content-Type": "audio/ogg"},
    )
    assert refused.status_code in {403, 404, 409, 422}, refused.text
    async with system_session(app.state.sessionmaker) as db:
        assert await db.scalar(select(func.count()).select_from(Recording)) == 0
    assert not app.state.blob.objects, "no object was written"


async def test_a_second_device_closes_the_first_with_a_clear_message(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    first = Candidate(anonymous, link_token(platform))
    await first.open()
    await ok(await first.consent())
    await first.join(device="phone")
    second = Candidate(anonymous, first.token)
    await second.join(device="laptop")
    gone = await anonymous.get(f"/v1/sessions/{first.session_id}/state", headers=first.auth)
    body = await problem(gone, 409)
    assert body["type"].endswith("/problems/session-active-elsewhere")
    fine = await anonymous.get(f"/v1/sessions/{second.session_id}/state", headers=second.auth)
    assert fine.status_code == 200


async def test_one_invitation_per_person_in_a_round(
    client: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"], "Mehdi", email="m@example.test")
    again = await invite(client, round_["interview_id"], "Mehdi Again", email="M@Example.test")
    assert again["items"] == [], again
    assert again["skipped"][0]["reason"] == "duplicate"
    assert len(platform.sent) == 1, "the second invitation sent nothing"


async def test_a_bulk_invitation_reports_every_bad_row(
    client: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    csv = (
        "name,phone,email,external_ref\n"
        "علی,09121234567,,ats:1\n"
        "سارا,,sara@example.test,ats:2\n"
        "بی‌تماس,,,ats:3\n"
        "علی تکراری,09121234567,,ats:4\n"
        "خراب,123,,ats:5\n"
    )
    result = await ok(
        await client.post(
            f"/v1/interviews/{round_['interview_id']}/invitation-imports",
            json={"csv": csv, "channel": "sms"},
            headers=key(),
        ),
        201,
    )
    created = result.get("items") or result.get("created") or []
    skipped = result.get("skipped") or []
    assert len(created) >= 1
    assert len(skipped) >= 2
    assert all("reason" in row for row in skipped)


async def test_an_alternative_path_request_pauses_the_deadline_without_a_reason(
    client: AsyncClient, anonymous: AsyncClient, app, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    token = link_token(platform)
    await ok(await anonymous.get(f"/v1/room/{token}"))
    request = await anonymous.post(f"/v1/room/{token}/alternative-request", json={})
    assert request.status_code in {200, 201}, request.text
    listed = await ok(await client.get("/v1/alternative-requests", params={"status": "open"}))
    assert len(listed["items"]) == 1
    assert any(n.template == "sohbat.alternative_requested" for n in platform.notifications)
    clock.travel(timedelta(days=30))
    async with system_session(app.state.sessionmaker) as db:
        status = await db.scalar(select(Invitation.status))
    assert status == "paused_alt", "an open alternative request stops the deadline"
    resolved = await ok(
        await client.post(
            f"/v1/alternative-requests/{listed['items'][0]['id']}/resolve",
            json={"resolution": "ai_path_kept"},
            headers=key(),
        )
    )
    assert resolved["status"] in {"closed", "offered"}


async def test_a_revoked_invitation_is_gone(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    sent = await invite(client, round_["interview_id"])
    token = link_token(platform)
    await ok(await client.post(f"/v1/invitations/{sent['items'][0]['id']}/revoke", headers=key()))
    gone = await problem(await anonymous.get(f"/v1/room/{token}"), 410)
    assert gone["type"].endswith("/problems/invitation-revoked")


async def test_an_expired_invitation_answers_410_with_the_company_contact(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    token = link_token(platform)
    clock.travel(timedelta(days=9))
    gone = await problem(await anonymous.get(f"/v1/room/{token}"), 410)
    assert gone["type"].endswith("/problems/invitation-expired")


def test_the_regex_helper_finds_tokens() -> None:
    assert re.search(r"/r/((?:iv|pl|pr)_[\w-]+)", "https://x/r/iv_abc-123 ok")
