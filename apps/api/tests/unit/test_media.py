"""The media plane's rules: least-privilege tokens, recording only with every consent, signed hooks."""

import base64
import dataclasses
import hashlib
import json
import time

import jwt
import pytest

from sohbat_common.media import (
    DATA_TOPIC,
    MediaConfig,
    MediaUnavailable,
    Presence,
    grant_for,
    participant_token,
    recording_allowed,
    room_name,
    verify_webhook,
)

CFG = MediaConfig(url="http://livekit:7880", public_url=None, api_key="devkey", api_secret="s" * 40)


def claims(token: str) -> dict:
    return jwt.decode(
        token, CFG.api_secret or "", algorithms=["HS256"], options={"verify_aud": False}
    )


def test_a_candidate_may_speak_and_listen_but_never_show_a_camera_or_a_screen() -> None:
    grant = grant_for("candidate")
    assert grant.sources == ("microphone",)
    assert grant.can_publish
    assert grant.can_subscribe
    assert "camera" not in grant.sources
    assert "screen_share" not in grant.sources


def test_an_observer_only_listens_and_is_hidden() -> None:
    grant = grant_for("observer")
    assert not grant.can_publish
    assert not grant.can_publish_data
    assert grant.hidden


def test_the_token_is_for_one_room_with_nothing_else_allowed() -> None:
    token = participant_token(
        CFG,
        session_id="ses_1",
        identity="candidate-ses_1",
        name="candidate",
        role="candidate",
        recording_consent=False,
    )
    body = claims(token)
    video = body["video"]
    assert video["room"] == room_name("ses_1") == "sohbat-ses_1"
    assert video["roomJoin"] is True
    assert video["canPublishSources"] == ["microphone"]
    assert video["canPublishData"] is True
    assert not video.get("roomCreate")
    assert not video.get("roomAdmin")
    assert not video.get("roomRecord")
    assert video.get("canUpdateOwnMetadata") in (False, None)
    assert body["sub"] == "candidate-ses_1"
    assert body["iss"] == "devkey"
    assert body["attributes"]["resana.consent.recording"] == "false"
    assert body["exp"] - body["nbf"] <= 600, "a token only has to live long enough to connect"


def test_the_recording_attribute_follows_the_consent() -> None:
    token = participant_token(
        CFG, session_id="ses_1", identity="c", name="c", role="candidate", recording_consent=True
    )
    assert claims(token)["attributes"]["resana.consent.recording"] == "true"


def test_without_a_configured_server_there_is_no_token() -> None:
    off = MediaConfig(url=None, public_url=None, api_key=None, api_secret=None)
    assert not off.enabled
    with pytest.raises(MediaUnavailable):
        participant_token(off, session_id="s", identity="c", name="c", role="candidate")


def test_the_browser_address_is_derived_from_the_server_address() -> None:
    assert CFG.browser_url == "ws://livekit:7880"
    assert MediaConfig("https://rtc.example", None, "k", "s").browser_url == "wss://rtc.example"
    assert MediaConfig("http://x", "wss://public", "k", "s").browser_url == "wss://public"


@pytest.mark.parametrize(
    ("requested", "present", "allowed"),
    [
        (True, [Presence("candidate", True)], True),
        (True, [Presence("candidate", False)], False),
        (False, [Presence("candidate", True)], False),
        (True, [], False),
        (True, [Presence("candidate", True), Presence("interviewer", False)], False),
        (
            True,
            [
                Presence("candidate", True),
                Presence("conductor", False),
                Presence("recorder", False),
            ],
            True,
        ),
        (True, [Presence("conductor", True)], False),
    ],
)
def test_a_recording_exists_only_when_every_person_said_yes(
    requested: bool, present: list[Presence], allowed: bool
) -> None:
    assert recording_allowed(requested, present) is allowed


def signed(
    body: bytes,
    *,
    secret: str = CFG.api_secret or "",
    key: str = "devkey",
    hash_of: bytes | None = None,
) -> str:
    digest = base64.b64encode(
        hashlib.sha256(hash_of if hash_of is not None else body).digest()
    ).decode()
    return jwt.encode(
        {"iss": key, "exp": int(time.time()) + 60, "sha256": digest}, secret, algorithm="HS256"
    )


def test_a_signed_webhook_is_accepted() -> None:
    body = json.dumps({"event": "egress_ended", "egressInfo": {"egressId": "EG_1"}}).encode()
    event = verify_webhook(CFG, body, f"Bearer {signed(body)}")
    assert event["event"] == "egress_ended"


@pytest.mark.parametrize(
    "build",
    [
        lambda body: "",
        lambda body: "Bearer not-a-jwt",
        lambda body: signed(body, secret="x" * 40),
        lambda body: signed(body, key="otherkey"),
        lambda body: signed(body, hash_of=b"another body"),
    ],
)
def test_an_unsigned_or_forged_webhook_is_refused(build) -> None:
    body = b'{"event": "egress_ended"}'
    with pytest.raises(MediaUnavailable):
        verify_webhook(CFG, body, build(body))


@pytest.mark.parametrize("secret", [None, ""])
def test_without_a_key_of_ours_no_webhook_is_believed(secret: str | None) -> None:
    body = b'{"event": "egress_ended"}'
    with pytest.raises(MediaUnavailable, match="not configured"):
        verify_webhook(dataclasses.replace(CFG, api_secret=secret), body, f"Bearer {signed(body)}")


def test_the_data_channel_topic_is_the_products() -> None:
    assert DATA_TOPIC == "sohbat"
