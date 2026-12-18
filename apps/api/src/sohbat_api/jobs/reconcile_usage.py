"""``python -m sohbat_api.jobs.reconcile_usage`` (a CronJob entrypoint); see :func:`sohbat_api.jobs.tasks.reconcile_usage`."""

from sohbat_api.jobs.runtime import entrypoint

if __name__ == "__main__":
    entrypoint("reconcile_usage")
