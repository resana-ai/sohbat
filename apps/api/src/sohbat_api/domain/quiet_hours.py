"""Quiet hours (default 22:00 to 08:00, Tehran time) for invitations and reminders."""

import re
from datetime import datetime, time, timedelta

from sohbat_common.jalali import TEHRAN


def _parse(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def in_quiet_hours(at: datetime, start: str = "22:00", end: str = "08:00") -> bool:
    local = at.astimezone(TEHRAN).time()
    begin, finish = _parse(start), _parse(end)
    if begin <= finish:
        return begin <= local < finish
    return local >= begin or local < finish  # the window crosses midnight


def validate_quiet_hours(hours: dict[str, str]) -> dict[str, str]:
    if set(hours) != {"start", "end"} or any(
        not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value)
        for value in hours.values()
    ):
        raise ValueError("Set start and end to local times in HH:MM format")
    return hours


def defer_invitation(at: datetime, hours: dict[str, str] | None) -> bool:
    """Keep contact on hold for malformed settings saved before validation was enforced."""
    if hours is None:
        return in_quiet_hours(at)
    try:
        valid = validate_quiet_hours(hours)
    except TypeError, ValueError:
        return True
    return in_quiet_hours(at, valid["start"], valid["end"])


def next_allowed(at: datetime, start: str = "22:00", end: str = "08:00") -> datetime:
    """The first moment at or after ``at`` outside quiet hours."""
    if not in_quiet_hours(at, start, end):
        return at
    local = at.astimezone(TEHRAN)
    finish = _parse(end)
    candidate = local.replace(hour=finish.hour, minute=finish.minute, second=0, microsecond=0)
    if candidate <= local:
        candidate += timedelta(days=1)
    return candidate.astimezone(at.tzinfo)
