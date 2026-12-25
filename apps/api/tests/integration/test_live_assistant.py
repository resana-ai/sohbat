"""The human interview assistant: everyone present consents, or only manual notes are possible."""

import re

import pytest
from httpx import AsyncClient
from support import key, ok, published_round

from sohbat_api.platform.fake import FakePlatform
from sohbat_evaluator.worker import drain

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def live_session(client: AsyncClient, kit_id: str, **extra: object) -> dict:
    return await ok(
        await client.post(
            "/v1/live-sessions",
            json={
                "kit_id": kit_id,
                "title": "Second interview",
                "candidate_name": "Mehdi Rezaei",
                "candidate_phone": "09121234567",
                "source": "in_person",
                "language": "en",
                **extra,
            },
            headers=key(),
        ),
        201,
    )


async def test_transcription_cannot_start_before_everyone_consents(
    client: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    live = await live_session(client, round_["kit_id"])
    refused = await client.post(f"/v1/live-sessions/{live['id']}/start", headers=key())
    assert refused.status_code == 409
    assert refused.json()["type"].endswith("/problems/consent-missing")
    note = await client.post(
        f"/v1/live-sessions/{live['id']}/segments",
        json=[{"speaker": "interviewer", "text": "quick note", "kind": "note"}],
        headers=key(),
    )
    assert note.status_code == 201, "a manual note needs no consent"
    spoken = await client.post(
        f"/v1/live-sessions/{live['id']}/segments",
        json=[{"speaker": "candidate", "text": "I answered this", "kind": "answer"}],
        headers=key(),
    )
    assert spoken.status_code == 409, "words are not stored before consent"


async def test_the_candidate_confirms_on_their_own_phone_by_link(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    live = await live_session(client, round_["kit_id"])
    sent = await ok(
        await client.post(f"/v1/live-sessions/{live['id']}/consent-links", headers=key())
    )
    assert sent["sent"], "a consent link went to the candidate"
    message = platform.sent[-1]
    assert message["to"].endswith("9121234567") or "9121234567" in message["to"]
    token = re.search(r"/c/(cs_[\w-]+)", message["text"]).group(1)
    page = await ok(await anonymous.get(f"/v1/consents/{token}"))
    assert page["notice"] or page.get("what_is_recorded")
    await ok(
        await client.post(
            f"/v1/live-sessions/{live['id']}/consent", json={"granted": True}, headers=key()
        )
    )
    still = await client.post(f"/v1/live-sessions/{live['id']}/start", headers=key())
    assert still.status_code == 409, "the interviewer agreed but the candidate has not yet"
    given = await ok(await anonymous.post(f"/v1/consents/{token}", json={"granted": True}))
    assert given["status"] == "granted"
    started = await ok(await client.post(f"/v1/live-sessions/{live['id']}/start", headers=key()))
    assert started["status"] == "live"


async def test_a_declined_consent_keeps_the_assistant_to_manual_notes(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    live = await live_session(client, round_["kit_id"])
    await client.post(f"/v1/live-sessions/{live['id']}/consent-links", headers=key())
    token = re.search(r"/c/(cs_[\w-]+)", platform.sent[-1]["text"]).group(1)
    declined = await ok(await anonymous.post(f"/v1/consents/{token}", json={"granted": False}))
    assert declined["status"] != "granted"
    await ok(
        await client.post(
            f"/v1/live-sessions/{live['id']}/consent", json={"granted": True}, headers=key()
        )
    )
    refused = await client.post(f"/v1/live-sessions/{live['id']}/start", headers=key())
    assert refused.status_code == 409
    path = f"/v1/live-sessions/{live['id']}"
    assert (await ok(await client.get(f"{path}/coverage")))["transcription_allowed"] is False
    note = {
        "speaker": "interviewer",
        "kind": "note",
        "source": "manual",
        "text": "Follow up on availability",
    }
    saved = await ok(await client.post(f"{path}/segments", json=[note], headers=key()), 201)
    assert saved["added"] == 1
    for invalid in ({**note, "source": "browser_asr"}, {**note, "speaker": "candidate"}):
        assert (
            await client.post(f"{path}/segments", json=[invalid], headers=key())
        ).status_code == 422
    assert (
        await client.post(f"{path}/segments", json=[{**note, "kind": "answer"}], headers=key())
    ).status_code == 409
    transcript = await ok(await client.get(f"{path}/transcript"))
    assert [s["text"] for s in transcript["segments"]] == [note["text"]]
    assert transcript["segments"][0]["source"] == "manual"


async def test_withdrawal_during_live_blocks_transcript_and_retains_manual_notes(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    live = await live_session(client, round_["kit_id"])
    path = f"/v1/live-sessions/{live['id']}"
    await ok(await client.post(f"{path}/consent-links", headers=key()))
    token = re.search(r"/c/(cs_[\w-]+)", platform.sent[-1]["text"]).group(1)
    await ok(await anonymous.post(f"/v1/consents/{token}", json={"granted": True}))
    await ok(await client.post(f"{path}/consent", json={"granted": True}, headers=key()))
    await ok(await client.post(f"{path}/start", headers=key()))
    assert (await ok(await client.get(f"{path}/coverage")))["transcription_allowed"] is True
    await ok(await client.post(f"{path}/consent", json={"granted": False}, headers=key()))
    assert (await ok(await client.get(f"{path}/coverage")))["transcription_allowed"] is False
    note = {"speaker": "interviewer", "kind": "note", "source": "manual", "text": "Next steps"}
    speech = {
        "speaker": "candidate",
        "kind": "answer",
        "source": "browser_asr",
        "text": "Private reply",
    }
    mixed = await client.post(f"{path}/segments", json=[note, speech], headers=key())
    assert mixed.status_code == 409
    await ok(await client.post(f"{path}/segments", json=[note], headers=key()), 201)
    transcript = await ok(await client.get(f"{path}/transcript"))
    assert [s["text"] for s in transcript["segments"]] == ["Next steps"]


async def test_a_code_of_another_consent_page_confirms_nothing(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, app
) -> None:
    from sohbat_api.settings import get_settings

    round_ = await published_round(client)
    links = []
    for _ in range(2):
        live = await live_session(client, round_["kit_id"])
        await ok(await client.post(f"/v1/live-sessions/{live['id']}/consent-links", headers=key()))
        links.append(re.search(r"/c/(cs_[\w-]+)", platform.sent[-1]["text"]).group(1))
    settings = get_settings()
    settings.public_link_otp = True
    try:
        codes = [(await ok(await anonymous.post(f"/v1/consents/{t}/otp")))["otp_id"] for t in links]
        body = {"granted": True, "code": "123456"}
        wrong = await anonymous.post(f"/v1/consents/{links[0]}", json={**body, "otp_id": codes[1]})
        assert wrong.status_code == 422, wrong.text
        right = await ok(
            await anonymous.post(f"/v1/consents/{links[0]}", json={**body, "otp_id": codes[0]})
        )
        assert right["status"] == "granted"
    finally:
        settings.public_link_otp = False


async def test_an_unknown_consent_link_is_not_found(anonymous: AsyncClient) -> None:
    assert (await anonymous.get("/v1/consents/cs_not-a-real-token")).status_code == 404


async def test_coverage_a_scorecard_draft_and_the_final_record(
    client: AsyncClient, anonymous: AsyncClient, app, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    live = await live_session(client, round_["kit_id"], source="room")
    await client.post(f"/v1/live-sessions/{live['id']}/consent-links", headers=key())
    token = re.search(r"/c/(cs_[\w-]+)", platform.sent[-1]["text"]).group(1)
    await ok(await anonymous.post(f"/v1/consents/{token}", json={"granted": True}))
    await ok(
        await client.post(
            f"/v1/live-sessions/{live['id']}/consent", json={"granted": True}, headers=key()
        )
    )
    await ok(await client.post(f"/v1/live-sessions/{live['id']}/start", headers=key()))
    await ok(
        await client.post(
            f"/v1/live-sessions/{live['id']}/segments",
            json=[
                {
                    "speaker": "candidate",
                    "text": "I checked the panel, called the warehouse and told the customer. As a result it shipped the same day and complaints fell by 20 percent.",
                    "start_ms": 1000,
                    "end_ms": 20000,
                },
                {"speaker": "interviewer", "text": "Why did you call them?", "kind": "question"},
            ],
            headers=key(),
        ),
        201,
    )
    coverage = await ok(await client.get(f"/v1/live-sessions/{live['id']}/coverage"))
    assert coverage, "coverage of the kit's questions is shown during the session"
    assert "score" not in str(coverage).lower(), "no score is suggested during the session"
    await ok(await client.post(f"/v1/live-sessions/{live['id']}/stop", headers=key()))
    await drain(app.state.sessionmaker, platform, None, app.state.settings)
    draft = await ok(await client.get(f"/v1/live-sessions/{live['id']}/scorecard"))
    assert draft["status"] in {"draft", "pending"}
    assert draft.get("items") is not None
    assert draft["items"]
    url = f"/v1/live-sessions/{live['id']}/scorecard"
    first = draft["items"][0]
    for change in (
        {"evidence": [{"quote": "This was never said.", "verified": True}]},
        {"score": 7},
        {"score": True},
    ):
        invalid = await client.post(
            url,
            json={"items": [{**first, **change}, *draft["items"][1:]], "submit": True},
            headers=key(),
        )
        assert invalid.status_code == 422, invalid.text
    assert (await ok(await client.get(url)))["items"] == draft["items"]
    changed = [{**item, "score": 2} for item in draft["items"]]
    for item in changed:
        del item["evidence"]
    saved = await ok(await client.post(url, json={"items": changed, "summary": ""}, headers=key()))
    assert saved["status"] == "draft"
    assert saved["summary"] == ""
    assert saved["items"][0]["score"] == 2
    assert saved["items"][0]["evidence"] == first["evidence"]
    submitted = await client.post(
        f"/v1/live-sessions/{live['id']}/scorecard",
        json={
            "items": draft.get("items") or [],
            "summary": "Solid",
            "decision": "advance",
            "submit": True,
        },
        headers=key(),
    )
    assert submitted.status_code in {200, 201}, submitted.text
    again = await client.post(
        f"/v1/live-sessions/{live['id']}/scorecard",
        json={"items": [], "submit": True},
        headers=key(),
    )
    assert again.status_code == 409, "a submitted scorecard cannot be submitted twice"


async def test_a_booking_creates_one_live_session_only(client: AsyncClient) -> None:
    round_ = await published_round(client)
    first = await live_session(client, round_["kit_id"], external_ref="vaght:bk_1")
    again = await live_session(client, round_["kit_id"], external_ref="vaght:bk_1")
    assert first["id"] == again["id"], "idempotent on the booking"
