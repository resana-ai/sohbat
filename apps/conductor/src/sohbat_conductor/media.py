"""The audio side of an interview: the candidate's voice in a LiveKit room becomes turns of text.

The pieces, from the wire to the engine:

- :class:`TurnDetector` is a local voice activity detector (CPU, no model): it cuts the candidate's
  audio into turns, a turn ending after 900 ms of silence (spec §3 "نوبت گفت‌وگو").
- :class:`MediaRoom` is the port to the media server. :class:`RtcRoom` implements it with the
  LiveKit client (an optional dependency); tests use a fake room.
- :class:`LiveKitTransport` is a :class:`~sohbat_conductor.transport.BusTransport` that also listens
  to the room: a finished turn goes to speech-to-text (Core's transcription endpoint) and arrives in
  the engine as an ``answer``, exactly as a typed one would; a data message "my answer is finished"
  ends the turn at once; what the interviewer says is mirrored as a caption on the data channel so
  the room can show it and speak it with the browser's voice (Core has no synthesis).

Only the **text** of what was said leaves this module for the interview. The audio is never
analysed for tone, emotion, accent or speed (spec §10.5), and when speech-to-text is unavailable the
room is told to carry on in text.
"""

import array
import asyncio
import contextlib
import io
import json
import math
import time
import wave
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol

import structlog

from sohbat_common.bus import Bus
from sohbat_common.media import DATA_TOPIC, MediaConfig, MediaUnavailable, participant_token
from sohbat_common.speech import Asr, SpeechUnavailable
from sohbat_conductor.engine import Inbound
from sohbat_conductor.transport import BusTransport

log = structlog.get_logger()
SILENCE_MS = 900  # the end of a turn
MIN_SPEECH_MS = 300  # shorter sounds (a cough, a click) are not a turn
MAX_TURN_MS = 180_000  # a turn is cut here and sent on
ENERGY_THRESHOLD = 450.0  # RMS of 16-bit samples that counts as speech


@dataclass(frozen=True, slots=True)
class AudioFrame:
    pcm: bytes  # signed 16-bit little-endian, mono
    sample_rate: int
    ts_ms: int  # since the session started

    @property
    def duration_ms(self) -> int:
        return round(1000 * len(self.pcm) / 2 / self.sample_rate)


@dataclass(frozen=True, slots=True)
class Utterance:
    pcm: bytes
    sample_rate: int
    start_ms: int
    end_ms: int


def rms(pcm: bytes) -> float:
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


class TurnDetector:
    """Voice activity detection by frame energy, with a hangover: speech, then silence."""

    def __init__(
        self,
        *,
        silence_ms: int = SILENCE_MS,
        min_speech_ms: int = MIN_SPEECH_MS,
        threshold: float = ENERGY_THRESHOLD,
        max_turn_ms: int = MAX_TURN_MS,
    ) -> None:
        self.silence_ms, self.min_speech_ms = silence_ms, min_speech_ms
        self.threshold, self.max_turn_ms = threshold, max_turn_ms
        self._pcm = bytearray()
        self._rate = 16000
        self._start = 0
        self._speech_ms = 0
        self._quiet_ms = 0
        self.speaking = False

    def feed(self, frame: AudioFrame) -> list[Utterance]:
        """Take one frame; returns the turns that ended with it (usually none, sometimes one)."""
        loud = rms(frame.pcm) >= self.threshold
        out: list[Utterance] = []
        if loud:
            if not self.speaking:
                self.speaking, self._start, self._rate = True, frame.ts_ms, frame.sample_rate
                self._pcm.clear()
                self._speech_ms = self._quiet_ms = 0
            self._speech_ms += frame.duration_ms
            self._quiet_ms = 0
        elif self.speaking:
            self._quiet_ms += frame.duration_ms
        if self.speaking:
            self._pcm.extend(frame.pcm)
            ended = self._quiet_ms >= self.silence_ms
            too_long = frame.ts_ms + frame.duration_ms - self._start >= self.max_turn_ms
            if ended or too_long:
                done = self._finish(frame.ts_ms + frame.duration_ms)
                if done:
                    out.append(done)
        return out

    def flush(self, ts_ms: int) -> Utterance | None:
        """The candidate pressed "my answer is finished": the turn ends now."""
        return self._finish(ts_ms) if self.speaking else None

    def _finish(self, end_ms: int) -> Utterance | None:
        spoke = self._speech_ms
        pcm = bytes(self._pcm)
        start = self._start
        self.speaking = False
        self._pcm.clear()
        self._speech_ms = self._quiet_ms = 0
        if spoke < self.min_speech_ms:
            return None
        return Utterance(pcm, self._rate, start, end_ms)


def wav_bytes(pcm: bytes, sample_rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(sample_rate)
        out.writeframes(pcm)
    return buffer.getvalue()


class MediaRoom(Protocol):
    """What the transport needs from a media server."""

    def frames(self) -> AsyncIterator[AudioFrame]: ...
    def messages(self) -> AsyncIterator[dict[str, Any]]: ...
    async def send(self, message: dict[str, Any]) -> None: ...
    async def candidate_present(self) -> bool: ...
    async def close(self) -> None: ...


class LiveKitTransport(BusTransport):
    """Text and control over the session bus, plus the candidate's voice from the room."""

    def __init__(
        self,
        bus: Bus,
        session_id: str,
        room: MediaRoom,
        asr: Asr,
        *,
        language: str,
        cursor: str = "0-0",
        t0: float | None = None,
        detector: TurnDetector | None = None,
    ) -> None:
        super().__init__(bus, session_id, cursor=cursor, t0=t0)
        self.room, self.asr, self.language = room, asr, language
        self.detector = detector or TurnDetector()
        self._heard: asyncio.Queue[Inbound] = asyncio.Queue()
        self._tasks: list[asyncio.Task[None]] = []
        self._speech_down = False
        self.ai_speaking = False

    async def start(self) -> None:
        self._tasks = [
            asyncio.create_task(self._listen()),
            asyncio.create_task(self._control()),
        ]

    async def receive(self, block_ms: int) -> list[Inbound]:
        typed = await super().receive(min(block_ms, 200))
        out = list(typed)
        with contextlib.suppress(asyncio.TimeoutError):
            first = await asyncio.wait_for(
                self._heard.get(), timeout=max(block_ms - 200, 50) / 1000
            )
            out.append(first)
        while not self._heard.empty():
            out.append(self._heard.get_nowait())
        return out

    async def send(self, event: dict[str, Any]) -> None:
        await super().send(event)  # the room app shows it, and speaks it with the browser's voice
        self.ai_speaking = event.get("type") == "say"
        text = str(event.get("text") or "")
        if text:
            await self._to_room({"t": "caption", "role": event.get("role"), "text": text})

    async def room_alive(self) -> bool:
        return await super().room_alive() or await self.room.candidate_present()

    async def close(self) -> None:
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        await self.room.close()

    async def _to_room(self, message: dict[str, Any]) -> None:
        try:
            await self.room.send({"topic": DATA_TOPIC, **message})
        except Exception as exc:
            log.warning("room_send_failed", session=self.session_id, error=type(exc).__name__)

    async def _listen(self) -> None:
        was_speaking = False
        async for frame in self.room.frames():
            for utterance in self.detector.feed(frame):
                await self._transcribe(utterance)
            if self.detector.speaking and not was_speaking and self.ai_speaking:
                await self._to_room({"t": "barge_in"})  # the browser stops its voice at once
            was_speaking = self.detector.speaking

    async def _control(self) -> None:
        async for message in self.room.messages():
            if message.get("t") == "answer_done":
                utterance = self.detector.flush(self.clock_ms())
                if utterance is not None:
                    await self._transcribe(utterance)

    async def _transcribe(self, utterance: Utterance) -> None:
        if self._speech_down:
            return
        try:
            heard = await self.asr.transcribe(
                wav_bytes(utterance.pcm, utterance.sample_rate),
                content_type="audio/wav",
                language=self.language,
            )
        except SpeechUnavailable:
            self._speech_down = True
            log.warning("asr_unavailable", session=self.session_id)
            await super().send({"type": "status", "status": "text_fallback"})
            await self._to_room({"t": "notice", "code": "asr_unavailable"})
            return
        text = heard.text.strip()
        if not text:
            return
        await self._heard.put(
            Inbound(
                t="answer",
                text=text,
                source="asr",
                confidence=heard.confidence,
                duration_ms=utterance.end_ms - utterance.start_ms,
                ts=self.clock_ms(),
            )
        )


class RtcRoom:  # pragma: no cover - needs the LiveKit client library and a media server
    """:class:`MediaRoom` over ``livekit.rtc``: subscribes to the candidate's microphone and reads
    and writes the data channel. Install the ``livekit`` extra of this package to use it."""

    def __init__(self, cfg: MediaConfig, session_id: str) -> None:
        try:
            from livekit import rtc  # type: ignore[attr-defined]  # an optional extra
        except ImportError as exc:
            raise MediaUnavailable("install the 'livekit' extra of sohbat-conductor") from exc
        self._rtc = rtc
        self._cfg, self._session_id = cfg, session_id
        self._room = rtc.Room()
        self._frames: asyncio.Queue[AudioFrame | None] = asyncio.Queue(maxsize=500)
        self._messages: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._t0 = time.time()
        self._streams: list[asyncio.Task[None]] = []

    async def connect(self) -> None:
        rtc = self._rtc
        token = participant_token(
            self._cfg,
            session_id=self._session_id,
            identity=f"conductor-{self._session_id}",
            name="interviewer",
            role="conductor",
        )

        @self._room.on("track_subscribed")  # type: ignore[untyped-decorator]
        def on_track(track: Any, publication: Any, participant: Any) -> None:
            if track.kind == rtc.TrackKind.KIND_AUDIO:
                self._streams.append(asyncio.create_task(self._pump(track)))

        @self._room.on("data_received")  # type: ignore[untyped-decorator]
        def on_data(packet: Any) -> None:
            try:
                self._messages.put_nowait(json.loads(bytes(packet.data)))
            except ValueError:
                return

        try:
            await self._room.connect(self._cfg.signal_url, token)
        except Exception as exc:
            raise MediaUnavailable(str(exc)) from exc

    async def _pump(self, track: Any) -> None:
        stream = self._rtc.AudioStream(track, sample_rate=16000, num_channels=1)
        async for event in stream:
            frame = event.frame
            ts = int((time.time() - self._t0) * 1000)
            with contextlib.suppress(asyncio.QueueFull):
                self._frames.put_nowait(AudioFrame(bytes(frame.data), frame.sample_rate, ts))
        await self._frames.put(None)

    async def frames(self) -> AsyncIterator[AudioFrame]:
        while (frame := await self._frames.get()) is not None:
            yield frame

    async def messages(self) -> AsyncIterator[dict[str, Any]]:
        while True:
            yield await self._messages.get()

    async def send(self, message: dict[str, Any]) -> None:
        topic = str(message.pop("topic", DATA_TOPIC))
        await self._room.local_participant.publish_data(
            json.dumps(message, ensure_ascii=False).encode(), reliable=True, topic=topic
        )

    async def candidate_present(self) -> bool:
        return any(
            p.identity.startswith("candidate-") for p in self._room.remote_participants.values()
        )

    async def close(self) -> None:
        for task in self._streams:
            task.cancel()
        await self._room.disconnect()
