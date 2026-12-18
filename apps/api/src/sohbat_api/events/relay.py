"""Outbox relay: publish committed events to Kafka in order, then mark them (``python -m
sohbat_api.events.relay``).
"""

import json
import signal
from typing import Any, Protocol

import anyio
import structlog
from sqlalchemy import func, select

from sohbat_api.db import SessionMaker, create_sessionmaker, system_session
from sohbat_api.errors import Problem
from sohbat_api.events.outbox import AUDIT_TOPIC
from sohbat_api.models.platform import OutboxEvent
from sohbat_api.observability import EVENTS_PUBLISHED
from sohbat_api.settings import get_settings
from sohbat_common.coreclient import CoreError
from sohbat_common.logs import configure_logging

log = structlog.get_logger()
REFUSALS = {400, 403, 404, 413, 422}


class Producer(Protocol):
    async def send_and_wait(
        self, topic: str, value: bytes, key: bytes, headers: list[tuple[str, bytes]]
    ) -> object: ...


class Auditor(Protocol):
    async def audit_event(
        self,
        *,
        org_id: str,
        actor: dict[str, Any],
        action: str,
        subject: str | None = None,
        meta: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> None: ...


def set_aside(entry: OutboxEvent, action: str) -> None:
    """Never silently: the row keeps the mark that ``/metrics`` counts, and the log has an error."""
    about_deletion = any(word in action for word in ("delet", "eras", "purge", "dsr"))
    entry.refused = "deletion" if about_deletion else "entry"
    log.error("audit_entry_refused", event_id=entry.id, action=action, kind=entry.refused)


def refused(exc: Problem) -> bool:
    """Core has read this very entry and will never take it: the organisation removed the product
    or is closed, or the entry is malformed. Anything else (Core is away or busy, our own sign-in
    failed) says nothing about the entry, so it waits."""
    cause = exc.__cause__
    return (cause.status if isinstance(cause, CoreError) else exc.status) in REFUSALS


async def _audit(auditor: Auditor, entry: OutboxEvent) -> bool:
    """One audit entry into Core's trail. ``False`` = Core is away: try again later. An entry Core
    refuses for good is logged; one that belongs to no organisation has no trail there."""
    event = json.loads(entry.payload)
    org_id = event.get("tenantid")
    if not isinstance(org_id, str) or not org_id.startswith("org_"):
        return True  # a person's own space (practice) has no organisation trail
    data = event.get("data", {})
    actor: dict[str, Any] = {
        "type": "agent" if data.get("agent") else "user",
        "id": data.get("actor"),
    }
    if data.get("agent"):
        actor["agent"] = data["agent"]
    try:
        await auditor.audit_event(
            org_id=org_id,
            actor=actor,
            action=str(data.get("action", "")),
            subject=data.get("target"),
            meta=data.get("details") or {},
            idempotency_key=entry.id,
        )
    except Problem as exc:
        if not refused(exc):
            return False
        set_aside(entry, str(data.get("action")))
    return True


async def relay_once(
    sessionmaker: SessionMaker,
    producer: Producer,
    batch: int = 200,
    auditor: Auditor | None = None,
) -> int:
    """Publish due events, and hand due audit entries to Core. Each has its own transaction: while
    Core is away the entries wait in the outbox and the events of everybody still go out."""
    async with system_session(sessionmaker) as session:
        rows = (
            await session.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.published_at.is_(None), OutboxEvent.topic != AUDIT_TOPIC)
                .order_by(OutboxEvent.created_at, OutboxEvent.id)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for event in rows:
            await producer.send_and_wait(
                event.topic,
                value=event.payload,
                key=event.key.encode(),
                headers=[("content-type", b"application/cloudevents+json")],
            )
            event.published_at = func.now()
            EVENTS_PUBLISHED.labels(event.topic).inc()
    sent = len(rows)
    if auditor is None:
        return sent
    async with system_session(sessionmaker) as session:
        entries = (
            await session.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.published_at.is_(None), OutboxEvent.topic == AUDIT_TOPIC)
                .order_by(OutboxEvent.created_at, OutboxEvent.id)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for entry in entries:
            if not await _audit(auditor, entry):
                break
            entry.published_at = func.now()
            EVENTS_PUBLISHED.labels(entry.topic).inc()
            sent += 1
    return sent


async def main() -> None:  # pragma: no cover - exercised against Kafka in the compose e2e stack
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.kafka_bootstrap is None:
        log.warning("relay_disabled", reason="SOHBAT_KAFKA_BOOTSTRAP is not set")
        return
    from aiokafka import AIOKafkaProducer

    from sohbat_api.main import build_platform

    engine, sessionmaker = create_sessionmaker(str(settings.database_url))
    platform = build_platform(settings)
    producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap, enable_idempotence=True, acks="all"
    )
    stop = anyio.Event()
    await producer.start()
    try:
        async with anyio.create_task_group() as tg:

            async def watch_signals() -> None:
                with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
                    async for _ in signals:
                        stop.set()
                        return

            tg.start_soon(watch_signals)
            while not stop.is_set():
                sent = await relay_once(sessionmaker, producer, auditor=platform)
                if sent == 0:
                    with anyio.move_on_after(0.5):
                        await stop.wait()
            tg.cancel_scope.cancel()
    finally:
        await producer.stop()
        await platform.aclose()
        await engine.dispose()


if __name__ == "__main__":
    anyio.run(main)
