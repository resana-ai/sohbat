"""Fairness monitoring: how often people move on, by mode, language and network profile.

Only aggregate counts, never a person; a group needs at least 20 people to be shown, and the whole
analysis is withheld below that (spec §10.10). An impact ratio under 0.8 raises an alert.
"""

from collections import defaultdict
from dataclasses import dataclass

MIN_GROUP = 20
ALERT_BELOW = 0.8


@dataclass(frozen=True, slots=True)
class Group:
    value: str
    n: int
    moved_on: int

    @property
    def rate(self) -> float:
        return self.moved_on / self.n if self.n else 0.0


def analyse(rows: list[tuple[str, bool]]) -> dict[str, object]:
    """rows: (group value, moved on?). Groups below :data:`MIN_GROUP` are reported as suppressed."""
    buckets: dict[str, list[bool]] = defaultdict(list)
    for value, moved in rows:
        buckets[value or "unknown"].append(moved)
    shown: list[Group] = []
    suppressed = 0
    for value, results in sorted(buckets.items()):
        if len(results) >= MIN_GROUP:
            shown.append(Group(value, len(results), sum(results)))
        else:
            suppressed += len(results)
    best = max((g.rate for g in shown), default=0.0)
    ratios = {g.value: (g.rate / best if best else None) for g in shown}
    comparable = [r for r in ratios.values() if r is not None]
    minimum = min(comparable) if len(comparable) >= 2 else None
    return {
        "groups": [
            {
                "value": g.value,
                "n": g.n,
                "rate": round(g.rate, 3),
                "ratio_to_best": None
                if ratios[g.value] is None
                else round(float(ratios[g.value] or 0), 3),
            }
            for g in shown
        ],
        "suppressed_people": suppressed,
        "min_ratio": round(minimum, 3) if minimum is not None else None,
        "alert": minimum is not None and minimum < ALERT_BELOW,
    }
