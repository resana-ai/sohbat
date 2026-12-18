"""Publishing from services: validated, thin events through the outbox, and audit records."""

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.events import outbox
from sohbat_api.events.catalog import EVENTS, PARTITION_KEYS
from sohbat_api.security import Principal
from sohbat_api.services.common import now


def publish(
    session: AsyncSession, event_type: str, data: dict[str, Any], *, tenant_id: str | None
) -> str:
    """Validate ``data`` against the event's model (a stray field raises) and queue it."""
    payload = EVENTS[event_type](**data).model_dump(mode="json")
    return outbox.emit(
        session,
        type=event_type,
        subject=str(payload[PARTITION_KEYS[event_type]]),
        data=payload,
        tenant_id=tenant_id,
    )


def invitation_changed(session: AsyncSession, invitation: Any, status: str) -> None:
    publish(
        session,
        "sohbat.invitation.status_changed",
        {
            "invitation_id": invitation.id,
            "interview_id": invitation.interview_id,
            "tenant_id": invitation.tenant_id,
            "external_ref": invitation.external_ref,
            "status": status,
            "changed_at": now(),
        },
        tenant_id=invitation.tenant_id,
    )


def audit(
    session: AsyncSession,
    principal: Principal | None,
    *,
    tenant_id: str | None,
    action: str,
    target: str,
    details: dict[str, Any] | None = None,
    actor: str | None = None,
) -> None:
    """Append to Core's tamper-evident audit log; ``details`` hold no personal data."""
    outbox.audit(
        session,
        tenant_id=tenant_id,
        actor=actor or (principal.sub if principal else "system"),
        agent=principal.agent if principal else None,
        action=action,
        target=target,
        details=details,
    )


def stamp(value: datetime | None) -> str | None:
    return value.isoformat().replace("+00:00", "Z") if value else None
