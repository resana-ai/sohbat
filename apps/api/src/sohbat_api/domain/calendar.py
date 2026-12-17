"""Calendar helpers shared by pagination and the plan builder (Jalali display lives in sohbat_common)."""

from datetime import date

FIRST_YEAR = 2000
LAST_YEAR = 2200


def plausible(day: date) -> bool:
    """A date or datetime a page of this API could end on, not one PostgreSQL rejects."""
    return FIRST_YEAR <= day.year <= LAST_YEAR
