"""The worker: takes sessions from the waiting queue and runs up to ``max_sessions`` at once.

One worker pod can run twenty interviews (spec §4); KEDA scales the pods on the queue depth. A
session whose worker died is handed to another one after 30 seconds (the consumer group's
auto-claim) and continues from the stored transcript.
"""

from collections.abc import Awaitable, Callable

import anyio
import structlog

from sohbat_common.ai import CoreAi
from sohbat_common.bus import Bus
from sohbat_common.speech import Asr
from sohbat_conductor.api import ApiClient
from sohbat_conductor.media import MediaRoom
from sohbat_conductor.metrics import QUEUE_DEPTH, READY, SESSIONS_ACTIVE
from sohbat_conductor.session import SessionRunner
from sohbat_conductor.settings import Settings

log = structlog.get_logger()


async def run_worker(
    settings: Settings,
    *,
    api: ApiClient,
    bus: Bus,
    ai: CoreAi | None,
    stop: anyio.Event,
    speech: Asr | None = None,
    join_media: Callable[[str], Awaitable[MediaRoom]] | None = None,
) -> None:
    active = 0
    READY["ok"] = True

    async def run_one(token: str) -> None:
        nonlocal active
        session_id = token.partition("|")[0]
        try:
            outcome = await SessionRunner(
                session_id,
                api=api,
                bus=bus,
                ai=ai,
                settings=settings,
                speech=speech,
                join_media=join_media,
            ).run()
            log.info("session_ended", session=session_id, outcome=outcome)
        except Exception:
            log.exception("session_crashed", session=session_id)
        finally:
            active -= 1
            SESSIONS_ACTIVE.set(active)
            await bus.ack(token)

    async with anyio.create_task_group() as tg:
        while not stop.is_set():
            QUEUE_DEPTH.set(await bus.depth())
            if active >= settings.max_sessions:
                with anyio.move_on_after(0.5):
                    await stop.wait()
                continue
            token = await bus.claim(settings.worker_name, block_ms=1000)
            if token:
                # A ready queue can return another token before the child runs.
                active += 1
                SESSIONS_ACTIVE.set(active)
                tg.start_soon(run_one, token)
        tg.cancel_scope.cancel()
