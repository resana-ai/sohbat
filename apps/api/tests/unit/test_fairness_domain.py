"""The fairness monitor: aggregate only, nothing shown below 20 people, an alert under 0.8."""

from typing import Any, cast

from sohbat_api.domain.fairness import ALERT_BELOW, MIN_GROUP, analyse


def rows(group: str, n: int, moved: int) -> list[tuple[str, bool]]:
    return [(group, i < moved) for i in range(n)]


def test_a_group_below_the_minimum_is_never_shown() -> None:
    result = analyse(rows("voice", MIN_GROUP - 1, 10))
    assert result["groups"] == []
    assert result["suppressed_people"] == MIN_GROUP - 1
    assert result["alert"] is False
    assert result["min_ratio"] is None


def test_equal_rates_raise_no_alert() -> None:
    result = analyse(rows("voice", 30, 15) + rows("text", 30, 14))
    assert result["alert"] is False
    assert {g["value"] for g in cast(list[dict[str, Any]], result["groups"])} == {"voice", "text"}  # type: ignore[union-attr]


def test_a_group_moving_on_far_less_often_raises_an_alert() -> None:
    result = analyse(rows("voice", 30, 24) + rows("text", 30, 12))
    assert result["alert"] is True
    assert result["min_ratio"] == 0.5
    assert ALERT_BELOW > 0.5


def test_small_groups_are_counted_as_suppressed_but_the_big_ones_still_compare() -> None:
    result = analyse(rows("voice", 25, 20) + rows("async", 5, 0))
    assert result["suppressed_people"] == 5
    assert len(cast(list[Any], result["groups"])) == 1
    assert result["alert"] is False, "one comparable group cannot make a ratio"


def test_nobody_moving_on_gives_no_division_by_zero() -> None:
    result = analyse(rows("a", 20, 0) + rows("b", 20, 0))
    assert result["alert"] is False
