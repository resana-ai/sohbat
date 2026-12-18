"""The dev scheduler (``python -m sohbat_api.jobs.scheduler``): runs every task on its interval in
one process, for the local stack. In Kubernetes each task is its own CronJob."""

import signal

import anyio
import structlog

from sohbat_api.jobs.runtime import build_runtime
from sohbat_api.jobs.tasks import TASKS, Runtime
from sohbat_api.settings import get_settings
from sohbat_common.logs import configure_logging

log = structlog.get_logger()


async def loop(rt: Runtime, name: str, interval: int, stop: anyio.Event) -> None:
    task = TASKS[name][1]
    first = True
    while not stop.is_set():
        try:
            result = await task(rt)
            if first or any(isinstance(v, int) and v for v in result.values()):
                log.info("job_done", job=name, **result)
                first = False
        except Exception:
            log.exception("job_failed", job=name)
        with anyio.move_on_after(min(interval, 60) if name in {"prebuild_audio"} else interval):
            await stop.wait()


async def main() -> None:
    configure_logging(get_settings().log_level)
    stop = anyio.Event()
    async with build_runtime() as rt, anyio.create_task_group() as tg:
        log.info("scheduler_started", jobs=list(TASKS))

        async def signals() -> None:
            with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as received:
                async for _ in received:
                    stop.set()
                    return

        tg.start_soon(signals)
        for name, (interval, _) in TASKS.items():
            tg.start_soon(loop, rt, name, interval, stop)
        await stop.wait()
        tg.cancel_scope.cancel()


if __name__ == "__main__":
    anyio.run(main)
