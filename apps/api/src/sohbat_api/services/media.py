"""The media plane of a session as the API drives it: the room, the candidate's token and the audio
recorder (spec §3 "اتاق مصاحبه و شبکه", §10.2).

LiveKit is optional. Without it (or when it does not answer) a candidate who chose voice simply
gets the text transport, with the browser's own speech where available, and the interview goes on.
The recorder starts only when the interview asks for recording and **every** person in the room
said yes; the recording row appears when LiveKit says the file is complete, and never otherwise.
"""

from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.models.sessions import Recording, Session
from sohbat_api.services.blob import BlobStore, key_for
from sohbat_api.services.common import now
from sohbat_api.settings import Settings
from sohbat_common.ids import new_id
from sohbat_common.media import (
    Media,
    MediaUnavailable,
    Presence,
    S3Target,
    participant_token,
    recording_allowed,
    room_name,
)

log = structlog.get_logger()
VOICE_MODES = {"voice", "audio_low"}


def build_media(settings: Settings) -> Media | None:
    cfg = settings.media
    return Media(cfg) if cfg.enabled else None


def recorder_target(settings: Settings) -> S3Target:
    return S3Target(
        bucket=settings.s3_bucket,
        region=settings.s3_region,
        endpoint=settings.livekit_egress_s3_endpoint or settings.s3_endpoint,
        access_key=settings.s3_access_key or "",
        secret_key=settings.s3_secret_key.get_secret_value(),
    )


def recording_key(sess: Session) -> str:
    """Where the egress writes: the same prefix the answer clips of the text mode use."""
    return key_for(sess.tenant_id, "rec", sess.id, "room.ogg")


async def join_room(
    media: Media | None, settings: Settings, sess: Session, *, mode: str, device_id: str
) -> dict[str, Any] | None:
    """What the candidate needs to connect, or ``None`` for the text transport.

    Returns ``{url, token, room, identity, audio_only, recording}``. Raises nothing: a media server
    that is down is a reason to offer text, not to fail the interview."""
    if media is None or mode not in VOICE_MODES:
        return None
    identity = f"candidate-{sess.id}"
    try:
        await media.ensure_room(sess.id)
        token = participant_token(
            settings.media,
            session_id=sess.id,
            identity=identity,
            name="candidate",
            role="candidate",
            recording_consent=sess.recording_consent,
        )
        recording = False
        if settings.livekit_recording and recording_allowed(
            True, [Presence("candidate", sess.recording_consent)]
        ):
            if sess.egress_id is None:
                sess.egress_id = await media.start_recording(
                    sess.id, filepath=recording_key(sess), s3=recorder_target(settings)
                )
            recording = True
    except MediaUnavailable as exc:
        log.warning("media_unavailable", session=sess.id, error=str(exc)[:200])
        return None
    sess.voice_source = "livekit"
    return {
        "url": settings.media.browser_url,
        "token": token,
        "room": room_name(sess.id),
        "identity": identity,
        "audio_only": True,
        "recording": recording,
    }


async def close_room(media: Media | None, sess: Session) -> None:
    """Best effort at the end of a session: the room goes and the recorder finishes its file."""
    if media is None or sess.voice_source != "livekit":
        return
    try:
        if sess.egress_id:
            await media.stop_recording(sess.egress_id)
        await media.delete_room(sess.id)
    except MediaUnavailable as exc:
        log.warning("media_close_failed", session=sess.id, error=str(exc)[:200])


async def on_event(
    session: AsyncSession, blob: BlobStore, settings: Settings, event: dict[str, Any]
) -> str:
    """One LiveKit webhook: a finished recording becomes a ``Recording`` of its session (only when
    the candidate consented, otherwise the file is deleted at once); everything else is noted.
    Returns what was done, for the log and the tests."""
    kind = str(event.get("event", ""))
    if kind != "egress_ended":
        return "ignored"
    info = event.get("egressInfo") or event.get("egress_info") or {}
    egress_id = str(info.get("egressId") or info.get("egress_id") or "")
    sess = await session.scalar(select(Session).where(Session.egress_id == egress_id))
    if sess is None or not egress_id:
        return "unknown"
    files = info.get("fileResults") or info.get("file_results") or []
    if not files:
        return "no-file"
    key = str(files[0].get("filename") or recording_key(sess))
    if not sess.recording_consent:
        await blob.delete(key)
        return "deleted-no-consent"
    seconds = (
        int(float(files[0].get("duration", 0)) / 1_000_000_000) if files[0].get("duration") else 0
    )
    session.add(
        Recording(
            id=new_id("rec"),
            tenant_id=sess.tenant_id,
            session_id=sess.id,
            kind="interview",
            s3_key=key,
            content_type="audio/ogg",
            bytes_total=int(files[0].get("size", 0) or 0),
            duration_sec=seconds,
            retention_until=sess.retention_until or now(),
        )
    )
    sess.egress_id = None
    return "recorded"
