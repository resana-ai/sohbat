"""Speech (ASR and TTS) behind a port.

Core's AI API offers speech to text (``/platform/v1/ai/audio/transcriptions``) but no synthesis and
no streaming. The product therefore runs end to end in text mode, with the room using the browser's
own speech recognition and synthesis where available (clearly marked); these ports are what the
conductor and the asynchronous mode call. :class:`CoreSpeech` stays off
(``SOHBAT_SPEECH_ENABLED=false``) until a deployment wants uploaded answers transcribed by Core.
Nothing here talks to a speech or model provider directly.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

from sohbat_common.coreclient import CoreClient, CoreError


class SpeechUnavailable(Exception):  # noqa: N818
    """No speech service: callers fall back to text (the room's browser speech or typing)."""


@dataclass(frozen=True, slots=True)
class Transcript:
    text: str
    confidence: float | None
    start_ms: int
    end_ms: int
    final: bool


@dataclass(frozen=True, slots=True)
class Audio:
    key: str  # object key in S3 (prebuilt) or "" for a stream
    content_type: str
    data: bytes


class Asr(Protocol):
    def stream(
        self, audio: AsyncIterator[bytes], *, language: str
    ) -> AsyncIterator[Transcript]: ...
    async def transcribe(self, data: bytes, *, content_type: str, language: str) -> Transcript: ...


class Tts(Protocol):
    async def synthesize(self, text: str, *, language: str, slow: bool = False) -> Audio: ...


class NoSpeech:
    """The default: every call says speech is unavailable, so the room stays in text mode."""

    async def transcribe(self, data: bytes, *, content_type: str, language: str) -> Transcript:
        raise SpeechUnavailable("speech is not enabled")

    def stream(self, audio: AsyncIterator[bytes], *, language: str) -> AsyncIterator[Transcript]:
        raise SpeechUnavailable("speech is not enabled")

    async def synthesize(self, text: str, *, language: str, slow: bool = False) -> Audio:
        raise SpeechUnavailable("speech is not enabled")


class CoreSpeech:
    """Core's ``/platform/v1/ai/audio/transcriptions`` (speech to text, multipart).

    Core has no speech synthesis: the interviewer's voice is the room's browser voice, or audio
    prebuilt when a Kit is published once a voice exists (``docs/integration-requests.md``)."""

    def __init__(self, client: CoreClient) -> None:
        self._client = client

    async def transcribe(self, data: bytes, *, content_type: str, language: str) -> Transcript:
        try:
            body = await self._client.request(
                "POST",
                "/ai/audio/transcriptions",
                files={"file": ("answer", data, content_type)},
                data={"language": language},
                timeout=60,
            )
        except CoreError as exc:
            raise SpeechUnavailable(str(exc)) from exc
        return Transcript(
            text=str(body["text"]),
            confidence=None,  # Core does not return one: the reviewer hears the clip instead
            start_ms=0,
            end_ms=0,
            final=True,
        )

    async def stream(
        self, audio: AsyncIterator[bytes], *, language: str
    ) -> AsyncIterator[Transcript]:
        raise SpeechUnavailable("streaming speech to text is not offered by Core")
        yield  # pragma: no cover - makes this an async generator

    async def synthesize(self, text: str, *, language: str, slow: bool = False) -> Audio:
        raise SpeechUnavailable("Core offers no speech synthesis: the room reads aloud itself")
