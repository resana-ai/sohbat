"""Fairness monitoring of an interview round, from the human decisions (aggregate only)."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.domain.fairness import MIN_GROUP, analyse
from sohbat_api.errors import Problem
from sohbat_api.models.reports import Review
from sohbat_api.models.sessions import Session


async def round_analysis(session: AsyncSession, interview_id: str) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(Session.id, Session.mode, Session.language, Session.net_profile).where(
                Session.interview_id == interview_id,
                Session.preview.is_(False),
                Session.deleted_at.is_(None),
                Session.status.in_(("completed", "partial", "evaluated")),
            )
        )
    ).all()
    latest: dict[str, str] = {}
    for review in (
        await session.scalars(
            select(Review)
            .where(Review.session_id.in_([r[0] for r in rows]))
            .order_by(Review.decided_at)
        )
    ).all():
        latest[review.session_id] = review.decision
    decided = [r for r in rows if r[0] in latest]
    if len(decided) < MIN_GROUP:
        return {
            "enough_people": False,
            "minimum": MIN_GROUP,
            "people": len(decided),
            "dimensions": {},
        }
    moved = {sid: latest[sid] == "advance" for sid in latest}
    dims: dict[str, Any] = {}
    for name, index in (("mode", 1), ("language", 2), ("network_profile", 3)):
        dims[name] = analyse([(str(r[index] or "unknown"), moved[r[0]]) for r in decided])
    return {
        "enough_people": True,
        "minimum": MIN_GROUP,
        "people": len(decided),
        "dimensions": dims,
        "alert": any(d["alert"] for d in dims.values()),
    }


def require_enough(result: dict[str, Any]) -> None:
    if not result["enough_people"]:
        raise Problem(
            409,
            "not-enough-people",
            "At least 20 people are needed to protect anonymity",
            people=result["people"],
        )
