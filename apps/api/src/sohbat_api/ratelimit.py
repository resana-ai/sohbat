"""Fixed-window rate limits (spec §6 "rate limits"): Valkey when configured, else PostgreSQL.

Counters live outside the request transaction, so a request that fails after counting (e.g. a
429 itself, or an invalid OTP) still counts. Responses carry ``RateLimit-*`` headers; exceeding a
limit is ``429 rate-limited`` (or ``otp-rate-limited``) with ``Retry-After``.
"""

import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Protocol

from fastapi import Request, Response
from redis.asyncio import Redis
from sqlalchemy import text

from sohbat_api.db import SessionMaker
from sohbat_api.domain.tokens import keyed_hash
from sohbat_api.errors import Problem
from sohbat_api.settings import get_settings

# category → (limit, window seconds)
LIMITS: dict[str, tuple[int, int]] = {
    "public_read": (120, 60),
    "room": (10, 60),  # the invitation page and join: per token and per IP (spec §6)
    "text_turn": (30, 60),  # a typed answer: per session
    "practice_start": (10, 3600),  # per user
    "playback": (60, 60),  # signed playback links: per user
    "invite_bulk": (10, 60),  # group invitations: per organisation
    "ai_draft": (20, 3600),  # AI kit drafts: per organisation
    "org_read": (600, 60),  # organisation API reads
    "user_read": (600, 60),
    "user_write": (120, 60),
    "otp_phone": (3, 3600),
    "otp_ip": (20, 3600),
    "upload": (600, 60),
    "service": (1200, 60),
    "mcp": (60, 60),
}


class Limiter(Protocol):
    async def hit(self, key: str, window: int) -> int: ...


class PgLimiter:
    def __init__(self, sessionmaker: SessionMaker) -> None:
        self._sessionmaker = sessionmaker

    async def hit(self, key: str, window: int) -> int:
        start = datetime.fromtimestamp(int(time.time()) // window * window, UTC)
        async with self._sessionmaker() as session, session.begin():
            count = await session.scalar(
                text(
                    "INSERT INTO rate_counters (key, window_start, count, data) "
                    "VALUES (:k, :w, 1, '{}') ON CONFLICT (key, window_start) "
                    "DO UPDATE SET count = rate_counters.count + 1 RETURNING count"
                ),
                {"k": key[:160], "w": start},
            )
        return int(count or 0)


class RedisLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(self, key: str, window: int) -> int:
        bucket = f"rl:{key}:{int(time.time()) // window}"
        count = int(await self._redis.incr(bucket))
        if count == 1:
            await self._redis.expire(bucket, window + 5)
        return count


class WithoutRateLimits:
    """A limiter on which no rate limit in LIMITS trips (``SOHBAT_RATE_LIMITS=false``); the daily
    quotas :func:`check` is given (``quota=``) still count on the real one."""

    def __init__(self, inner: Limiter) -> None:
        self._inner = inner

    async def hit(self, key: str, window: int) -> int:
        return 0 if key.split(":", 1)[0] in LIMITS else await self._inner.hit(key, window)


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def ip_hash(request: Request) -> str:
    return keyed_hash(get_settings().secret_bytes, f"ip:{client_ip(request)}")[:32]


async def check(
    request: Request,
    response: Response | None,
    category: str,
    subject: str,
    *,
    slug: str = "rate-limited",
    silent: bool = False,
    quota: tuple[int, int] | None = None,
) -> bool:
    """Count one hit; False (silent) or 429 when over the limit (``quota`` overrides LIMITS)."""
    limit, window = quota or LIMITS[category]
    limiter: Limiter = request.app.state.limiter
    count = await limiter.hit(f"{category}:{subject}", window)
    reset = window - int(time.time()) % window
    if response is not None:
        response.headers["RateLimit-Limit"] = str(limit)
        response.headers["RateLimit-Remaining"] = str(max(0, limit - count))
        response.headers["RateLimit-Reset"] = str(reset)
    if count <= limit:
        return True
    if silent:
        return False
    title = "Too many code requests" if slug == "otp-rate-limited" else "Too many requests"
    raise Problem(429, slug, title, retry_after=reset, category=category)


def limit(category: str) -> Callable[[Request, Response], Awaitable[None]]:
    """Dependency for a whole route, keyed by client IP (public routes)."""

    async def dependency(request: Request, response: Response) -> None:
        await check(request, response, category, ip_hash(request))

    return dependency
