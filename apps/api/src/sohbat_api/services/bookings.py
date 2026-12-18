"""Reconcile the direct scheduling request with Vaght's thin booking events."""

from datetime import datetime

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.errors import Problem
from sohbat_api.models.kits import Kit, KitVersion
from sohbat_api.models.live import LiveParticipant, LiveSession
from sohbat_api.models.sessions import Session
from sohbat_api.services.live import create_live
from sohbat_api.settings import Settings


async def room_for(
    db: AsyncSession, tenant: str, booking_id: str, previous: str | None = None
) -> LiveSession | None:
    """Serialize API and Kafka writes, including a first delivery before the room exists."""
    refs = [f"vaght:{booking_id}"]
    if previous:
        refs.append(f"vaght:{previous}")
    for ref in sorted(set(refs)):
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"{tenant}:{ref}"},
        )
    for ref in refs:
        room = await db.scalar(
            select(LiveSession)
            .where(LiveSession.tenant_id == tenant, LiveSession.external_ref == ref)
            .with_for_update()
        )
        if room is not None:
            return room
    return None


async def schedule(
    db: AsyncSession,
    settings: Settings,
    tenant: str,
    booking_id: str,
    *,
    previous: str | None = None,
    event_type_id: str | None = None,
    interviewer: str | None = None,
    scheduled_at: datetime | None = None,
    title: str = "",
) -> LiveSession | None:
    room = await room_for(db, tenant, booking_id, previous)
    ref = f"vaght:{booking_id}"
    if room is None:
        if event_type_id is None:  # a reschedule event without a known room
            return None
        query = (
            select(KitVersion)
            .join(Kit, Kit.current_version_id == KitVersion.id)
            .where(
                KitVersion.tenant_id == tenant, Kit.tenant_id == tenant, Kit.status == "published"
            )
        )
        kit_id = settings.vaght_kits.get(event_type_id)
        if kit_id:
            query = query.where(Kit.id == kit_id)
        versions = list(await db.scalars(query.limit(2)))
        if len(versions) != 1:  # never choose an unrelated role's interview
            return None
        kit = versions[0]
        room = await create_live(
            db,
            settings,
            tenant_id=tenant,
            kit_version=kit,
            title=title,
            interviewer_id=interviewer,
            candidate_name=None,
            scheduled_at=scheduled_at,
            source="room",
            external_ref=ref,
            language=kit.language,
        )
        if scheduled_at is None:
            room.covered = {"_needs_time": True}
        return room

    moved = room.external_ref != ref
    if room.status != "scheduled":
        if scheduled_at is not None:
            raise Problem(409, "invalid-transition", "This room is no longer scheduled")
        return room
    if not moved and (scheduled_at is None or not room.covered.get("_needs_time")):
        return room
    room.external_ref = ref
    room.scheduled_at = scheduled_at
    room.covered = {**room.covered, "_needs_time": scheduled_at is None}
    room.version += 1
    if title:
        room.title = title
    if interviewer and interviewer != room.interviewer_id:
        room.interviewer_id = interviewer
        await db.execute(
            update(LiveParticipant)
            .where(
                LiveParticipant.tenant_id == tenant,
                LiveParticipant.live_session_id == room.id,
                LiveParticipant.role == "interviewer",
            )
            .values(
                user_id=interviewer, consent_status="pending", consent_at=None, otp_verified=False
            )
        )
    await db.execute(
        update(Session)
        .where(Session.tenant_id == tenant, Session.id == room.session_id)
        .values(external_ref=ref)
    )
    return room
