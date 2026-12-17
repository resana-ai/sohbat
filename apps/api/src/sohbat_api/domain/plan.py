"""The practice plan: one short session a day until the interview, on the weakest competencies."""

from collections import defaultdict
from datetime import date, time, timedelta
from typing import Any

MAX_DAYS = 60


def reminder_clock(value: str) -> time | None:
    """Parse HH:MM, including local digits. A legacy invalid value has no delivery slot."""
    if len(value) != 5 or value[2] != ":" or not (value[:2] + value[3:]).isdecimal():
        return None
    try:
        return time(int(value[:2]), int(value[3:]))
    except ValueError:
        return None


def weekday_index(day: date) -> int:
    """0 = Saturday … 6 = Friday, the Iranian week."""
    return (day.weekday() + 2) % 7


def build_schedule(
    *,
    today: date,
    interview_day: date,
    daily_minutes: int,
    free_weekdays: list[int],
    focus: list[str],
) -> list[dict[str, Any]]:
    """Days from ``today`` through the day before the interview. Free days get a session; the
    last day is a light review of both focus competencies. Past or same-day interviews → []."""
    if interview_day <= today or not focus:
        return []
    free = set(free_weekdays) if free_weekdays else set(range(7))
    days: list[dict[str, Any]] = []
    cursor = today
    turn = 0
    while cursor < interview_day and len(days) < MAX_DAYS:
        if weekday_index(cursor) in free:
            last = cursor == interview_day - timedelta(days=1)
            days.append(
                {
                    "date": cursor.isoformat(),
                    "minutes": max(10, daily_minutes // 2) if last else daily_minutes,
                    "kind": "review" if last else "practice",
                    "focus": focus[:2] if last else [focus[turn % len(focus)]],
                    "done": False,
                }
            )
            turn += 1
        cursor += timedelta(days=1)
    return days


def reflow(
    days: list[dict[str, Any]],
    *,
    today: date,
    interview_day: date,
    daily_minutes: int,
    free_weekdays: list[int],
    focus: list[str],
) -> list[dict[str, Any]]:
    """A moved interview date rebuilds the remaining days and keeps what was already done."""
    done = [d for d in days if d.get("done") or date.fromisoformat(d["date"]) < today]
    rest = build_schedule(
        today=today,
        interview_day=interview_day,
        daily_minutes=daily_minutes,
        free_weekdays=free_weekdays,
        focus=focus,
    )
    kept = {d["date"] for d in done}
    return sorted([*done, *[d for d in rest if d["date"] not in kept]], key=lambda d: d["date"])


def weakest(scores: dict[str, list[int]], fallback: list[str], count: int = 2) -> list[str]:
    """The ``count`` competencies with the lowest average of the latest practice scores."""
    averages = {k: sum(v) / len(v) for k, v in scores.items() if v}
    ranked = sorted(averages, key=lambda k: (averages[k], k))
    chosen = ranked[:count]
    for key in fallback:
        if len(chosen) >= count:
            break
        if key not in chosen:
            chosen.append(key)
    return chosen


def series(rows: list[tuple[str, str, int]]) -> dict[str, list[dict[str, Any]]]:
    """(competency, iso date, score) → per competency, per day averages for the progress chart."""
    buckets: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for key, day, score in rows:
        buckets[key][day].append(score)
    return {
        key: [
            {"date": day, "score": round(sum(v) / len(v), 2)} for day, v in sorted(by_day.items())
        ]
        for key, by_day in buckets.items()
    }
