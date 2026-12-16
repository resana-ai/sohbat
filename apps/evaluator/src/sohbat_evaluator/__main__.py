"""``python -m sohbat_evaluator``: the evaluation worker, with metrics and probes on :8802."""

import signal

import anyio
import structlog
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from sohbat_api.db import create_sessionmaker
from sohbat_api.main import build_platform
from sohbat_api.settings import get_settings
from sohbat_common.ai import CoreAi
from sohbat_common.coreclient import CoreClient
from sohbat_common.logs import configure_logging
from sohbat_evaluator.worker import serve

log = structlog.get_logger()
READY = {"ok": False}


async def _http(port: int) -> None:
    async def handle(stream: anyio.abc.SocketStream) -> None:
        async with stream:
            try:
                data = await stream.receive(2048)
            except anyio.EndOfStream, anyio.BrokenResourceError:
                return
            line = data.split(b"\r\n", 1)[0].decode(errors="ignore")
            path = line.split(" ")[1] if line.count(" ") >= 2 else "/"
            if path.startswith("/metrics"):
                body, status, ctype = generate_latest(), "200 OK", CONTENT_TYPE_LATEST
            elif path.startswith("/readyz") and not READY["ok"]:
                body, status, ctype = b"starting", "503 Service Unavailable", "text/plain"
            else:
                body, status, ctype = b"ok", "200 OK", "text/plain"
            head = f"HTTP/1.1 {status}\r\nContent-Type: {ctype}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
            await stream.send(head.encode() + body)

    listener = await anyio.create_tcp_listener(local_host="0.0.0.0", local_port=port)  # noqa: S104
    await listener.serve(handle)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    platform = build_platform(settings)
    ai: CoreAi | None = None
    if settings.platform_mode == "http" and settings.platform_token_url:
        client = CoreClient(
            api_url=str(settings.platform_api_url),
            token_url=str(settings.platform_token_url),
            client_id=settings.platform_client_id,
            client_secret=settings.platform_client_secret.get_secret_value(),
            timeout=settings.platform_timeout_seconds,
            user_agent="sohbat-evaluator",
        )
        ai = CoreAi(client, timeout=settings.ai_timeout_seconds)
    stop = anyio.Event()
    async with anyio.create_task_group() as tg:

        async def signals() -> None:
            with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as received:
                async for _ in received:
                    stop.set()
                    return

        tg.start_soon(signals)
        tg.start_soon(_http, 8802)
        READY["ok"] = True
        log.info("evaluator_started", ai=ai is not None, fallback=settings.evaluator_fallback)
        await serve(sessionmaker, platform, ai, settings, stop)
        tg.cancel_scope.cancel()
    await platform.aclose()
    await engine.dispose()


def run() -> None:
    anyio.run(main)


if __name__ == "__main__":
    run()
