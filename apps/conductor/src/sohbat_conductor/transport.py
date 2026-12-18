"""How the conductor talks to a candidate: a transport, so the interview logic never knows whether
the words travel over Valkey streams (text mode, today) or an audio room (LiveKit in
``sohbat-media``, behind the same interface).

``BusTransport`` is the text transport (also used by the room's browser speech mode, which sends
recognised words as text and plays the interviewer's text with the browser's synthesis).
``sohbat_conductor.media.LiveKitTransport`` extends it with the candidate's voice from a LiveKit
room: audio in, local turn detection, speech-to-text through Core, the same :class:`Inbound` out;
what the interviewer says is mirrored as captions. Text keeps working through it, and it is the
fallback whenever the media server or speech-to-text is unavailable.
"""

import time
from typing import Any, Protocol

from sohbat_common.bus import Bus
from sohbat_conductor.engine import Inbound


class TransportUnavailable(Exception):  # noqa: N818
    """The transport cannot run here (no media server, no speech)."""


class Transport(Protocol):
    session_id: str

    def clock_ms(self) -> int: ...
    async def receive(self, block_ms: int) -> list[Inbound]: ...
    async def send(self, event: dict[str, Any]) -> None: ...
    async def room_alive(self) -> bool: ...
    async def close(self) -> None: ...


class BusTransport:
    """Text over the session bus (the API's ``text-turns`` in, the room's long-poll or WebSocket out)."""

    def __init__(
        self, bus: Bus, session_id: str, *, cursor: str = "0-0", t0: float | None = None
    ) -> None:
        self.bus = bus
        self.session_id = session_id
        self.cursor = cursor
        self.t0 = t0 if t0 is not None else time.time()

    def clock_ms(self) -> int:
        return int((time.time() - self.t0) * 1000)

    async def receive(self, block_ms: int) -> list[Inbound]:
        rows = await self.bus.read(self.session_id, "in", after=self.cursor, block_ms=block_ms)
        out: list[Inbound] = []
        for entry_id, event in rows:
            self.cursor = entry_id
            kind = event.get("t", "answer")
            out.append(
                Inbound(
                    t=kind,
                    text=str(event.get("text", "")),
                    source=str(event.get("source", "text")),
                    confidence=event.get("confidence"),
                    duration_ms=event.get("duration_ms"),
                    ts=self.clock_ms(),
                )
            )
        return out

    async def send(self, event: dict[str, Any]) -> None:
        await self.bus.push(self.session_id, "out", event)

    async def room_alive(self) -> bool:
        return await self.bus.alive(self.session_id, "room")

    async def close(self) -> None:
        return None
