"""``python -m sohbat_api.jobs.send_invitations`` (a CronJob entrypoint); see :func:`sohbat_api.jobs.tasks.send_invitations`."""

from sohbat_api.jobs.runtime import entrypoint

if __name__ == "__main__":
    entrypoint("send_invitations")
