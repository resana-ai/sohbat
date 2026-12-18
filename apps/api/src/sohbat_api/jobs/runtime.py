"""Build the :class:`Runtime` a job needs and run one task by name."""

import sys
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

import anyio
import structlog
from redis.asyncio import Redis

from sohbat_api.db import create_sessionmaker
from sohbat_api.jobs.tasks import TASKS, Runtime
from sohbat_api.main import build_platform
from sohbat_api.services.blob import build_blob_store
from sohbat_api.settings import get_settings
from sohbat_common.bus import REDIS_SOCKET_TIMEOUT, MemoryBus, RedisBus
from sohbat_common.logs import configure_logging

log = structlog.get_logger()


@asynccontextmanager
async def build_runtime() -> AsyncIterator[Runtime]:
    """Each scheduler or one-shot worker owns and releases its connection pools."""
    settings = get_settings()
    async with AsyncExitStack() as resources:
        engine, sessionmaker = create_sessionmaker(str(settings.database_url))
        resources.push_async_callback(engine.dispose)
        redis = None
        if settings.redis_url:
            redis = Redis.from_url(str(settings.redis_url), socket_timeout=REDIS_SOCKET_TIMEOUT)
            resources.push_async_callback(redis.aclose)
        platform = build_platform(settings)
        resources.push_async_callback(platform.aclose)
        yield Runtime(
            sessionmaker,
            platform,
            RedisBus(redis) if redis else MemoryBus(),
            build_blob_store(settings),
            settings,
        )


async def run_task(name: str) -> dict[str, object]:
    async with build_runtime() as rt:
        result = await TASKS[name][1](rt)
        log.info("job_done", job=name, **result)
        return result


def entrypoint(name: str) -> None:
    configure_logging(get_settings().log_level)
    anyio.run(run_task, name)


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    if not args or args[0] not in TASKS:
        raise SystemExit(f"usage: python -m sohbat_api.jobs <{'|'.join(sorted(TASKS))}>")
    entrypoint(args[0])
