"""Replay bookings in both Kafka/API orders, without granting Vaght any interview access."""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from support import published_round

from sohbat_api.db import system_session
from sohbat_api.events import consumer, handlers
from sohbat_api.models.live import LiveSession
from sohbat_api.security import Principal, current_principal
from sohbat_api.settings import get_settings
from sohbat_common.cloudevents import dumps, make_event

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

PATH = "/v1/integrations/vaght/rooms"
REQUEST = {
    "booking_id": "bkg_1",
    "previous_booking_id": None,
    "event_type_id": "et_support",
    "interviewer_id": "usr_interviewer",
    "scheduled_at": "2026-12-20T06:30:00Z",
    "title": "Support interview",
}


def service(org: str = "org_test") -> Principal:
    return Principal(
        sub="vaght-api",
        kind="service",
        client_id="vaght-api",
        product="vaght",
        scopes=frozenset({"sohbat.bookings:write"}),
        org_id=org,
    )


async def emit(app: Any, kind: str, tenant: str = "org_test", **fields: Any) -> None:
    event = make_event(
        type=f"vaght.booking.{kind}",
        subject="booking",
        source="https://vaght.test",
        tenant_id=tenant,
        data={"tenant_id": tenant, **fields},
    )
    await consumer.handle(
        app.state.sessionmaker, app.state.platform, handlers.HANDLERS, dumps(event)
    )


async def test_booking_before_and_after_room_creation(client: AsyncClient, app: Any) -> None:
    await published_round(client)
    get_settings().vaght_enabled = True
    assert (await client.post(PATH, json=REQUEST)).status_code == 403
    app.dependency_overrides[current_principal] = service
    assert (
        await client.post(PATH, json={**REQUEST, "interviewer_id": "usr_other"})
    ).status_code == 403
    await emit(
        app,
        "created",
        booking_id="bkg_1",
        event_type_id="et_support",
        location_kind="sohbat",
        host_ids=["hst_1"],
        source="page",
    )
    response = await client.post(PATH, json=REQUEST)
    assert response.status_code == 201, response.text
    first = response.json()
    assert set(first) == {"id", "room_url"}
    assert first["room_url"].endswith("/live/" + first["id"])
    assert (await client.post(PATH, json=REQUEST)).json() == first
    assert (await client.get("/v1/live-sessions/" + first["id"])).status_code == 403

    moved = {
        **REQUEST,
        "booking_id": "bkg_2",
        "previous_booking_id": "bkg_1",
        "scheduled_at": "2026-12-22T06:30:00Z",
    }
    assert (await client.post(PATH, json=moved)).json() == first
    await emit(
        app, "rescheduled", booking_id="bkg_2", previous_booking_id="bkg_1", rescheduled_by="host"
    )
    await emit(app, "cancelled", tenant="org_other", booking_id="bkg_2")
    await emit(app, "cancelled", booking_id="bkg_1")
    async with system_session(app.state.sessionmaker) as db:
        room = (await db.scalars(select(LiveSession))).one()
        assert room.interviewer_id == "usr_interviewer"
        assert room.scheduled_at.day == 22
        assert room.status == "scheduled"
        assert room.external_ref == "vaght:bkg_2"

    app.dependency_overrides[current_principal] = lambda: service("org_other")
    assert (await client.delete(PATH + "/" + first["id"])).status_code == 404
    app.dependency_overrides[current_principal] = service
    await emit(app, "cancelled", booking_id="bkg_2")
    assert (await client.delete(PATH + "/" + first["id"])).status_code == 204
    assert (await client.post(PATH, json=moved)).status_code == 409


async def test_only_a_configured_or_unambiguous_kit_is_eligible(
    client: AsyncClient, app: Any
) -> None:
    kit = await published_round(client)
    await published_round(client, title="Another role")
    app.dependency_overrides[current_principal] = service
    assert (await client.post(PATH, json=REQUEST)).status_code == 404
    get_settings().vaght_enabled = True
    assert (await client.post(PATH, json=REQUEST)).status_code == 409
    get_settings().vaght_kits = {"et_support": kit["kit_id"]}
    assert (await client.post(PATH, json=REQUEST)).status_code == 201
