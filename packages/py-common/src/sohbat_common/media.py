"""The media plane of an interview room: LiveKit rooms, least-privilege tokens, recording rules.

Adapted from the realtime module of Resana Core's ``realtime`` line (``livekit.py`` and
``rules.py``), reduced to what an interview needs: **audio only** (a candidate's microphone and a
data channel for captions; never a camera, never a screen), a token for exactly one room, and a
recording that exists only when every person in the room said yes. Nothing here analyses the
audio: speech becomes text elsewhere, and only text goes to the evaluator (spec §10.5).

The text transport needs none of this. LiveKit is optional: ``SOHBAT_LIVEKIT_URL`` and the key and
secret switch it on, and every function that needs the SDK imports it when called.
"""

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Literal

ATTR_ROLE = "resana.role"
ATTR_SESSION = "sohbat.session"
ATTR_RECORDING = "resana.consent.recording"
ATTR_AI = "resana.consent.ai_processing"
DATA_TOPIC = "sohbat"  # the data channel topic of captions and "my answer is finished"

Role = Literal["candidate", "conductor", "observer"]


class MediaUnavailable(Exception):  # noqa: N818
    """LiveKit is not configured or did not answer; the room falls back to text."""


@dataclass(frozen=True, slots=True)
class Grant:
    can_publish: bool
    sources: tuple[str, ...]
    can_subscribe: bool
    can_publish_data: bool
    hidden: bool = False


def grant_for(role: Role) -> Grant:
    """Least privilege: the candidate speaks and listens, the conductor speaks (and captions),
    an observer only listens. Nobody publishes video or a screen in an interview."""
    if role == "candidate":
        return Grant(True, ("microphone",), True, True)
    if role == "conductor":
        return Grant(True, ("microphone",), True, True)
    if role == "observer":
        return Grant(False, (), True, False, hidden=True)
    raise ValueError(f"unknown role {role}")


@dataclass(frozen=True, slots=True)
class Presence:
    """One person in the room (the conductor and the recorder are not people)."""

    role: str
    recording_consent: bool


def recording_allowed(requested: bool, present: list[Presence]) -> bool:
    """Record only when the interview asked for it and every person present said yes; an empty
    room is never recorded (spec §10.2: no consent, no recording, no object in S3)."""
    people = [p for p in present if p.role not in {"conductor", "recorder"}]
    return bool(requested and people and all(p.recording_consent for p in people))


def room_name(session_id: str) -> str:
    return f"sohbat-{session_id}"


@dataclass(frozen=True, slots=True)
class MediaConfig:
    url: str | None  # where this product calls LiveKit's server API (http://livekit:7880)
    public_url: str | None  # the wss:// address browsers connect to
    api_key: str | None
    api_secret: str | None
    token_seconds: int = 600
    empty_timeout_seconds: int = 120  # a room nobody is in goes away
    departure_timeout_seconds: int = 30
    request_timeout_seconds: float = 8.0

    @property
    def enabled(self) -> bool:
        return bool(self.url and self.api_key and self.api_secret)

    @property
    def signal_url(self) -> str:
        """Where a service inside the cluster connects as a participant (the server address as ws)."""
        return (self.url or "").replace("https://", "wss://", 1).replace("http://", "ws://", 1)

    @property
    def browser_url(self) -> str:
        if self.public_url:
            return self.public_url
        url = self.url or ""
        return url.replace("https://", "wss://", 1).replace("http://", "ws://", 1)


def participant_token(
    cfg: MediaConfig,
    *,
    session_id: str,
    identity: str,
    name: str,
    role: Role,
    recording_consent: bool = False,
    ai_consent: bool = True,
    ttl_seconds: int | None = None,
) -> str:
    """A token for exactly one room with the grants of the role and nothing else: no room
    creation, listing, admin, recording or metadata updates."""
    if not cfg.enabled:
        raise MediaUnavailable("LiveKit is not configured")
    from livekit import api as lk

    grant = grant_for(role)
    video = lk.VideoGrants(
        room_join=True,
        room=room_name(session_id),
        can_publish=grant.can_publish,
        can_publish_sources=list(grant.sources) if grant.can_publish else [],
        can_subscribe=grant.can_subscribe,
        can_publish_data=grant.can_publish_data,
        can_update_own_metadata=False,
        hidden=grant.hidden or None,
    )
    return (
        lk.AccessToken(cfg.api_key, cfg.api_secret)
        .with_identity(identity)
        .with_name(name)
        .with_grants(video)
        .with_attributes(
            {
                ATTR_ROLE: role,
                ATTR_SESSION: session_id,
                ATTR_RECORDING: "true" if recording_consent else "false",
                ATTR_AI: "true" if ai_consent else "false",
            }
        )
        .with_ttl(timedelta(seconds=ttl_seconds or cfg.token_seconds))
        .to_jwt()
    )


def verify_webhook(cfg: MediaConfig, body: bytes, authorization: str) -> dict[str, Any]:
    """Check the JWT LiveKit signs every webhook with (HS256, issuer = API key, the body's SHA-256)
    and return the event as a dictionary."""
    secret = cfg.api_secret
    if not cfg.enabled or not secret:  # never check a signature against a missing key
        raise MediaUnavailable("webhooks are not configured")
    import jwt

    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise MediaUnavailable("missing authorization")
    try:
        claims = jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            issuer=cfg.api_key,
            leeway=60,
            options={"require": ["exp", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise MediaUnavailable(f"invalid signature: {exc}") from exc
    try:
        expected = base64.b64decode(str(claims.get("sha256") or ""), validate=True)
    except ValueError as exc:
        raise MediaUnavailable("malformed body hash") from exc
    if not expected or not hmac.compare_digest(hashlib.sha256(body).digest(), expected):
        raise MediaUnavailable("body hash mismatch")
    try:
        event = json.loads(body)
    except ValueError as exc:
        raise MediaUnavailable("malformed event") from exc
    if not isinstance(event, dict):
        raise MediaUnavailable("malformed event")
    return event


@dataclass(frozen=True, slots=True)
class S3Target:
    bucket: str
    region: str
    endpoint: str | None
    access_key: str
    secret_key: str


class Media:
    """The server API of LiveKit as this product uses it: rooms and audio-only egress."""

    def __init__(self, cfg: MediaConfig) -> None:
        self.cfg = cfg
        self._api: Any | None = None

    async def _client(self) -> Any:
        if not self.cfg.enabled:
            raise MediaUnavailable("LiveKit is not configured")
        if self._api is None:
            import aiohttp
            from livekit import api as lk

            self._api = lk.LiveKitAPI(
                self.cfg.url,
                self.cfg.api_key,
                self.cfg.api_secret,
                timeout=aiohttp.ClientTimeout(total=self.cfg.request_timeout_seconds),
            )
        return self._api

    async def aclose(self) -> None:
        if self._api is not None:
            await self._api.aclose()
            self._api = None

    async def ensure_room(self, session_id: str, *, max_participants: int = 4) -> str:
        """Create the room (idempotent in LiveKit: an existing room is returned)."""
        from livekit import api as lk

        client = await self._client()
        try:
            room = await client.room.create_room(
                lk.CreateRoomRequest(
                    name=room_name(session_id),
                    empty_timeout=self.cfg.empty_timeout_seconds,
                    departure_timeout=self.cfg.departure_timeout_seconds,
                    max_participants=max_participants,  # the candidate, the conductor, the recorder
                    metadata=json.dumps({"session": session_id}, separators=(",", ":")),
                )
            )
        except Exception as exc:
            raise MediaUnavailable(str(exc) or exc.__class__.__name__) from exc
        return str(room.sid)

    async def delete_room(self, session_id: str) -> None:
        from livekit import api as lk

        client = await self._client()
        try:
            await client.room.delete_room(lk.DeleteRoomRequest(room=room_name(session_id)))
        except Exception as exc:
            if "not_found" in str(exc).lower() or "not found" in str(exc).lower():
                return
            raise MediaUnavailable(str(exc) or exc.__class__.__name__) from exc

    async def start_recording(self, session_id: str, *, filepath: str, s3: S3Target) -> str:
        """Audio only (Ogg/Opus) to the product's bucket. Callers check :func:`recording_allowed`
        first; this method does not know about consent."""
        from livekit import api as lk

        client = await self._client()
        output = lk.EncodedFileOutput(
            file_type=lk.EncodedFileType.OGG,
            filepath=filepath,
            disable_manifest=True,
            s3=lk.S3Upload(
                access_key=s3.access_key,
                secret=s3.secret_key,
                region=s3.region,
                endpoint=s3.endpoint or "",
                bucket=s3.bucket,
                force_path_style=bool(s3.endpoint),
            ),
        )
        try:
            info = await client.egress.start_room_composite_egress(
                lk.RoomCompositeEgressRequest(
                    room_name=room_name(session_id), audio_only=True, file_outputs=[output]
                )
            )
        except Exception as exc:
            raise MediaUnavailable(str(exc) or exc.__class__.__name__) from exc
        return str(info.egress_id)

    async def stop_recording(self, egress_id: str) -> None:
        from livekit import api as lk

        client = await self._client()
        try:
            await client.egress.stop_egress(lk.StopEgressRequest(egress_id=egress_id))
        except Exception as exc:
            text = str(exc).lower()
            if "not_found" in text or "not found" in text or "failed_precondition" in text:
                return
            raise MediaUnavailable(str(exc) or exc.__class__.__name__) from exc
