"""Joining a voice interview: the media token, the recorder only with consent, and the fallbacks."""

import base64
import hashlib
import json
import time
from typing import Any

import jwt
import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select
from support import Candidate, invite, link_token, ok, published_round

from sohbat_api.db import system_session
from sohbat_api.models.sessions import Recording, Session
from sohbat_api.platform.fake import FakePlatform
from sohbat_common.media import MediaUnavailable

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

SECRET = "media-secret-media-secret-media-0000"


class FakeMedia:
    def __init__(self) -> None:
        self.rooms: list[str] = []
        self.started: list[str] = []
        self.stopped: list[str] = []
        self.deleted: list[str] = []
        self.down = False

    async def ensure_room(self, session_id: str, *, max_participants: int = 4) -> str:
        if self.down:
            raise MediaUnavailable("down")
        self.rooms.append(session_id)
        return "RM_1"

    async def start_recording(self, session_id: str, *, filepath: str, s3: Any) -> str:
        self.started.append(filepath)
        return f"EG_{len(self.started)}"

    async def stop_recording(self, egress_id: str) -> None:
        self.stopped.append(egress_id)

    async def delete_room(self, session_id: str) -> None:
        self.deleted.append(session_id)

    async def aclose(self) -> None:
        return None


@pytest.fixture
def media(app: Any) -> FakeMedia:
    fake = FakeMedia()
    app.state.media = fake
    app.state.settings.livekit_url = "http://livekit:7880"
    app.state.settings.livekit_public_url = "wss://rtc.example"
    app.state.settings.livekit_api_key = "devkey"
    app.state.settings.livekit_api_secret = SecretStr(SECRET)
    return fake


async def voice_candidate(
    client, anonymous, platform, *, recording: bool, mode: str = "voice"
) -> tuple[Candidate, dict]:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    candidate = Candidate(anonymous, link_token(platform))
    await candidate.open()
    await ok(await candidate.consent(recording=recording))
    joined = await candidate.join(mode=mode)
    return candidate, joined


async def test_a_voice_join_gets_a_one_room_audio_only_token(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, media: FakeMedia, app
) -> None:
    _, joined = await voice_candidate(client, anonymous, platform, recording=False)
    assert joined["transport"] == "livekit"
    lk = joined["livekit"]
    assert lk["url"] == "wss://rtc.example"
    assert lk["audio_only"] is True
    assert lk["recording"] is False
    body = jwt.decode(lk["token"], SECRET, algorithms=["HS256"], options={"verify_aud": False})
    assert body["video"]["room"] == lk["room"] == f"sohbat-{joined['session_id']}"
    assert body["video"]["canPublishSources"] == ["microphone"]
    assert media.rooms == [joined["session_id"]]
    assert media.started == [], "no recording consent: the recorder never started"


async def test_with_consent_the_recorder_starts_once_and_only_when_the_product_records(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, media: FakeMedia, app
) -> None:
    app.state.settings.livekit_recording = True
    candidate, joined = await voice_candidate(client, anonymous, platform, recording=True)
    assert joined["livekit"]["recording"] is True
    assert len(media.started) == 1
    assert media.started[0].endswith("/room.ogg")
    again = await ok(
        await anonymous.post(
            f"/v1/room/{candidate.token}/join", json={"mode": "voice", "device_id": "dev-a"}
        )
    )
    assert again["livekit"]["recording"] is True
    assert len(media.started) == 1, "a resume does not record twice"


async def test_when_the_product_does_not_record_nothing_starts_even_with_consent(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, media: FakeMedia
) -> None:
    _, joined = await voice_candidate(client, anonymous, platform, recording=True)
    assert joined["livekit"]["recording"] is False
    assert media.started == []


async def test_text_and_async_modes_never_touch_the_media_server(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, media: FakeMedia
) -> None:
    _, joined = await voice_candidate(client, anonymous, platform, recording=False, mode="text")
    assert joined["transport"] == "text"
    assert joined["livekit"] is None
    assert media.rooms == []


async def test_a_media_server_that_is_down_means_text_not_a_failed_interview(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, media: FakeMedia
) -> None:
    media.down = True
    candidate, joined = await voice_candidate(client, anonymous, platform, recording=True)
    assert joined["transport"] == "text"
    assert joined["livekit"] is None
    state = await ok(
        await anonymous.get(f"/v1/sessions/{candidate.session_id}/state", headers=candidate.auth)
    )
    assert state["status"] in {"waiting", "live"}


async def test_ending_the_interview_stops_the_recorder_and_closes_the_room(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, media: FakeMedia, app
) -> None:
    app.state.settings.livekit_recording = True
    candidate, joined = await voice_candidate(client, anonymous, platform, recording=True)
    assert (await candidate.end()).status_code == 200
    assert media.stopped == ["EG_1"]
    assert media.deleted == [joined["session_id"]]


def hook(event: dict, *, secret: str = SECRET, tamper: bool = False) -> tuple[bytes, dict]:
    body = json.dumps(event).encode()
    digest = base64.b64encode(hashlib.sha256(b"x" if tamper else body).digest()).decode()
    token = jwt.encode(
        {"iss": "devkey", "exp": int(time.time()) + 60, "sha256": digest}, secret, algorithm="HS256"
    )
    return body, {"Authorization": f"Bearer {token}", "Content-Type": "application/webhook+json"}


async def test_a_finished_recording_becomes_a_recording_of_the_session(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, media: FakeMedia, app
) -> None:
    app.state.settings.livekit_recording = True
    _candidate, joined = await voice_candidate(client, anonymous, platform, recording=True)
    key = f"org_test/rec/{joined['session_id']}/room.ogg"
    await app.state.blob.put(key, b"OggS", "audio/ogg")
    body, headers = hook(
        {
            "event": "egress_ended",
            "egressInfo": {
                "egressId": "EG_1",
                "fileResults": [{"filename": key, "size": 4, "duration": 61_000_000_000}],
            },
        }
    )
    assert (
        await anonymous.post("/v1/media/webhook", content=body, headers=headers)
    ).status_code == 204
    async with system_session(app.state.sessionmaker) as db:
        row = await db.scalar(select(Recording))
        assert row.s3_key == key
        assert row.duration_sec == 61
        assert row.kind == "interview"
        assert (await db.get(Session, joined["session_id"])).egress_id is None
    again = await anonymous.post("/v1/media/webhook", content=body, headers=headers)
    assert again.status_code == 204
    async with system_session(app.state.sessionmaker) as db:
        assert await db.scalar(select(func.count()).select_from(Recording)) == 1, (
            "a repeated hook adds nothing"
        )


async def test_a_forged_hook_is_refused_and_nothing_is_stored(
    client: AsyncClient, anonymous: AsyncClient, media: FakeMedia, app
) -> None:
    for kwargs in ({"secret": "x" * 40}, {"tamper": True}):
        body, headers = hook(
            {"event": "egress_ended", "egressInfo": {"egressId": "EG_1"}}, **kwargs
        )
        assert (
            await anonymous.post("/v1/media/webhook", content=body, headers=headers)
        ).status_code == 401
    assert (await anonymous.post("/v1/media/webhook", content=b"{}")).status_code == 401


async def test_a_recording_whose_consent_is_gone_is_deleted_at_once(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform, media: FakeMedia, app
) -> None:
    app.state.settings.livekit_recording = True
    _candidate, joined = await voice_candidate(client, anonymous, platform, recording=True)
    key = f"org_test/rec/{joined['session_id']}/room.ogg"
    await app.state.blob.put(key, b"OggS", "audio/ogg")
    async with system_session(app.state.sessionmaker) as db:
        (await db.get(Session, joined["session_id"])).recording_consent = False
    body, headers = hook(
        {
            "event": "egress_ended",
            "egressInfo": {"egressId": "EG_1", "fileResults": [{"filename": key}]},
        }
    )
    await anonymous.post("/v1/media/webhook", content=body, headers=headers)
    assert not await app.state.blob.exists(key)
    async with system_session(app.state.sessionmaker) as db:
        assert await db.scalar(select(func.count()).select_from(Recording)) == 0
