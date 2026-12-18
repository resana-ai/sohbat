"""``python -m sohbat_api.jobs.prebuild_audio`` (a CronJob entrypoint); see :func:`sohbat_api.jobs.tasks.prebuild_audio`."""

from sohbat_api.jobs.runtime import entrypoint

if __name__ == "__main__":
    entrypoint("prebuild_audio")
