"""Reactions to Core and partner events (spec §9 "رویدادهای مصرفی").

Every handler runs in a system session after its CloudEvent id was recorded, so a redelivered event
changes nothing twice (``processed_events``). Vaght's events are consumed only behind
``SOHBAT_VAGHT_ENABLED`` and idempotently on ``booking_id``.
"""

import json
from typing import Any

import structlog
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.events.consumer import Handler
from sohbat_api.models.interviews import Interview, Invitation
from sohbat_api.models.live import LiveSession
from sohbat_api.models.org import EvaluationJob
from sohbat_api.models.sessions import AsyncUpload, Consent, Recording, Session
from sohbat_api.platform import Platform
from sohbat_api.platform.http import valid_identifier
from sohbat_api.services import bookings, invites, privacy
from sohbat_api.services.blob import BlobStore, build_blob_store, key_for
from sohbat_api.services.common import bind_tenant, contact_hmac, dec, normalize_contact, now
from sohbat_api.services.events import audit
from sohbat_api.settings import get_settings
from sohbat_common.bus import Bus, MemoryBus

log = structlog.get_logger()
TOPICS = [
    "core.dsr",
    "core.consent",
    "core.user",
    "core.member",
    "core.entitlement",
    "core.org",
    "core.product",
    "core.message",
]
MESSAGE_REF = "sohbat:inv:"  # the ``ref`` of every invitation message (README "Events")
_resources: dict[str, Any] = {}


def resources() -> tuple[Bus, BlobStore]:
    """The bus and blob store handlers use (set by the consumer's ``main``; in-memory in tests)."""
    if "bus" not in _resources:
        _resources["bus"] = MemoryBus()
    if "blob" not in _resources:
        _resources["blob"] = build_blob_store(get_settings())
    return _resources["bus"], _resources["blob"]


async def _all_tenants(session: AsyncSession) -> list[str]:
    return list((await session.scalars(select(Invitation.tenant_id).distinct())).all())


async def _candidate_invitations(
    session: AsyncSession, subject: dict[str, Any]
) -> list[Invitation]:
    """Invitations of the person asking: by account, and by e-mail/phone for each organisation
    (contact keys are per tenant, so we compute them per tenant)."""
    found: dict[str, Invitation] = {}
    if subject.get("user_id"):
        for inv in (
            await session.scalars(
                select(Invitation).where(Invitation.resana_user_id == subject["user_id"])
            )
        ).all():
            found[inv.id] = inv
    contacts = [*subject.get("emails", []), *subject.get("phones", [])]
    if contacts:
        # the key covers one contact of an invitation (the phone, when both were given), so the
        # encrypted pair is compared as well
        wanted = {normalize_contact(c) for c in contacts}
        rows = await session.stream(
            select(Invitation.id, Invitation.tenant_id, Invitation.phone_enc, Invitation.email_enc)
            .where(or_(Invitation.phone_enc.is_not(None), Invitation.email_enc.is_not(None)))
            .execution_options(yield_per=500)
        )
        matched = [
            row.id
            async for row in rows
            if wanted
            & {
                normalize_contact(value)
                for value in (dec(row.tenant_id, row.phone_enc), dec(row.tenant_id, row.email_enc))
                if value
            }
        ]
        if matched:
            for inv in (
                await session.scalars(select(Invitation).where(Invitation.id.in_(matched)))
            ).all():
                found[inv.id] = inv
        for tenant in await _all_tenants(session):
            keys = [contact_hmac(tenant, c) for c in contacts]
            for inv in (
                await session.scalars(
                    select(Invitation).where(
                        Invitation.tenant_id == tenant, Invitation.contact_hmac.in_(keys)
                    )
                )
            ).all():
                found[inv.id] = inv
    return list(found.values())


async def on_dsr_requested(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Export or erase what Sohbat holds on the person, then tell Core."""
    data = event["data"]
    products = data.get("products", ["sohbat"])
    if (
        not valid_identifier(data.get("dsr_id"))
        or not isinstance(products, list)
        or "sohbat" not in products
    ):
        return
    bus, blob = resources()
    subject = data.get("subject", {})
    invitations = await _candidate_invitations(session, subject)
    user_id = subject.get("user_id")
    if data.get("kind") == "delete":
        counts = {"sessions": 0}
        for inv in invitations:
            for sess in (
                await session.scalars(select(Session).where(Session.invitation_id == inv.id))
            ).all():
                from sohbat_api.services import sessions as sessions_service

                await sessions_service.erase(session, sess, bus, blob)
                audit(
                    session,
                    None,
                    tenant_id=sess.tenant_id,
                    actor="system",
                    action="session.deleted_dsr",
                    target=sess.id,
                    details={"dsr_id": data["dsr_id"]},
                )
                counts["sessions"] += 1
            inv.phone_enc = inv.email_enc = inv.token_enc = None
            inv.candidate_name_enc = ""
        if user_id:
            counts["practice"] = (await privacy.erase_user(session, platform, bus, blob, user_id))[
                "sessions"
            ]
        await platform.report_dsr_result(dsr_id=data["dsr_id"], status="completed")
        log.info("dsr_deleted", dsr_id=data["dsr_id"], **counts)
        return
    package = await privacy.candidate_export(
        session, user_id or "", subject.get("emails", []), subject.get("phones", [])
    )
    package["interviews"] = [
        *package["interviews"],
        *[
            {
                "invitation_id": i.id,
                "interview_id": i.interview_id,
                "status": i.status,
                "external_ref": i.external_ref,
            }
            for i in invitations
            if not (user_id and i.resana_user_id == user_id)
        ],
    ]
    file_id = await platform.store_file(
        filename=f"sohbat-{data['dsr_id']}.json",
        content_type="application/json",
        data=json.dumps(package, ensure_ascii=False, indent=2).encode(),
        purpose="dsr",
        org_id=None,
    )
    await platform.report_dsr_result(
        dsr_id=data["dsr_id"], status="completed", export_file_id=file_id
    )


async def on_consent_revoked(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """A revoked grant stops processing: recordings of that session go, queued evaluation stops."""
    data = event.get("data")
    if not isinstance(data, dict) or data.get("product") not in (None, "sohbat"):
        return
    grant_id = data.get("grant_id")
    tenant = event.get("tenantid", data.get("org_id"))
    if not valid_identifier(grant_id) or not valid_identifier(tenant):
        return
    if data.get("org_id", tenant) != tenant:
        return
    _, blob = resources()
    rows = (
        await session.scalars(
            select(Consent)
            .where(
                Consent.tenant_id == tenant,
                Consent.core_grant_id == grant_id,
                Consent.granted.is_(True),
                Consent.revoked_at.is_(None),
            )
            .with_for_update()
        )
    ).all()
    for consent in rows:
        if data.get("purpose") not in (None, consent.purpose, f"sohbat.{consent.purpose}"):
            continue
        if not consent.session_id:
            continue
        sess = await session.get(Session, consent.session_id, with_for_update=True)
        if sess is None or sess.tenant_id != tenant:
            continue
        consent.revoked_at = now()
        await bind_tenant(session, sess.tenant_id)
        if consent.purpose == "recording":
            sess.recording_consent = False
            # A pending audio part must not survive revocation or block finishing in text.
            await blob.delete_prefix(key_for(sess.tenant_id, "async", sess.id, ""))
            await session.execute(
                delete(AsyncUpload).where(
                    AsyncUpload.tenant_id == tenant, AsyncUpload.session_id == sess.id
                )
            )
            for rec in (
                await session.scalars(
                    select(Recording).where(
                        Recording.tenant_id == tenant,
                        Recording.session_id == sess.id,
                        Recording.deleted_at.is_(None),
                    )
                )
            ).all():
                await blob.delete(rec.s3_key)
                rec.deleted_at = now()
        if consent.purpose == "model_improvement":
            sess.training_consent = False
        await session.execute(
            update(EvaluationJob)
            .where(
                EvaluationJob.tenant_id == tenant,
                EvaluationJob.session_id == sess.id,
                EvaluationJob.status.in_(("queued",)),
            )
            .values(status="dead", error="consent revoked")
        )
        audit(
            session,
            None,
            tenant_id=sess.tenant_id,
            actor="system",
            action="consent.revoked",
            target=sess.id,
            details={"purpose": consent.purpose},
        )


async def on_user_deleted(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    user_id = event["data"].get("user_id")
    if not user_id:
        return
    bus, blob = resources()
    await privacy.erase_user(session, platform, bus, blob, user_id)
    await privacy.handle_candidate_deletion(session, bus, blob, user_id=user_id)


async def on_member_removed(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """The person no longer works there: their scheduled live sessions are cancelled (spec §9)."""
    data = event["data"]
    await bind_tenant(session, data["org_id"])
    rows = (
        await session.scalars(
            select(LiveSession).where(
                LiveSession.tenant_id == data["org_id"],
                LiveSession.interviewer_id == data["user_id"],
                LiveSession.status.in_(("scheduled", "live")),
            )
        )
    ).all()
    for live in rows:
        live.status = "cancelled"
    audit(
        session,
        None,
        tenant_id=data["org_id"],
        actor="system",
        action="member.removed",
        target=data["user_id"],
        details={"live_cancelled": len(rows)},
    )


async def on_entitlement_changed(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Entitlements are read from Core when needed, never cached here: nothing to refresh."""
    log.info("entitlement_changed", org=event["data"].get("org_id"), plan=event["data"].get("plan"))


async def _close_rounds(session: AsyncSession, org_id: str, reason: str) -> int:
    await bind_tenant(session, org_id)
    rounds = (
        await session.scalars(
            select(Interview).where(Interview.tenant_id == org_id, Interview.status == "open")
        )
    ).all()
    for interview in rounds:
        await invites.close_interview(session, interview)
    for live in (
        await session.scalars(
            select(LiveSession).where(
                LiveSession.tenant_id == org_id, LiveSession.status.in_(("scheduled",))
            )
        )
    ).all():
        live.status = "cancelled"
    audit(
        session,
        None,
        tenant_id=org_id,
        actor="system",
        action=f"org.{reason}",
        target=org_id,
        details={"rounds_closed": len(rounds)},
    )
    return len(rounds)


async def on_org_closed(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    """The organisation is closed: its open rounds close and no invitation is sent; what exists
    (reports, recordings) is kept only until the retention the organisation had set."""
    await _close_rounds(session, event["data"]["org_id"], "closed")


async def on_product_uninstalled(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Sohbat was uninstalled for the organisation: Core refuses this product's calls there from
    now on, so its rounds close the same way (candidates are not left with a link that fails)."""
    data = event["data"]
    if data.get("product") == "sohbat":
        await _close_rounds(session, data["org_id"], "uninstalled")


async def on_message_failed(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Core could not deliver an invitation message (a bounce, an opt-out, a failed number): the
    invitation keeps the reason, so the recruiter sees it and can send it another way."""
    data = event["data"]
    ref = str(data.get("ref") or "")
    if data.get("product") not in {None, "sohbat"} or not ref.startswith(MESSAGE_REF):
        return
    tenant = data.get("org_id") or event.get("tenantid")
    if not tenant:
        return
    await bind_tenant(session, tenant)
    inv = await session.get(Invitation, ref.removeprefix(MESSAGE_REF).split(":")[0])
    if inv is None:
        return
    inv.delivery = [
        *inv.delivery,
        {
            "at": now().isoformat(),
            "failed": data.get("reason") or "failed",
            "channel": data.get("channel"),
        },
    ]


# --- Vaght (optional) ----------------------------------------------------------------------
def _booking_tenant(event: dict[str, Any]) -> str | None:
    tenant = event["data"].get("tenant_id")
    if not get_settings().vaght_enabled or not tenant or tenant != event.get("tenantid"):
        return None
    return str(tenant)


async def on_booking_created(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """The event may arrive before the scheduling call. Host IDs are Vaght IDs, not user IDs."""
    tenant, data = _booking_tenant(event), event["data"]
    if tenant and data.get("location_kind") == "sohbat":
        room = await bookings.schedule(
            session, get_settings(), tenant, data["booking_id"], event_type_id=data["event_type_id"]
        )
        if room is None:
            log.info("vaght_booking_without_kit", booking=data["booking_id"])


async def on_booking_rescheduled(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    tenant, data = _booking_tenant(event), event["data"]
    if tenant:
        await bookings.schedule(
            session,
            get_settings(),
            tenant,
            data["booking_id"],
            previous=data["previous_booking_id"],
        )


async def on_booking_cancelled(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    tenant = _booking_tenant(event)
    if tenant:
        room = await bookings.room_for(session, tenant, event["data"]["booking_id"])
        if room and room.status == "scheduled":
            room.status = "cancelled"
            room.version += 1


HANDLERS: dict[str, Handler] = {
    "core.dsr.requested": on_dsr_requested,
    "core.consent.revoked": on_consent_revoked,
    "core.user.deleted": on_user_deleted,
    "core.member.removed": on_member_removed,
    "core.entitlement.changed": on_entitlement_changed,
    "core.org.closed": on_org_closed,
    "core.product.uninstalled": on_product_uninstalled,
    "core.message.failed": on_message_failed,
    "vaght.booking.created": on_booking_created,
    "vaght.booking.rescheduled": on_booking_rescheduled,
    "vaght.booking.cancelled": on_booking_cancelled,
}


def topics() -> list[str]:
    return [*TOPICS, *(["vaght.booking"] if get_settings().vaght_enabled else [])]
