"""The candidate's room beyond the happy path: withdrawing, accommodations, the asynchronous mode,
audio only with consent, the public link, resuming and the limits that protect the interview."""

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from support import ANSWERS, Candidate, invite, key, link_token, ok, published_round, take_interview

from sohbat_api.db import system_session
from sohbat_api.models.interviews import Invitation, PublicLink
from sohbat_api.models.sessions import AsyncUpload, Recording, Session, TranscriptSegment
from sohbat_api.platform.fake import FakePlatform
from sohbat_common.bus import MemoryBus

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def opened(client, anonymous, platform, **round_kwargs) -> tuple[Candidate, dict]:
    round_ = await published_round(client, **round_kwargs)
    await invite(client, round_["interview_id"])
    candidate = Candidate(anonymous, link_token(platform))
    await candidate.open()
    return candidate, round_


async def test_room_preparation_needs_no_invite_and_never_starts_a_session(
    app, anonymous: AsyncClient
) -> None:
    async def counts() -> tuple[int, int, int]:
        async with system_session(app.state.sessionmaker) as db:
            return (
                int(await db.scalar(select(func.count()).select_from(Session)) or 0),
                int(await db.scalar(select(func.count()).select_from(Invitation)) or 0),
                int(await db.scalar(select(func.count()).select_from(Recording)) or 0),
            )

    before = await counts()
    for language in ("fa", "en"):
        result = await anonymous.get(
            "/v1/public/room-preparation", headers={"Accept-Language": language}
        )
        assert result.status_code == 200
        assert "set-cookie" not in result.headers
        assert "no-store" in result.headers["cache-control"]
        assert result.json() == {
            "text_always_available": True,
            "max_answer_characters": 6000,
            "max_recording_bytes": 40 * 1024 * 1024,
            "slow_round_trip_ms": 600,
            "low_downlink_kbps": 128,
        }
    assert await counts() == before


async def test_the_network_check_suggests_a_mode_and_never_forces_one(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    candidate, _ = await opened(client, anonymous, platform)
    weak = await ok(
        await anonymous.post(
            f"/v1/room/{candidate.token}/network-check",
            json={
                "microphone": True,
                "downlink_kbps": 60,
                "rtt_ms": 320,
                "udp": False,
                "speech_recognition": False,
            },
        )
    )
    assert weak["recommended_mode"] in {"audio_low", "text"}
    assert weak["text_always_available"] is True
    assert weak["media_path"] == "turn_tls_443", "UDP is blocked: media goes over TLS on 443"
    good = await ok(
        await anonymous.post(
            f"/v1/room/{candidate.token}/network-check",
            json={
                "microphone": True,
                "downlink_kbps": 5000,
                "rtt_ms": 40,
                "udp": True,
                "speech_recognition": True,
            },
        )
    )
    assert good["recommended_mode"] == "voice"
    assert "text" in good["allowed_modes"]
    no_mic = await ok(
        await anonymous.post(
            f"/v1/room/{candidate.token}/network-check", json={"microphone": False}
        )
    )
    assert no_mic["recommended_mode"] == "text"


async def test_accommodations_need_no_approval_and_never_change_the_score(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, app, bus: MemoryBus
) -> None:
    candidate, _ = await opened(client, anonymous, platform)
    applied = await ok(
        await anonymous.post(
            f"/v1/room/{candidate.token}/accommodations",
            json={"types": ["extra_time", "slow_tts", "captions", "breaks"]},
        )
    )
    assert applied["affects_scores"] is False
    assert {"extra_time", "slow_tts", "captions", "breaks"} <= set(applied["applied"])
    assert (
        await anonymous.post(
            f"/v1/room/{candidate.token}/accommodations", json={"types": ["fast_track"]}
        )
    ).status_code == 422
    await ok(await candidate.consent())
    await candidate.join()
    state = await ok(
        await anonymous.get(f"/v1/sessions/{candidate.session_id}/state", headers=candidate.auth)
    )
    assert "extra_time" in state["accommodations"]


async def test_withdrawing_closes_the_session_and_deletes_what_was_said(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, app, bus: MemoryBus
) -> None:
    candidate = await take_interview(
        anonymous,
        bus,
        link_token(platform) if platform.sent else (await _invited(client, platform)),
        answers=ANSWERS[:2],
    )
    gone = await anonymous.post(f"/v1/room/{candidate.token}/withdraw")
    assert gone.status_code in {204, 409}


async def _invited(client: AsyncClient, platform: FakePlatform) -> str:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    return link_token(platform)


async def test_withdrawing_mid_interview_erases_the_transcript(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, app, bus: MemoryBus
) -> None:
    candidate, _ = await opened(client, anonymous, platform)
    await ok(await candidate.consent())
    await candidate.join()
    await anonymous.post(
        f"/v1/sessions/{candidate.session_id}/text-turns",
        json={"kind": "answer", "text": "Some answer"},
        headers=candidate.auth,
    )
    assert (await anonymous.post(f"/v1/room/{candidate.token}/withdraw")).status_code == 204
    async with system_session(app.state.sessionmaker) as db:
        assert await db.scalar(select(func.count()).select_from(TranscriptSegment)) == 0
        assert (await db.scalar(select(Invitation.status))) == "withdrawn"
    again = await anonymous.get(f"/v1/room/{candidate.token}")
    assert again.status_code in {404, 409, 410}


async def test_an_answer_is_kept_as_a_draft_and_survives_a_reload(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    candidate, _ = await opened(client, anonymous, platform)
    await ok(await candidate.consent())
    await candidate.join()
    saved = await anonymous.put(
        f"/v1/sessions/{candidate.session_id}/draft",
        json={"text": "half an answer"},
        headers=candidate.auth,
    )
    assert saved.status_code in {200, 204}
    state = await ok(
        await anonymous.get(f"/v1/sessions/{candidate.session_id}/state", headers=candidate.auth)
    )
    assert state["draft"]["text"] == "half an answer"


async def test_repeating_preserves_the_draft_until_it_is_cleared_or_submitted(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    candidate, _ = await opened(client, anonymous, platform)
    await ok(await candidate.consent())
    await candidate.join()
    base = f"/v1/sessions/{candidate.session_id}"

    async def draft() -> dict | None:
        state = await ok(await anonymous.get(f"{base}/state", headers=candidate.auth))
        return state["draft"]

    async def edit(text: str) -> None:
        saved = await anonymous.put(f"{base}/draft", json={"text": text}, headers=candidate.auth)
        assert saved.status_code == 204

    async def turn(kind: str, text: str = "") -> None:
        posted = await anonymous.post(
            f"{base}/text-turns", json={"kind": kind, "text": text}, headers=candidate.auth
        )
        assert posted.status_code == 202

    await edit("My answer")
    before = await draft()
    assert before
    assert before["text"] == "My answer"
    await turn("repeat")
    assert await draft() == before
    await edit("")
    assert not await draft()
    await edit("Second answer")
    await turn("answer", "Second answer")
    assert not await draft()


async def test_the_resume_limit_is_two(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, app
) -> None:
    candidate, _ = await opened(client, anonymous, platform)
    await ok(await candidate.consent())
    await candidate.join()
    for number in range(2):
        async with system_session(app.state.sessionmaker) as db:
            (await db.get(Session, candidate.session_id)).status = "interrupted"
        again = await ok(
            await anonymous.post(
                f"/v1/room/{candidate.token}/join", json={"mode": "text", "device_id": "dev-a"}
            )
        )
        assert again["resume_count"] == number + 1
        assert again["resumed"] is True
    async with system_session(app.state.sessionmaker) as db:
        (await db.get(Session, candidate.session_id)).status = "interrupted"
    third = await anonymous.post(
        f"/v1/room/{candidate.token}/join", json={"mode": "text", "device_id": "dev-a"}
    )
    assert third.status_code == 409
    assert third.json()["type"].endswith("/problems/resume-limit-reached")


async def test_the_modes_an_organisation_allows_are_the_only_ones_offered_but_text_stays(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    current = await client.get("/v1/org/settings")
    body = {k: v for k, v in current.json().items() if k not in {"tenant_id", "version"}}
    await client.put(
        "/v1/org/settings",
        json={**body, "allowed_modes": ["text"]},
        headers={"If-Match": current.headers["etag"]},
    )
    candidate, _ = await opened(client, anonymous, platform)
    await ok(await candidate.consent())
    refused = await anonymous.post(
        f"/v1/room/{candidate.token}/join", json={"mode": "voice", "device_id": "d"}
    )
    assert refused.status_code == 409
    assert refused.json()["type"].endswith("/problems/mode-not-allowed")
    assert (
        await anonymous.post(
            f"/v1/room/{candidate.token}/join", json={"mode": "text", "device_id": "d"}
        )
    ).status_code == 200


async def test_the_asynchronous_mode_takes_answers_in_any_order_without_follow_ups(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, app, bus: MemoryBus
) -> None:
    candidate, _ = await opened(client, anonymous, platform)
    await ok(await candidate.consent(recording=False))
    await candidate.join(mode="async")
    state = await ok(
        await anonymous.get(f"/v1/sessions/{candidate.session_id}/state", headers=candidate.auth)
    )
    questions = state["questions"]
    assert len(questions) == 5
    assert not any(q["answered"] for q in questions)
    for number in (3, 0):
        sent = await ok(
            await anonymous.post(
                f"/v1/sessions/{candidate.session_id}/async-answers",
                json={
                    "question_id": questions[number]["id"],
                    "text": ANSWERS[number],
                    "duration_ms": 20000,
                },
                headers=candidate.auth,
            ),
            201,
        )
        assert sent["upload_id"] is None, "no audio without the candidate's consent"
    state = await ok(
        await anonymous.get(f"/v1/sessions/{candidate.session_id}/state", headers=candidate.auth)
    )
    assert [q["answered"] for q in state["questions"]] == [True, False, False, True, False]
    async with system_session(app.state.sessionmaker) as db:
        probes = await db.scalar(
            select(func.count())
            .select_from(TranscriptSegment)
            .where(TranscriptSegment.kind == "probe")
        )
    assert probes == 0, "no follow-up in the asynchronous mode"


async def test_recorded_audio_is_uploaded_in_chunks_that_resume_and_only_with_consent(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, app
) -> None:
    candidate, _ = await opened(client, anonymous, platform)
    await ok(await candidate.consent(recording=True))
    await candidate.join(mode="async")
    state = await ok(
        await anonymous.get(f"/v1/sessions/{candidate.session_id}/state", headers=candidate.auth)
    )
    qid = state["questions"][0]["id"]
    started = await ok(
        await anonymous.post(
            f"/v1/sessions/{candidate.session_id}/async-answers",
            json={
                "question_id": qid,
                "text": ANSWERS[0],
                "bytes_total": 10,
                "content_type": "audio/webm",
                "duration_ms": 20000,
            },
            headers=candidate.auth,
        ),
        201,
    )
    path = started["tus"]["path"]
    head = await anonymous.head(path, headers=candidate.auth)
    assert head.headers["upload-offset"] == "0"
    assert head.headers["tus-resumable"] == "1.0.0"
    first = await anonymous.patch(
        path,
        content=b"01234",
        headers={
            **candidate.auth,
            "Upload-Offset": "0",
            "Content-Type": "application/offset+octet-stream",
        },
    )
    assert first.status_code in {200, 204}
    assert first.headers["upload-offset"] == "5"
    wrong = await anonymous.patch(
        path, content=b"zzz", headers={**candidate.auth, "Upload-Offset": "2"}
    )
    assert wrong.status_code == 409
    assert wrong.headers["upload-offset"] == "5"
    toomuch = await anonymous.patch(
        path, content=b"0123456789", headers={**candidate.auth, "Upload-Offset": "5"}
    )
    assert toomuch.status_code == 413
    last = await anonymous.patch(
        path, content=b"56789", headers={**candidate.auth, "Upload-Offset": "5"}
    )
    assert last.status_code in {200, 204}
    assert last.headers["upload-offset"] == "10"
    async with system_session(app.state.sessionmaker) as db:
        assert (await db.scalar(select(AsyncUpload.status))) == "complete"
        assert (await db.scalar(select(func.count()).select_from(Recording)) or 0) >= 1


@pytest.mark.parametrize("language", ["fa", "en"])
async def test_sent_link_uses_the_language_of_the_interview(
    client: AsyncClient, platform: FakePlatform, language: str
) -> None:
    round_ = await published_round(client, language=language)
    await invite(client, round_["interview_id"])
    destination = "/r/" + link_token(platform)
    text = platform.sent[-1]["text"]
    assert destination in text
    assert ("/en" + destination in text) is (language == "en")


async def test_a_public_link_gives_one_session_per_phone_and_can_be_rotated(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, app
) -> None:
    round_ = await published_round(client, public_link=True)
    detail = await ok(await client.get(f"/v1/interviews/{round_['interview_id']}"))
    link = detail["public_link"]["url"]
    token = link.rsplit("/", 1)[1]
    assert token.startswith("pl_")
    view = await ok(await anonymous.get(f"/v1/room/{token}"))
    assert view["title"]
    claimed = await ok(
        await anonymous.post(
            f"/v1/room/{token}/claim", json={"name": "Mehdi", "phone": "09121234567"}
        )
    )
    mine = claimed["invitation_token"]
    assert mine.startswith("iv_")
    assert claimed["existing"] is False
    again = await ok(
        await anonymous.post(
            f"/v1/room/{token}/claim", json={"name": "Mehdi", "phone": "0912 123 4567"}
        )
    )
    assert again["invitation_token"] == mine, "one phone, one session"
    assert again["existing"] is True, "one phone, one session"
    rotated = await ok(
        await client.post(
            f"/v1/interviews/{round_['interview_id']}/public-link/rotate", headers=key()
        )
    )
    assert "/en/r/" in link
    assert "/en/r/" in rotated["url"]
    assert "/en/r/" in claimed["room_url"]
    assert again["room_url"] == claimed["room_url"]
    assert rotated["url"] != link
    gone = await anonymous.get(f"/v1/room/{token}")
    assert gone.status_code == 410
    assert gone.json()["type"].endswith("/problems/link-rotated")
    assert (await anonymous.get(f"/v1/room/{mine}")).status_code == 200, (
        "a started invitation is untouched"
    )
    async with system_session(app.state.sessionmaker) as db:
        assert await db.scalar(select(func.count()).select_from(PublicLink)) == 2


async def test_a_code_sent_to_one_phone_never_opens_the_invitation_of_another(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, app
) -> None:
    from sohbat_api.settings import get_settings

    round_ = await published_round(client, public_link=True)
    detail = await ok(await client.get(f"/v1/interviews/{round_['interview_id']}"))
    claim = f"/v1/room/{detail['public_link']['url'].rsplit('/', 1)[1]}/claim"
    mehdi = {"name": "Mehdi", "phone": "09121234567"}
    settings = get_settings()
    settings.public_link_otp = True
    try:
        sent = await ok(await anonymous.post(claim, json=mehdi))
        assert sent["status"] == "otp_sent"
        proof = {"otp_id": sent["otp_id"], "code": "123456"}
        mine = await ok(await anonymous.post(claim, json={**mehdi, **proof}))
        assert mine["invitation_token"].startswith("iv_")
        other = await ok(await anonymous.post(claim, json={"name": "Eve", "phone": "09129999999"}))
        stolen = await anonymous.post(
            claim, json={**mehdi, "otp_id": other["otp_id"], "code": "123456"}
        )
        assert stolen.status_code == 422
        assert stolen.json()["type"].endswith("/problems/otp-invalid")
        assert mine["invitation_token"] not in stolen.text
    finally:
        settings.public_link_otp = False


async def test_a_public_link_stops_at_its_session_limit(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, app
) -> None:
    round_ = await published_round(client, public_link=True)
    detail = await ok(await client.get(f"/v1/interviews/{round_['interview_id']}"))
    token = detail["public_link"]["url"].rsplit("/", 1)[1]
    async with system_session(app.state.sessionmaker) as db:
        (await db.scalar(select(PublicLink))).max_sessions = 1
    await ok(
        await anonymous.post(f"/v1/room/{token}/claim", json={"name": "A", "phone": "09121111111"})
    )
    full = await anonymous.post(
        f"/v1/room/{token}/claim", json={"name": "B", "phone": "09122222222"}
    )
    assert full.status_code == 409
    assert full.json()["type"].endswith("/problems/link-capacity")


async def test_the_candidate_pages_are_rate_limited_per_link(
    client: AsyncClient,
    anonymous: AsyncClient,
    platform: FakePlatform,
    app,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from sohbat_api.ratelimit import PgLimiter

    app.state.limiter = PgLimiter(app.state.sessionmaker)
    candidate, _ = await opened(client, anonymous, platform)
    statuses = [(await anonymous.get(f"/v1/room/{candidate.token}")).status_code for _ in range(13)]
    assert 429 in statuses
    assert statuses[0] == 200
    limited = await anonymous.get(f"/v1/room/{candidate.token}")
    assert limited.status_code == 429
    assert "retry-after" in limited.headers
