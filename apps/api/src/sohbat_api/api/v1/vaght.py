"""A scheduler may reserve a room, never read a transcript or decide an interview."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import select

from sohbat_api.access import LEVELS, ROLE_LEVEL
from sohbat_api.deps import PlatformDep, SettingsDep, TenantDB
from sohbat_api.errors import STANDARD_ERRORS, Problem, problem_responses
from sohbat_api.idempotency import IdempotentRoute
from sohbat_api.models.live import LiveSession
from sohbat_api.security import CurrentPrincipal, Principal
from sohbat_api.services.bookings import schedule
from sohbat_api.services.events import audit

router = APIRouter(
    prefix="/integrations/vaght",
    tags=["live"],
    route_class=IdempotentRoute,
    responses=problem_responses(*STANDARD_ERRORS),
)


class RoomReservation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    booking_id: str = Field(pattern=r"^bkg_[a-zA-Z0-9]+$", max_length=40)
    previous_booking_id: str | None = Field(
        default=None, pattern=r"^bkg_[a-zA-Z0-9]+$", max_length=40
    )
    event_type_id: str = Field(min_length=1, max_length=40)
    interviewer_id: str = Field(min_length=1, max_length=40)
    title: str = Field(max_length=120)
    scheduled_at: AwareDatetime


async def scheduler(principal: CurrentPrincipal, settings: SettingsDep) -> Principal:
    if not settings.vaght_enabled:
        raise Problem(404, "feature-off", "Vaght scheduling is disabled")
    if (
        principal.kind != "service"
        or principal.product != "vaght"
        or principal.client_id != "vaght-api"
        or "sohbat.bookings:write" not in principal.scopes
        or not principal.org_id
    ):
        raise Problem(403, "forbidden", "Vaght service token and organisation required")
    return principal


Scheduler = Annotated[Principal, Depends(scheduler)]


@router.post("/rooms", status_code=201, operation_id="reserve_vaght_room")
async def reserve(
    body: RoomReservation,
    who: Scheduler,
    db: TenantDB,
    settings: SettingsDep,
    platform: PlatformDep,
) -> dict[str, str]:
    tenant = who.org_id or ""
    members = await platform.org_members(tenant)
    if not any(
        m.user_id == body.interviewer_id and ROLE_LEVEL.get(m.role, 0) >= LEVELS["interviewer"]
        for m in members
    ):
        raise Problem(403, "forbidden", "The host cannot interview for this organisation")
    room = await schedule(
        db,
        settings,
        tenant,
        body.booking_id,
        previous=body.previous_booking_id,
        event_type_id=body.event_type_id,
        interviewer=body.interviewer_id,
        scheduled_at=body.scheduled_at,
        title=body.title,
    )
    if room is None:
        raise Problem(409, "kit-not-published", "Select one published kit for this event type")
    audit(db, who, tenant_id=tenant, action="live.scheduled", target=room.id)
    return {"id": room.id, "room_url": room.room_url}


@router.delete("/rooms/{room_id}", status_code=204, operation_id="cancel_vaght_room")
async def cancel(room_id: str, who: Scheduler, db: TenantDB) -> Response:
    room = await db.scalar(
        select(LiveSession)
        .where(
            LiveSession.id == room_id,
            LiveSession.tenant_id == who.org_id,
            LiveSession.external_ref.startswith("vaght:"),
        )
        .with_for_update()
    )
    if room is None:
        raise Problem(404, "not-found", "Room not found")
    if room.status == "scheduled":
        room.status = "cancelled"
        room.version += 1
        audit(db, who, tenant_id=room.tenant_id, action="live.cancelled", target=room.id)
    elif room.status != "cancelled":
        raise Problem(409, "invalid-transition", "This room is no longer scheduled")
    return Response(status_code=204)
