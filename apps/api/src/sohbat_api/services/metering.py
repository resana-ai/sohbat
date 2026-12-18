"""Usage, spend and quotas: one completed AI interview is reported to billing exactly once."""

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.errors import Problem
from sohbat_api.models.org import OrgSettings, UsageLedger
from sohbat_api.platform import Platform
from sohbat_api.platform.models import Entitlements
from sohbat_api.services.common import month_key, now

log = structlog.get_logger()
PRICE_RIALS = 1_200_000  # 120,000 toman per completed interview beyond the plan (spec §12)
SEAT_RIALS = 6_900_000  # 690,000 toman per assistant seat per month
METRIC = "ai_interviews"
FREE_INTERVIEWS = 10


async def month_count(session: AsyncSession, tenant_id: str, period: str | None = None) -> int:
    return int(
        await session.scalar(
            select(func.count())
            .select_from(UsageLedger)
            .where(
                UsageLedger.tenant_id == tenant_id, UsageLedger.period == (period or month_key())
            )
        )
        or 0
    )


async def usage(
    session: AsyncSession, platform: Platform, tenant_id: str, period: str | None = None
) -> dict[str, object]:
    """The org's month: completed interviews, what the plan includes, the extra and its cost."""
    period = period or month_key()
    try:
        ent: Entitlements | None = await platform.entitlements(tenant_id)
    except Problem:
        ent = None
    included = ent.limit(METRIC, FREE_INTERVIEWS) if ent else FREE_INTERVIEWS
    seats = ent.limit("interview_seats", 0) if ent else 0
    used = await month_count(session, tenant_id, period)
    extra = 0 if included < 0 else max(0, used - included)
    settings = await session.get(OrgSettings, tenant_id)
    cap = settings.monthly_spend_cap if settings else None
    cost = extra * PRICE_RIALS
    reported = int(
        await session.scalar(
            select(func.count())
            .select_from(UsageLedger)
            .where(
                UsageLedger.tenant_id == tenant_id,
                UsageLedger.period == period,
                UsageLedger.reported_at.is_not(None),
            )
        )
        or 0
    )
    percent = None if included <= 0 else round(100 * used / included)
    return {
        "period": period,
        "completed_interviews": used,
        "included": included,
        "extra": extra,
        "estimated_cost_rials": cost,
        "price_per_interview_rials": PRICE_RIALS,
        "seats": seats,
        "spend_cap_rials": cap,
        "reported_to_billing": reported,
        "percent_of_included": percent,
        "alerts": [a for a in ("80", "100") if percent is not None and percent >= int(a)],
    }


async def ensure_can_invite(session: AsyncSession, platform: Platform, tenant_id: str) -> None:
    """New invitations stop once the monthly spend cap is reached (spec §3 ``monthly_spend_cap``)."""
    summary = await usage(session, platform, tenant_id)
    cap = summary["spend_cap_rials"]
    if isinstance(cap, int) and int(summary["estimated_cost_rials"] or 0) >= cap:  # type: ignore[call-overload]
        raise Problem(402, "quota-exceeded", "Quota or spend cap reached", cap=cap)


async def report_pending(
    session: AsyncSession, platform: Platform, *, limit: int = 200
) -> dict[str, int]:
    """Report every completed interview not yet reported (idempotent by session id) and retry the
    ones that failed; the nightly reconciliation job is this function."""
    rows = (
        await session.scalars(
            select(UsageLedger)
            .where(UsageLedger.reported_at.is_(None))
            .order_by(UsageLedger.created_at)
            .limit(limit)
        )
    ).all()
    sent = failed = 0
    for row in rows:
        row.attempts += 1
        try:
            await platform.report_usage(
                org_id=row.tenant_id,
                metric=row.metric,
                quantity=row.quantity,
                idempotency_key=f"sohbat:interview:{row.session_id}",
            )
        except Problem:
            failed += 1
            continue
        row.reported_at = now()
        sent += 1
    return {"reported": sent, "failed": failed}
