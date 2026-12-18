"""``python -m sohbat_api.jobs.expire_invitations`` (a CronJob entrypoint); see :func:`sohbat_api.jobs.tasks.expire_invitations`."""

from sohbat_api.jobs.runtime import entrypoint

if __name__ == "__main__":
    entrypoint("expire_invitations")
