"""``python -m sohbat_conductor``: the worker, with metrics and probes on SOHBAT_CONDUCTOR_METRICS_PORT."""

import signal

import anyio
import structlog
from redis.asyncio import Redis

from sohbat_common.ai import CoreAi
from sohbat_common.bus import REDIS_SOCKET_TIMEOUT, MemoryBus, RedisBus
from sohbat_common.coreclient import CoreClient
from sohbat_common.logs import configure_logging
from sohbat_common.media import MediaConfig
from sohbat_common.speech import CoreSpeech
from sohbat_conductor.api import HttpApiClient
from sohbat_conductor.media import MediaRoom, RtcRoom
from sohbat_conductor.metrics import serve
from sohbat_conductor.settings import get_settings
from sohbat_conductor.worker import run_worker

log = structlog.get_logger()


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    token_url = str(settings.token_url or settings.platform_token_url or "") or None
    secret = settings.platform_client_secret.get_secret_value()
    api = HttpApiClient(
        CoreClient(
            api_url=str(settings.api_url),
            token_url=token_url,
            client_id=settings.platform_client_id,
            client_secret=secret,
            timeout=10.0,
            user_agent="sohbat-conductor",
        )
    )
    core = CoreClient(
        api_url=str(settings.platform_api_url),
        token_url=token_url,
        client_id=settings.platform_client_id,
        client_secret=secret,
        timeout=5.0,
        user_agent="sohbat-conductor",
    )
    ai = CoreAi(core, timeout=2.0) if settings.ai_enabled and token_url else None
    redis = (
        Redis.from_url(str(settings.redis_url), socket_timeout=REDIS_SOCKET_TIMEOUT)
        if settings.redis_url
        else None
    )
    bus = RedisBus(redis) if redis else MemoryBus()
    speech = CoreSpeech(core) if settings.speech_enabled and token_url else None
    media = MediaConfig(
        url=settings.livekit_url,
        public_url=None,
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret.get_secret_value() or None,
    )

    async def join_media(session_id: str) -> MediaRoom:  # pragma: no cover - needs a media server
        room = RtcRoom(media, session_id)
        await room.connect()
        return room

    stop = anyio.Event()
    async with anyio.create_task_group() as tg:

        async def signals() -> None:
            with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as received:
                async for _ in received:
                    stop.set()
                    return

        tg.start_soon(signals)
        tg.start_soon(serve, settings.metrics_port)
        log.info("conductor_started", max_sessions=settings.max_sessions, ai=bool(ai))
        await run_worker(
            settings,
            api=api,
            bus=bus,
            ai=ai,
            stop=stop,
            speech=speech,
            join_media=join_media if media.enabled and speech else None,
        )
        tg.cancel_scope.cancel()
    await api.aclose()
    await core.aclose()
    if redis is not None:
        await redis.aclose()


def run() -> None:
    anyio.run(main)


if __name__ == "__main__":
    run()
