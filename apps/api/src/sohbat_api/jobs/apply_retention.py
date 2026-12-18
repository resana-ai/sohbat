"""``python -m sohbat_api.jobs.apply_retention`` (a CronJob entrypoint); see :func:`sohbat_api.jobs.tasks.apply_retention`."""

from sohbat_api.jobs.runtime import entrypoint

if __name__ == "__main__":
    entrypoint("apply_retention")
