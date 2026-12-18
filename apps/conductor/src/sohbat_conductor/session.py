"""One interview, from the moment a worker takes it from the queue to its end.

The runner owns the loop: read what the candidate did from the transport, let the engine decide,
send what to say, store what was said. It watches the room's heartbeat: quiet for 15 seconds is
"reconnecting" (the engine waits, partial answers are kept), back within 120 seconds continues from
the same question, longer is "interrupted" and the API sends the candidate a resume link.
"""

import time
from collections.abc import Awaitable, Callable
from typing import Any

import structlog

from sohbat_common.ai import CoreAi
from sohbat_common.bus import Bus
from sohbat_common.media import MediaUnavailable
from sohbat_common.speech import Asr
from sohbat_conductor.api import ApiClient, ApiError
from sohbat_conductor.engine import (
    Action,
    Engine,
    Inbound,
    State,
    config_from_api,
    state_from_messages,
)
from sohbat_conductor.media import LiveKitTransport, MediaRoom
from sohbat_conductor.metrics import PROBES, SESSIONS, TURN_SECONDS
from sohbat_conductor.probes import build_selector
from sohbat_conductor.settings import Settings
from sohbat_conductor.transport import BusTransport, Transport, TransportUnavailable

log = structlog.get_logger()
HEARTBEAT_EVERY = 10.0


class SessionRunner:
    def __init__(
        self,
        session_id: str,
        *,
        api: ApiClient,
        bus: Bus,
        ai: CoreAi | None,
        settings: Settings,
        speech: Asr | None = None,
        join_media: Callable[[str], Awaitable[MediaRoom]] | None = None,
    ) -> None:
        self.session_id = session_id
        self.api, self.bus, self.ai, self.settings = api, bus, ai, settings
        self.speech, self.join_media = speech, join_media
        self.engine: Engine | None = None
        self.transport: Transport | None = None
        self._pending: list[
            dict[str, Any]
        ] = []  # transcript pieces the API has not acknowledged yet
        self._index: int | None = None
        self._first_store = True

    async def run(self) -> str:
        """Run until the interview ends or is interrupted; returns the outcome."""
        try:
            payload = await self.api.config(self.session_id)
        except ApiError as exc:
            log.warning("session_config_failed", session=self.session_id, status=exc.status)
            SESSIONS.labels("error").inc()
            return "error"
        session = payload["session"]
        if session["status"] in {"completed", "partial", "evaluated", "voided", "withdrawn"}:
            return "finished"
        config = config_from_api(payload)
        saved = await self.bus.get_state(f"conductor:{self.session_id}")
        selector = build_selector(
            payload.get("probe_selector", self.settings.probe_selector)
            if self.settings.ai_enabled
            else "rules",
            self.ai if self.settings.ai_enabled else None,
            timeout_ms=self.settings.probe_timeout_ms,
        )
        messages = payload.get("messages", [])
        state = (
            State.load(saved["engine"])
            if saved and saved.get("engine") and messages
            else state_from_messages(config, session["question_index"], messages)
        )
        self.engine = Engine(config, selector, state)
        t0 = float(saved["t0"]) if saved and saved.get("t0") else time.time()
        self.transport = await self._transport(
            payload, config.language, cursor=(saved or {}).get("cursor", "0-0"), t0=t0
        )
        resuming = bool(messages) and state.phase != "new"
        actions = (
            self.engine.resume(self.transport.clock_ms())
            if resuming
            else self.engine.start(self.transport.clock_ms())
        )
        await self._perform(actions, first=True)
        try:
            outcome = await self._loop()
            await self._save()
        finally:
            await self.transport.close()
        SESSIONS.labels(outcome).inc()
        return outcome

    async def _transport(
        self, payload: dict[str, Any], language: str, *, cursor: str, t0: float
    ) -> Transport:
        """The candidate's voice when the room chose LiveKit and speech-to-text is there; otherwise
        text over the bus, which always works (the browser listens and speaks for the candidate)."""
        if (
            (payload.get("media") or {}).get("livekit")
            and self.join_media is not None
            and self.speech is not None
        ):
            try:
                room = await self.join_media(self.session_id)
                voice = LiveKitTransport(
                    self.bus,
                    self.session_id,
                    room,
                    self.speech,
                    language=language,
                    cursor=cursor,
                    t0=t0,
                )
                await voice.start()
            except (MediaUnavailable, TransportUnavailable) as exc:
                log.warning("media_fallback_to_text", session=self.session_id, error=str(exc)[:200])
            else:
                return voice
        return BusTransport(self.bus, self.session_id, cursor=cursor, t0=t0)

    async def _loop(self) -> str:
        engine, transport = self._parts()
        last_hb = last_tick = 0.0
        quiet_since: float | None = None
        reconnecting = False
        while not engine.done:
            now = time.monotonic()
            if now - last_hb >= HEARTBEAT_EVERY:
                await self.bus.heartbeat(
                    self.session_id, "conductor", int(self.settings.interrupt_after_seconds)
                )
                last_hb = now
            alive = await transport.room_alive()
            if not alive:
                quiet_since = quiet_since or now
                gone = now - quiet_since
                if gone >= self.settings.interrupt_after_seconds:
                    await self._safe_status("interrupted")
                    await transport.send({"type": "status", "status": "interrupted"})
                    return "interrupted"
                if gone >= self.settings.reconnect_after_seconds and not reconnecting:
                    reconnecting = True
                    await self._safe_status("reconnecting")
            else:
                if reconnecting:
                    reconnecting = False
                    await self._safe_status("live")
                    await self._perform(engine.resume(transport.clock_ms()))
                quiet_since = None
            for event in await transport.receive(block_ms=1000):
                if event.t == "hello":
                    continue  # the room's own state call shows history; resume is driven by the heartbeat
                started = time.perf_counter()
                await self._perform(await engine.handle(event))
                TURN_SECONDS.observe(time.perf_counter() - started)
                await self._save()
            if now - last_tick >= 1.0:
                last_tick = now
                await self._perform(await engine.handle(Inbound("tick", ts=transport.clock_ms())))
            await self._flush()
        await self._flush(force=True)
        return "completed"

    def _parts(self) -> tuple[Engine, Transport]:
        if self.engine is None or self.transport is None:
            raise RuntimeError("the session was not started")
        return self.engine, self.transport

    async def _perform(self, actions: list[Action], *, first: bool = False) -> None:
        _, transport = self._parts()
        completion: dict[str, Any] | None = None
        for action in actions:
            data = action.data
            if action.type == "say":
                payload = {
                    "type": "say",
                    "role": data["kind"],
                    **{k: v for k, v in data.items() if k != "kind"},
                }
                await transport.send(payload)
                if data["kind"] == "probe":
                    PROBES.labels(data.get("chosen_by", "none"), "probe").inc()
            elif action.type == "store":
                self._pending.append(dict(data))
            elif action.type == "index":
                self._index = int(data["question_index"])
            elif action.type == "complete":
                completion = data
        await self._flush(live=first)
        if completion is not None:
            await self._flush(force=True)
            await self._complete(completion)

    async def _flush(self, *, live: bool = False, force: bool = False) -> None:
        if not self._pending and self._index is None and not live:
            return
        try:
            await self.api.turns(
                self.session_id, self._pending, self._index, live=live or self._first_store
            )
        except ApiError as exc:
            if exc.status == 409:  # the session was ended on the other side
                self._pending, self._index = [], None
                if self.engine:
                    self.engine.state.phase = "done"
                return
            log.warning(
                "turns_not_stored",
                session=self.session_id,
                status=exc.status,
                kept=len(self._pending),
            )
            if force:
                raise
            return
        self._pending, self._index, self._first_store = [], None, False

    async def _complete(self, completion: dict[str, Any]) -> None:
        try:
            await self.api.complete(
                self.session_id, completion["completion"], completion.get("reason")
            )
        except ApiError as exc:
            log.warning("complete_failed", session=self.session_id, status=exc.status)

    async def _safe_status(self, status: str) -> None:
        try:
            await self.api.status(self.session_id, status)
        except ApiError as exc:
            log.warning("status_failed", session=self.session_id, status=status, error=exc.status)

    async def _save(self) -> None:
        if (
            self.engine is None
            or self.transport is None
            or not isinstance(self.transport, BusTransport)
        ):
            return
        await self.bus.set_state(
            f"conductor:{self.session_id}",
            {
                "engine": self.engine.state.dump(),
                "cursor": self.transport.cursor,
                "t0": self.transport.t0,
            },
        )
