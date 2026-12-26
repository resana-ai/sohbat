"""The candidate's voice becomes turns of text: detection, speech-to-text, barge-in and fallbacks."""

import array
import asyncio
import math
from collections.abc import AsyncIterator
from typing import Any, cast

import pytest

from sohbat_common.bus import MemoryBus
from sohbat_common.speech import SpeechUnavailable, Transcript
from sohbat_conductor.media import (
    AudioFrame,
    LiveKitTransport,
    TurnDetector,
    rms,
    wav_bytes,
)
from sohbat_conductor.session import SessionRunner
from sohbat_conductor.settings import Settings
from sohbat_conductor.transport import BusTransport

pytestmark = pytest.mark.anyio
RATE = 16000


def tone(ms: int, ts: int, amplitude: int = 4000) -> AudioFrame:
    samples = array.array(
        "h",
        (int(amplitude * math.sin(2 * math.pi * 220 * i / RATE)) for i in range(RATE * ms // 1000)),
    )
    return AudioFrame(samples.tobytes(), RATE, ts)


def silence(ms: int, ts: int) -> AudioFrame:
    return AudioFrame(bytes(RATE * ms // 1000 * 2), RATE, ts)


def run(detector: TurnDetector, spec: list[tuple[str, int]]) -> list:
    out, ts = [], 0
    for kind, ms in spec:
        for _ in range(ms // 20):
            frame = (tone if kind == "speech" else silence)(20, ts)
            out += detector.feed(frame)
            ts += 20
    return out


def test_energy_separates_speech_from_silence() -> None:
    assert rms(tone(20, 0).pcm) > 1000
    assert rms(silence(20, 0).pcm) == 0.0
    assert rms(b"") == 0.0


def test_a_turn_ends_after_900_milliseconds_of_silence() -> None:
    turns = run(TurnDetector(), [("silence", 200), ("speech", 2000), ("silence", 880)])
    assert turns == [], "880 ms is not yet the end"
    turns = run(TurnDetector(), [("silence", 200), ("speech", 2000), ("silence", 900)])
    assert len(turns) == 1
    assert turns[0].start_ms == 200
    assert 2900 <= turns[0].end_ms <= 3100


def test_a_pause_inside_an_answer_does_not_end_it() -> None:
    turns = run(
        TurnDetector(), [("speech", 1000), ("silence", 600), ("speech", 1000), ("silence", 1000)]
    )
    assert len(turns) == 1
    assert turns[0].end_ms - turns[0].start_ms >= 2500


def test_a_click_is_not_a_turn() -> None:
    assert run(TurnDetector(), [("speech", 100), ("silence", 1200)]) == []


def test_two_answers_are_two_turns() -> None:
    turns = run(
        TurnDetector(), [("speech", 800), ("silence", 1000), ("speech", 800), ("silence", 1000)]
    )
    assert len(turns) == 2
    assert turns[0].end_ms <= turns[1].start_ms


def test_pressing_my_answer_is_finished_ends_the_turn_now() -> None:
    detector = TurnDetector()
    assert run(detector, [("speech", 1500)]) == []
    ended = detector.flush(1500)
    assert ended is not None
    assert ended.end_ms == 1500
    assert detector.flush(1600) is None


def test_a_very_long_turn_is_cut_and_sent_on() -> None:
    detector = TurnDetector(max_turn_ms=2000)
    assert len(run(detector, [("speech", 2200)])) == 1


def test_the_wav_for_transcription_is_a_valid_16_bit_mono_file() -> None:
    import io
    import wave

    data = wav_bytes(tone(100, 0).pcm, RATE)
    with wave.open(io.BytesIO(data)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, RATE)


class FakeRoom:
    def __init__(self, frames: list[AudioFrame]) -> None:
        self._frames = frames
        self.sent: list[dict[str, Any]] = []
        self.inbox: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.present = True
        self.closed = False

    async def frames(self) -> AsyncIterator[AudioFrame]:
        for frame in self._frames:
            yield frame
            await asyncio.sleep(0)
        await asyncio.sleep(3600)

    async def messages(self) -> AsyncIterator[dict[str, Any]]:
        while True:
            yield await self.inbox.get()

    async def send(self, message: dict[str, Any]) -> None:
        self.sent.append(message)

    async def candidate_present(self) -> bool:
        return self.present

    async def close(self) -> None:
        self.closed = True


class FakeAsr:
    def __init__(self, text: str = "I called the warehouse", fail: bool = False) -> None:
        self.text, self.fail = text, fail
        self.calls: list[Any] = []

    async def transcribe(self, data: bytes, *, content_type: str, language: str) -> Transcript:
        self.calls.append((len(data), content_type, language))
        if self.fail:
            raise SpeechUnavailable("down")
        return Transcript(self.text, None, 0, 0, True)

    def stream(self, audio, *, language):  # pragma: no cover
        raise SpeechUnavailable("no streaming")


def a_turn() -> list[AudioFrame]:
    frames, ts = [], 0
    for ms, kind in ((1000, tone), (1000, silence)):
        for _ in range(ms // 20):
            frames.append(kind(20, ts))
            ts += 20
    return frames


async def drain(transport: LiveKitTransport) -> list:
    out: list = []
    for _ in range(20):
        out += await transport.receive(block_ms=300)
        if out:
            break
    return out


async def test_a_spoken_answer_arrives_in_the_engine_as_text_from_speech_to_text() -> None:
    room, asr = FakeRoom(a_turn()), FakeAsr()
    transport = LiveKitTransport(MemoryBus(), "ses_1", room, asr, language="en")
    await transport.start()
    heard = await drain(transport)
    await transport.close()
    assert [(h.t, h.text, h.source) for h in heard] == [("answer", "I called the warehouse", "asr")]
    assert heard[0].duration_ms
    assert heard[0].duration_ms >= 1000
    assert asr.calls[0][1:] == ("audio/wav", "en")
    assert room.closed


async def test_typed_answers_and_buttons_still_work_over_the_same_transport() -> None:
    bus = MemoryBus()
    room = FakeRoom([])
    transport = LiveKitTransport(bus, "ses_1", room, FakeAsr(), language="en")
    await transport.start()
    await bus.push("ses_1", "in", {"t": "answer", "text": "typed words", "source": "text"})
    await bus.push("ses_1", "in", {"t": "repeat"})
    got = await drain(transport)
    await transport.close()
    assert [g.t for g in got] == ["answer", "repeat"]
    assert got[0].text == "typed words"


async def test_the_my_answer_is_finished_message_ends_the_turn_without_waiting() -> None:
    frames = [tone(20, i * 20) for i in range(50)]
    room, asr = FakeRoom(frames), FakeAsr("done early")
    transport = LiveKitTransport(MemoryBus(), "ses_1", room, asr, language="en")
    await transport.start()
    await asyncio.sleep(0.3)
    assert asr.calls == []
    await room.inbox.put({"t": "answer_done"})
    heard = await drain(transport)
    await transport.close()
    assert [h.text for h in heard] == ["done early"]


async def test_what_the_interviewer_says_is_mirrored_as_a_caption() -> None:
    bus = MemoryBus()
    room = FakeRoom([])
    transport = LiveKitTransport(bus, "ses_1", room, FakeAsr(), language="en")
    await transport.send({"type": "say", "role": "question", "text": "Tell me about a hard day."})
    assert room.sent == [
        {"topic": "sohbat", "t": "caption", "role": "question", "text": "Tell me about a hard day."}
    ]
    rows = await bus.read("ses_1", "out")
    assert rows
    assert rows[0][1]["text"] == "Tell me about a hard day.", "the room app gets it too"


async def test_speaking_over_the_interviewer_tells_the_browser_to_stop_its_voice() -> None:
    room = FakeRoom([tone(20, i * 20) for i in range(10)])
    transport = LiveKitTransport(MemoryBus(), "ses_1", room, FakeAsr(), language="en")
    transport.ai_speaking = True
    await transport.start()
    await asyncio.sleep(0.2)
    await transport.close()
    assert {"topic": "sohbat", "t": "barge_in"} in room.sent


async def test_when_speech_to_text_is_down_the_room_is_told_to_carry_on_in_text() -> None:
    bus = MemoryBus()
    room = FakeRoom(a_turn())
    transport = LiveKitTransport(bus, "ses_1", room, FakeAsr(fail=True), language="en")
    await transport.start()
    await asyncio.sleep(0.5)
    await transport.close()
    assert {"topic": "sohbat", "t": "notice", "code": "asr_unavailable"} in room.sent
    out = [e for _, e in await bus.read("ses_1", "out")]
    assert {"type": "status", "status": "text_fallback"} in out


async def test_the_room_is_alive_while_the_candidate_is_in_it_or_the_page_is_open() -> None:
    bus = MemoryBus()
    room = FakeRoom([])
    transport = LiveKitTransport(bus, "ses_1", room, FakeAsr(), language="en")
    assert await transport.room_alive() is True
    room.present = False
    assert await transport.room_alive() is False
    await bus.heartbeat("ses_1", "room", 60)
    assert await transport.room_alive() is True


class ApiStub:
    def __init__(self, livekit: bool) -> None:
        self.livekit = livekit

    async def config(self, session_id: str) -> dict[str, Any]:
        from sohbat_conductor.testing import make_config  # noqa: F401

        return {"media": {"livekit": self.livekit}}


async def test_the_runner_uses_the_media_room_only_when_the_room_chose_it_and_speech_exists() -> (
    None
):
    settings = Settings(ai_enabled=False, probe_selector="rules")
    joined: list[str] = []

    async def join_media(session_id: str) -> FakeRoom:
        joined.append(session_id)
        return FakeRoom([])

    async def build(livekit: bool, speech: Any, factory: Any) -> Any:
        runner = SessionRunner(
            "ses_1",
            api=cast(Any, ApiStub(livekit)),
            bus=MemoryBus(),
            ai=None,
            settings=settings,
            speech=speech,
            join_media=factory,
        )  # type: ignore[arg-type]
        return await runner._transport({"media": {"livekit": livekit}}, "en", cursor="0-0", t0=0.0)

    assert type(await build(True, FakeAsr(), join_media)) is LiveKitTransport
    assert type(await build(False, FakeAsr(), join_media)) is BusTransport
    assert type(await build(True, None, join_media)) is BusTransport, "no speech-to-text: text"
    assert type(await build(True, FakeAsr(), None)) is BusTransport, "no media client: text"
    assert joined == ["ses_1"]

    async def broken(session_id: str) -> FakeRoom:
        from sohbat_common.media import MediaUnavailable

        raise MediaUnavailable("down")

    assert type(await build(True, FakeAsr(), broken)) is BusTransport, "a media server that is down"
