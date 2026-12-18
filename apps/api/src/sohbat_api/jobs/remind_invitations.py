"""``python -m sohbat_api.jobs.remind_invitations`` (a CronJob entrypoint); see :func:`sohbat_api.jobs.tasks.remind_invitations`."""

from sohbat_api.jobs.runtime import entrypoint

if __name__ == "__main__":
    entrypoint("remind_invitations")
