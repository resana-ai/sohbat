"""The session bus between the room (through the API) and the conductor: Valkey streams.

``in`` carries what the candidate does (an answer, "I'm done", "repeat", "end"); ``out`` carries
what the interviewer says (disclosure, question, follow-up, notices, end). Both are append-only
streams the room reads with a cursor, so a dropped connection resumes from the last event it saw
(spec §3 "بازیابی اتصال"). Session state lives under a TTL of two hours; sessions waiting for a
conductor sit in a stream with a consumer group so a crashed worker's session is picked up again
(spec §4 "KEDA روی صف جلسه‌های منتظر").

:class:`RedisBus` is the real thing; :class:`MemoryBus` has the same behaviour in one process, for
unit tests and for running without Valkey.
"""

import asyncio
import json
import time
from collections import defaultdict
from typing import Any, Literal, Protocol

from redis.asyncio import Redis

# The client's socket timeout must outlast the longest blocking read (the room's long poll is at most
# 25 s); redis-py's own default is 5 s, which would cut every long poll short.
REDIS_SOCKET_TIMEOUT = 35.0

type Direction = Literal["in", "out"]
STATE_TTL = 7200
STREAM_MAXLEN = 2000
WAITING = "sohbat:waiting"
GROUP = "conductors"


class Bus(Protocol):
    async def push(self, session_id: str, direction: Direction, event: dict[str, Any]) -> str: ...
    async def read(
        self,
        session_id: str,
        direction: Direction,
        after: str = "0-0",
        block_ms: int = 0,
        count: int = 100,
    ) -> list[tuple[str, dict[str, Any]]]: ...
    async def last_id(self, session_id: str, direction: Direction) -> str: ...
    async def set_state(self, session_id: str, state: dict[str, Any]) -> None: ...
    async def get_state(self, session_id: str) -> dict[str, Any] | None: ...
    async def heartbeat(self, session_id: str, who: str, ttl: int = 120) -> None: ...
    async def alive(self, session_id: str, who: str) -> bool: ...
    async def enqueue(self, session_id: str) -> None: ...
    async def claim(
        self, worker: str, block_ms: int = 1000, reclaim_after_ms: int = 30000
    ) -> str | None: ...
    async def ack(self, session_id: str) -> None: ...
    async def depth(self) -> int: ...
    async def drop(self, session_id: str) -> None: ...


def _dump(event: dict[str, Any]) -> dict[str, str]:
    return {"d": json.dumps(event, ensure_ascii=False)}


class RedisBus:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis

    @staticmethod
    def _stream(session_id: str, direction: Direction) -> str:
        return f"sohbat:sess:{session_id}:{direction}"

    async def push(self, session_id: str, direction: Direction, event: dict[str, Any]) -> str:
        key = self._stream(session_id, direction)
        fields: dict[Any, Any] = dict(_dump(event))
        entry_id = await self.redis.xadd(key, fields, maxlen=STREAM_MAXLEN, approximate=True)
        await self.redis.expire(key, STATE_TTL)
        return entry_id.decode() if isinstance(entry_id, bytes) else str(entry_id)

    async def read(
        self,
        session_id: str,
        direction: Direction,
        after: str = "0-0",
        block_ms: int = 0,
        count: int = 100,
    ) -> list[tuple[str, dict[str, Any]]]:
        key = self._stream(session_id, direction)
        rows: Any = await self.redis.xread({key: after}, count=count, block=block_ms or None)
        out: list[tuple[str, dict[str, Any]]] = []
        for _, entries in rows or []:
            for entry_id, fields in entries:
                raw = fields.get(b"d") or fields.get("d")
                eid = entry_id.decode() if isinstance(entry_id, bytes) else str(entry_id)
                out.append((eid, json.loads(raw)))
        return out

    async def last_id(self, session_id: str, direction: Direction) -> str:
        rows = await self.redis.xrevrange(self._stream(session_id, direction), count=1)
        if not rows:
            return "0-0"
        entry_id = rows[0][0]
        return entry_id.decode() if isinstance(entry_id, bytes) else str(entry_id)

    async def set_state(self, session_id: str, state: dict[str, Any]) -> None:
        await self.redis.set(
            f"sohbat:sess:{session_id}:state", json.dumps(state, ensure_ascii=False), ex=STATE_TTL
        )

    async def get_state(self, session_id: str) -> dict[str, Any] | None:
        raw = await self.redis.get(f"sohbat:sess:{session_id}:state")
        return json.loads(raw) if raw else None

    async def heartbeat(self, session_id: str, who: str, ttl: int = 120) -> None:
        await self.redis.set(f"sohbat:sess:{session_id}:hb:{who}", str(int(time.time())), ex=ttl)

    async def alive(self, session_id: str, who: str) -> bool:
        return bool(await self.redis.exists(f"sohbat:sess:{session_id}:hb:{who}"))

    async def enqueue(self, session_id: str) -> None:
        try:
            await self.redis.xgroup_create(WAITING, GROUP, id="0", mkstream=True)
        except Exception as exc:  # BUSYGROUP: the group already exists
            if "BUSYGROUP" not in str(exc):
                raise
        await self.redis.xadd(WAITING, {"s": session_id})

    async def claim(
        self, worker: str, block_ms: int = 1000, reclaim_after_ms: int = 30000
    ) -> str | None:
        try:
            await self.redis.xgroup_create(WAITING, GROUP, id="0", mkstream=True)
        except Exception as exc:
            if "BUSYGROUP" not in str(exc):
                raise
        # a worker that died holding a session: take it over after ``reclaim_after_ms``
        claimed = await self.redis.xautoclaim(
            WAITING, GROUP, worker, reclaim_after_ms, "0-0", count=1
        )
        for entry_id, fields in claimed[1] if claimed else []:
            return self._take(entry_id, fields)
        rows: Any = await self.redis.xreadgroup(
            GROUP, worker, {WAITING: ">"}, count=1, block=block_ms
        )
        for _, entries in rows or []:
            for entry_id, fields in entries:
                return self._take(entry_id, fields)
        return None

    @staticmethod
    def _take(entry_id: Any, fields: dict[Any, Any]) -> str:
        raw = fields.get(b"s") or fields.get("s")
        session_id = raw.decode() if isinstance(raw, bytes) else str(raw)
        eid = entry_id.decode() if isinstance(entry_id, bytes) else str(entry_id)
        return f"{session_id}|{eid}"

    async def ack(self, session_id: str) -> None:
        # `claim` returned "<session>|<entry id>"; the caller passes that whole token back
        _, _, entry_id = session_id.partition("|")
        if entry_id:
            await self.redis.xack(WAITING, GROUP, entry_id)
            await self.redis.xdel(WAITING, entry_id)

    async def depth(self) -> int:
        try:
            info = await self.redis.xinfo_groups(WAITING)
        except Exception:
            return 0
        for group in info:
            name = group.get("name")
            if (name.decode() if isinstance(name, bytes) else name) == GROUP:
                return int(group.get("lag") or 0) + int(group.get("pending") or 0)
        return 0

    async def drop(self, session_id: str) -> None:
        keys = [
            self._stream(session_id, "in"),
            self._stream(session_id, "out"),
            f"sohbat:sess:{session_id}:state",
        ]
        await self.redis.delete(*keys)


class MemoryBus:
    """The same contract in one process (tests, and a single-process demo without Valkey)."""

    def __init__(self) -> None:
        self._streams: dict[tuple[str, str], list[tuple[int, dict[str, Any]]]] = defaultdict(list)
        self._state: dict[str, dict[str, Any]] = {}
        self._hb: dict[tuple[str, str], float] = {}
        self._queue: list[str] = []
        self._pending: dict[str, float] = {}
        self._counter = 0
        self._cond = asyncio.Condition()

    async def push(self, session_id: str, direction: Direction, event: dict[str, Any]) -> str:
        async with self._cond:
            self._counter += 1
            self._streams[(session_id, direction)].append((self._counter, dict(event)))
            self._cond.notify_all()
        return f"{self._counter}-0"

    async def read(
        self,
        session_id: str,
        direction: Direction,
        after: str = "0-0",
        block_ms: int = 0,
        count: int = 100,
    ) -> list[tuple[str, dict[str, Any]]]:
        last = int(after.split("-")[0])

        def found() -> list[tuple[str, dict[str, Any]]]:
            return [(f"{n}-0", e) for n, e in self._streams[(session_id, direction)] if n > last][
                :count
            ]

        async with self._cond:
            rows = found()
            if rows or not block_ms:
                return rows
            try:
                await asyncio.wait_for(self._cond.wait_for(lambda: bool(found())), block_ms / 1000)
            except TimeoutError:
                return []
            return found()

    async def last_id(self, session_id: str, direction: Direction) -> str:
        rows = self._streams.get((session_id, direction))
        return f"{rows[-1][0]}-0" if rows else "0-0"

    async def set_state(self, session_id: str, state: dict[str, Any]) -> None:
        self._state[session_id] = dict(state)

    async def get_state(self, session_id: str) -> dict[str, Any] | None:
        return self._state.get(session_id)

    async def heartbeat(self, session_id: str, who: str, ttl: int = 120) -> None:
        self._hb[(session_id, who)] = time.monotonic() + ttl

    async def alive(self, session_id: str, who: str) -> bool:
        return self._hb.get((session_id, who), 0) > time.monotonic()

    async def enqueue(self, session_id: str) -> None:
        self._queue.append(session_id)

    async def claim(
        self, worker: str, block_ms: int = 1000, reclaim_after_ms: int = 30000
    ) -> str | None:
        for _ in range(max(1, block_ms // 100)):
            if self._queue:
                session_id = self._queue.pop(0)
                self._pending[session_id] = time.monotonic()
                return f"{session_id}|{session_id}"
            await asyncio.sleep(0.05)
        return None

    async def ack(self, session_id: str) -> None:
        self._pending.pop(session_id.partition("|")[0], None)

    async def depth(self) -> int:
        return len(self._queue)

    async def drop(self, session_id: str) -> None:
        for direction in ("in", "out"):
            self._streams.pop((session_id, direction), None)
        self._state.pop(session_id, None)
