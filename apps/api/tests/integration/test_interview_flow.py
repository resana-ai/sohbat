"""An AI interview round end to end: kit, invitation, the room, the interviewer, the report."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from support import invite, link_token, ok, published_round, take_interview, validate_event

from sohbat_api import clock
from sohbat_api.db import system_session
from sohbat_api.models.platform import OutboxEvent
from sohbat_api.models.sessions import Consent
from sohbat_api.platform.fake import FakePlatform
from sohbat_common.bus import MemoryBus
from sohbat_common.cloudevents import loads
from sohbat_evaluator.worker import drain

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def outbox(app, topic_prefix: str) -> list[dict]:
    async with system_session(app.state.sessionmaker) as session:
        rows = (await session.scalars(select(OutboxEvent))).all()
    return [loads(r.payload) for r in rows if r.topic.startswith(topic_prefix)]


async def test_the_whole_round(
    client: AsyncClient,
    anonymous: AsyncClient,
    app,
    bus: MemoryBus,
    platform: FakePlatform,
) -> None:
    round_ = await published_round(client)
    sent = await invite(
        client, round_["interview_id"], external_ref="kadr:app_01J2P2TWHQF7E060CZNQWZ4CHV"
    )
    assert sent["items"][0]["status"] == "sent"
    assert platform.sent, "the invitation went out through Core's message API"
    assert "AI" in platform.sent[-1]["text"] or "هوش مصنوعی" in platform.sent[-1]["text"]
    token = link_token(platform, "mehdi@example.test")

    candidate = await take_interview(anonymous, bus, token)
    assert candidate.session_id

    await drain(app.state.sessionmaker, platform, None, app.state.settings)
    sessions = await ok(await client.get(f"/v1/interviews/{round_['interview_id']}/sessions"))
    assert len(sessions["items"]) == 1
    item = sessions["items"][0]
    assert item["external_ref"] == "kadr:app_01J2P2TWHQF7E060CZNQWZ4CHV"

    report = await ok(await client.get(f"/v1/sessions/{candidate.session_id}/report"))
    assert report["needs_human_review"] is True
    assert report["status"] in {"ready", "draft"}
    assert report["kit_version"]["id"] == round_["kit_version_id"]
    scored = [c for c in report["competencies"] if c["score"] != "insufficient_evidence"]
    assert scored, "a structured interview gives evidence for at least one competency"
    for competency in scored:
        assert competency["evidence"], "every score has at least one quote"
        assert all(e["verified"] for e in competency["evidence"])
        assert all(e["end_ms"] > e["start_ms"] for e in competency["evidence"])
    assert "overall" not in report
    assert "hire" not in str(report.get("recommendation", "")).lower()

    published = await outbox(app, "sohbat.")
    for event in published:
        validate_event(event)
    events = [e["type"] for e in published]
    assert {
        "sohbat.session.completed",
        "sohbat.report.ready",
        "sohbat.invitation.status_changed",
    } <= set(events)
    assert "sohbat.session.completed" in events
    assert "sohbat.report.ready" in events
    ready = next(
        e for e in await outbox(app, "sohbat.report") if e["type"] == "sohbat.report.ready"
    )
    assert ready["data"]["needs_human_review"] is True
    assert "score" not in str(ready["data"])
    assert "quote" not in str(ready["data"])
    assert ready["data"]["external_ref"] == "kadr:app_01J2P2TWHQF7E060CZNQWZ4CHV"
    assert ready["tenantid"] == "org_test"

    report_path = f"/v1/sessions/{candidate.session_id}/report"
    requested = {"kadr_application": "app_01J2P2TWHQF7E060CZNQWZ4CHV"}
    result = await client.get(report_path, params=requested)
    assert result.status_code == 200
    assert "no-store" in result.headers["cache-control"]
    assert (
        await client.get(report_path, params={"kadr_application": "app_01J2P2TWHQF7E060CZNQWZ4CHA"})
    ).status_code == 404
    async with system_session(app.state.sessionmaker) as session:
        grant = await session.scalar(
            select(Consent).where(
                Consent.session_id == candidate.session_id, Consent.purpose == "ai_processing"
            )
        )
        assert grant is not None
        grant.revoked_at = clock.now()
        await session.commit()
    assert (await client.get(report_path, params=requested)).status_code == 403
