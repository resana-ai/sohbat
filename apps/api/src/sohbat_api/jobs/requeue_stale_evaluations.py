"""``python -m sohbat_api.jobs.requeue_stale_evaluations`` (a CronJob entrypoint); see :func:`sohbat_api.jobs.tasks.requeue_stale_evaluations`."""

from sohbat_api.jobs.runtime import entrypoint

if __name__ == "__main__":
    entrypoint("requeue_stale_evaluations")
