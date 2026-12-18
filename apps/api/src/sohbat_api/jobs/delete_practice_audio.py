"""``python -m sohbat_api.jobs.delete_practice_audio`` (a CronJob entrypoint); see :func:`sohbat_api.jobs.tasks.delete_practice_audio`."""

from sohbat_api.jobs.runtime import entrypoint

if __name__ == "__main__":
    entrypoint("delete_practice_audio")
