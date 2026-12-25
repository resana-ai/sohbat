"""Events in and out, and the scheduled jobs: idempotent consumption, erasure, retention, expiry."""

from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from support import ANSWERS, Candidate, invite, key, link_token, ok, published_round, take_interview

from sohbat_api import clock
from sohbat_api.db import system_session
from sohbat_api.events import consumer, handlers
from sohbat_api.jobs.tasks import (
    TASKS,
    Runtime,
    apply_retention,
    close_orphans,
    expire_invitations,
    reconcile_usage,
    remind_invitations,
    send_invitations,
)
from sohbat_api.models.interviews import Interview, Invitation
from sohbat_api.models.org import OrgSettings
from sohbat_api.models.platform import OutboxEvent, ProcessedEvent
from sohbat_api.models.sessions import AsyncUpload, Consent, Recording, Session, TranscriptSegment
from sohbat_api.platform.fake import FakePlatform
from sohbat_api.services import invites
from sohbat_api.services.blob import key_for
from sohbat_common.bus import MemoryBus
from sohbat_common.cloudevents import dumps, loads, make_event
from sohbat_evaluator.worker import drain

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def event(
    type_: str, data: dict[str, Any], *, tenant: str | None = "org_test", id_: str | None = None
) -> bytes:
    return dumps(
        make_event(
            type=type_,
            source="http://core.test",
            subject="x",
            data=data,
            tenant_id=tenant,
            event_id=id_,
        )
    )


def runtime(app: Any, platform: FakePlatform, bus: MemoryBus) -> Runtime:
    return Runtime(app.state.sessionmaker, platform, bus, app.state.blob, app.state.settings)


async def finished_session(
    client, anonymous, app, bus, platform, *, recording=False, email="mehdi@example.test"
):
    round_ = await published_round(client)
    await invite(client, round_["interview_id"], email=email, external_ref="ats:1")
    candidate = await take_interview(
        anonymous, bus, link_token(platform, email), recording=recording
    )
    await drain(app.state.sessionmaker, platform, None, app.state.settings)
    return round_, candidate


async def test_an_event_is_processed_once(app, platform: FakePlatform) -> None:
    raw = event("core.entitlement.changed", {"org_id": "org_test", "plan": "team"}, id_="evt_same")
    handled = [
        await consumer.handle(app.state.sessionmaker, platform, handlers.HANDLERS, raw)
        for _ in range(3)
    ]
    assert handled == [True, False, False]
    async with system_session(app.state.sessionmaker) as db:
        assert await db.scalar(select(func.count()).select_from(ProcessedEvent)) == 1


async def test_an_unknown_event_is_ignored(app, platform: FakePlatform) -> None:
    raw = event("core.something.else", {})
    assert not await consumer.handle(app.state.sessionmaker, platform, handlers.HANDLERS, raw)


async def test_a_data_request_exports_then_erases_what_sohbat_holds(
    client: AsyncClient, anonymous: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    handlers._resources.update({"bus": bus, "blob": app.state.blob})
    round_, candidate = await finished_session(client, anonymous, app, bus, platform)
    subject = {"user_id": None, "emails": ["mehdi@example.test"], "phones": []}
    await consumer.handle(
        app.state.sessionmaker,
        platform,
        handlers.HANDLERS,
        event(
            "core.dsr.requested",
            {"dsr_id": "dsr_1", "kind": "access", "subject": subject, "products": ["sohbat"]},
        ),
    )
    assert platform.dsr_results[-1]["status"] == "completed"
    assert platform.dsr_results[-1]["file"]
    export = platform.files[platform.dsr_results[-1]["file"]].decode()
    assert candidate.session_id in export or round_["interview_id"] in export
    await consumer.handle(
        app.state.sessionmaker,
        platform,
        handlers.HANDLERS,
        event(
            "core.dsr.requested",
            {"dsr_id": "dsr_2", "kind": "delete", "subject": subject, "products": ["sohbat"]},
        ),
    )
    assert platform.dsr_results[-1] == {"dsr_id": "dsr_2", "status": "completed", "file": None}
    async with system_session(app.state.sessionmaker) as db:
        assert (await db.scalar(select(Invitation.candidate_name_enc))) == "", "the name goes too"
    async with system_session(app.state.sessionmaker) as db:
        sess = await db.get(Session, candidate.session_id)
        assert sess is None or sess.deleted_at is not None
        left = await db.scalar(
            select(func.count())
            .select_from(TranscriptSegment)
            .where(TranscriptSegment.session_id == candidate.session_id)
        )
        assert left == 0, "the transcript is erased"
        inv = await db.scalar(select(Invitation))
        assert inv.phone_enc is None
        assert inv.email_enc is None


async def test_an_erasure_finds_an_invitation_with_two_contacts_by_either(
    client: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    """The invitation's key covers the phone when both were given; the e-mail alone must do too."""
    handlers._resources.update({"bus": bus, "blob": app.state.blob})
    round_ = await published_round(client)
    for name, email, phone in (
        ("Mehdi Rezaei", "mehdi@example.test", "+989121110001"),
        ("Leila Karimi", "leila@example.test", "+989121110002"),
    ):
        await invite(client, round_["interview_id"], name, email=email, phone=phone)
    subject = {"user_id": None, "emails": ["mehdi@example.test"], "phones": []}
    await consumer.handle(
        app.state.sessionmaker,
        platform,
        handlers.HANDLERS,
        event(
            "core.dsr.requested",
            {"dsr_id": "dsr_3", "kind": "delete", "subject": subject, "products": ["sohbat"]},
        ),
    )
    assert platform.dsr_results[-1]["status"] == "completed"
    async with system_session(app.state.sessionmaker) as db:
        rows = (await db.scalars(select(Invitation))).all()
    left = [r for r in rows if r.email_enc is not None]
    assert len(rows) == 2
    assert len(left) == 1
    assert left[0].phone_enc is not None
    assert left[0].candidate_name_enc


async def test_revoking_the_recording_consent_deletes_the_recording(
    client: AsyncClient, anonymous: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    handlers._resources.update({"bus": bus, "blob": app.state.blob})
    _, candidate = await finished_session(client, anonymous, app, bus, platform, recording=True)
    async with system_session(app.state.sessionmaker) as db:
        sess = await db.get(Session, candidate.session_id)
        assert sess.recording_consent is True
        db.add(
            Recording(
                id="rec_1",
                tenant_id="org_test",
                session_id=sess.id,
                s3_key="org_test/rec_1.ogg",
                bytes_total=4,
                duration_sec=5,
                retention_until=clock.now() + timedelta(days=90),
            )
        )
        assert sess is not None
        row = await db.scalar(
            select(Consent).where(Consent.session_id == sess.id, Consent.purpose == "recording")
        )
        row.core_grant_id = "grt_rec"
    await app.state.blob.put("org_test/rec_1.ogg", b"OggS", "audio/ogg")
    await consumer.handle(
        app.state.sessionmaker,
        platform,
        handlers.HANDLERS,
        event(
            "core.consent.revoked",
            {
                "grant_id": "grt_rec",
                "org_id": "org_test",
                "product": "sohbat",
                "purpose": "sohbat.recording",
            },
        ),
    )
    async with system_session(app.state.sessionmaker) as db:
        sess = await db.get(Session, candidate.session_id)
        assert sess.recording_consent is False
        live = await db.scalar(
            select(func.count()).select_from(Recording).where(Recording.deleted_at.is_(None))
        )
        assert live == 0


async def test_only_the_exact_grant_and_tenant_stop_an_in_progress_upload(
    client: AsyncClient, anonymous: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    handlers._resources.update({"bus": bus, "blob": app.state.blob})
    round_ = await published_round(client)
    await ok(
        await client.post(
            f"/v1/interviews/{round_['interview_id']}/invitations",
            json={
                "channel": "email",
                "candidates": [
                    {
                        "name": "Candidate",
                        "email": "reader@example.test",
                        "resana_user_id": "usr_reader",
                    },
                ],
            },
            headers=key(),
        ),
        201,
    )
    candidate = Candidate(anonymous, link_token(platform, "reader@example.test"))
    await candidate.open()
    await ok(await candidate.consent(recording=True))
    await candidate.join(mode="async")
    sid = candidate.session_id
    base = f"/v1/sessions/{sid}"
    state = await ok(await anonymous.get(base + "/state", headers=candidate.auth))
    started = await ok(
        await anonymous.post(
            base + "/async-answers",
            headers=candidate.auth,
            json={
                "question_id": state["questions"][0]["id"],
                "text": ANSWERS[0],
                "bytes_total": 10,
                "content_type": "audio/webm",
                "duration_ms": 20000,
            },
        ),
        201,
    )
    upload = started["tus"]["path"]
    sent = await anonymous.patch(
        upload,
        content=b"01234",
        headers={
            **candidate.auth,
            "Upload-Offset": "0",
            "Content-Type": "application/offset+octet-stream",
        },
    )
    assert sent.status_code == 204
    prefix = key_for("org_test", "async", sid, "")
    assert await app.state.blob.count_prefix(prefix) == 1
    async with system_session(app.state.sessionmaker) as db:
        row = await db.scalar(
            select(Consent).where(Consent.session_id == sid, Consent.purpose == "recording")
        )
        assert row is not None
        grant = row.core_grant_id
    assert grant
    assert platform.grants[grant] == {
        "org_id": "org_test",
        "subject": "usr_reader",
        "audience": "sohbat",
        "purpose": "sohbat.recording",
        "data": [sid],
    }

    async def consume(raw: bytes) -> bool:
        return await consumer.handle(app.state.sessionmaker, platform, handlers.HANDLERS, raw)

    kind = "core.consent.revoked"
    exact = {"grant_id": grant, "product": "sohbat", "purpose": "sohbat.recording"}
    for unrelated in (
        event(kind, {}),
        event(kind, {"grant_id": ""}),
        event(kind, {"grant_id": None}),
        event(kind, {**exact, "grant_id": "grt_different"}),
        event(kind, exact, tenant="org_other"),
        event(kind, exact, tenant=None),
        event(kind, {**exact, "org_id": "org_other"}),
        event(kind, {**exact, "product": "vaght"}),
        event(kind, {**exact, "purpose": "sohbat.model_improvement"}),
    ):
        await consume(unrelated)
    async with system_session(app.state.sessionmaker) as db:
        assert (await db.get(Session, sid)).recording_consent
        assert not await db.scalar(
            select(Consent).where(Consent.session_id == sid, Consent.revoked_at.is_not(None))
        )
    assert await app.state.blob.count_prefix(prefix) == 1
    assert (await anonymous.head(upload, headers=candidate.auth)).headers["upload-offset"] == "5"

    raw = event(kind, exact)
    assert await consume(raw)
    assert not await consume(raw)
    assert await app.state.blob.count_prefix(prefix) == 0
    async with system_session(app.state.sessionmaker) as db:
        assert not (await db.get(Session, sid)).recording_consent
        assert not await db.scalar(select(AsyncUpload).where(AsyncUpload.session_id == sid))
        revoked = (
            await db.scalars(
                select(Consent.purpose).where(
                    Consent.session_id == sid, Consent.revoked_at.is_not(None)
                )
            )
        ).all()
        assert revoked == ["recording"]
    assert (await anonymous.head(upload, headers=candidate.auth)).status_code == 404
    late = await anonymous.patch(
        upload, content=b"56789", headers={**candidate.auth, "Upload-Offset": "5"}
    )
    assert late.status_code == 404
    state = await ok(await anonymous.get(base + "/state", headers=candidate.auth))
    assert state["questions"][0]["answered"]
    assert state["recording"] is False
    result = await ok(
        await anonymous.post(base + "/end", headers=candidate.auth, json={"reason": "stop"})
    )
    assert result["completion"] == "partial"


async def test_a_closed_organisation_closes_its_rounds(
    client: AsyncClient, anonymous: AsyncClient, app, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    await consumer.handle(
        app.state.sessionmaker,
        platform,
        handlers.HANDLERS,
        event("core.org.closed", {"org_id": "org_test"}),
    )
    async with system_session(app.state.sessionmaker) as db:
        assert (await db.scalar(select(Interview.status))) == "closed"
        assert (await db.scalar(select(Invitation.status))) == "expired"
    token = link_token(platform)
    assert (await anonymous.get(f"/v1/room/{token}")).status_code == 410


async def test_uninstalling_sohbat_closes_its_rounds_but_another_product_does_not(
    client: AsyncClient, app, platform: FakePlatform
) -> None:
    await published_round(client)
    await consumer.handle(
        app.state.sessionmaker,
        platform,
        handlers.HANDLERS,
        event("core.product.uninstalled", {"org_id": "org_test", "product": "kadr"}),
    )
    async with system_session(app.state.sessionmaker) as db:
        assert (await db.scalar(select(Interview.status))) == "open"
    await consumer.handle(
        app.state.sessionmaker,
        platform,
        handlers.HANDLERS,
        event("core.product.uninstalled", {"org_id": "org_test", "product": "sohbat"}),
    )
    async with system_session(app.state.sessionmaker) as db:
        assert (await db.scalar(select(Interview.status))) == "closed"


async def test_a_failed_message_is_kept_on_its_invitation(
    client: AsyncClient, app, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    sent = await invite(client, round_["interview_id"])
    invitation_id = sent["items"][0]["id"]
    assert platform.sent[-1]["ref"] == f"sohbat:inv:{invitation_id}"
    await consumer.handle(
        app.state.sessionmaker,
        platform,
        handlers.HANDLERS,
        event(
            "core.message.failed",
            {
                "ref": f"sohbat:inv:{invitation_id}",
                "product": "sohbat",
                "reason": "permanent",
                "channel": "email",
                "org_id": "org_test",
            },
        ),
    )
    async with system_session(app.state.sessionmaker) as db:
        inv = await db.get(Invitation, invitation_id)
        assert any(d.get("failed") == "permanent" for d in inv.delivery)


async def test_a_removed_member_loses_their_scheduled_live_sessions(
    client: AsyncClient, app, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    live = await ok(
        await client.post(
            "/v1/live-sessions",
            json={
                "kit_id": round_["kit_id"],
                "title": "t",
                "source": "in_person",
                "interviewer_id": "usr_interviewer",
            },
            headers={"Idempotency-Key": "live-1"},
        ),
        201,
    )
    await consumer.handle(
        app.state.sessionmaker,
        platform,
        handlers.HANDLERS,
        event(
            "core.member.removed",
            {"org_id": "org_test", "user_id": "usr_interviewer", "reason": "removed"},
        ),
    )
    after = await ok(await client.get(f"/v1/live-sessions/{live['id']}"))
    assert after["status"] == "cancelled"


async def test_invitations_expire_after_the_deadline_and_say_so(
    client: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    clock.travel(timedelta(days=6))
    result = await expire_invitations(runtime(app, platform, bus))
    assert result["expired"] == 1
    again = await expire_invitations(runtime(app, platform, bus))
    assert again["expired"] == 0
    async with system_session(app.state.sessionmaker) as db:
        events = [loads(r.payload) for r in (await db.scalars(select(OutboxEvent))).all()]
    changed = [e for e in events if e["type"] == "sohbat.invitation.status_changed"]
    assert any(e["data"]["status"] == "expired" for e in changed)
    assert all("name" not in e["data"] and "phone" not in e["data"] for e in changed)


async def test_first_delivery_is_not_its_own_reminder(
    client: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    clock.travel(timedelta(hours=13))  # 23:00 in Tehran. Queue the initial invitation.
    await invite(client, round_["interview_id"])
    rt = runtime(app, platform, bus)
    clock.travel(timedelta(days=4, hours=11))  # The worker was down until 10:00.
    assert (await remind_invitations(rt))["reminded"] == 0, "no reminder before the link"
    assert (await send_invitations(rt))["sent"] == 1
    assert (await remind_invitations(rt))["reminded"] == 0, "no duplicate during this sweep"
    clock.travel(timedelta(minutes=15))
    assert (await remind_invitations(rt))["reminded"] == 1
    assert (await send_invitations(rt))["sent"] == 0


async def test_retry_in_final_window_does_not_issue_a_second_immediate_reminder(
    client: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    rt = runtime(app, platform, bus)
    clock.travel(timedelta(days=4, hours=23))  # First worker catches up at 09:00.
    assert (await remind_invitations(rt))["reminded"] == 1
    assert (await remind_invitations(rt))["reminded"] == 0
    clock.travel(timedelta(minutes=15))
    assert (await remind_invitations(rt))["reminded"] == 1
    assert (await remind_invitations(rt))["reminded"] == 0


async def test_dead_links_do_not_use_the_pending_delivery_budget(
    client: AsyncClient, app, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    clock.travel(timedelta(hours=13))
    await invite(client, round_["interview_id"])
    clock.travel(timedelta(days=6))
    await invite(client, round_["interview_id"], email="second@example.test")
    clock.travel(timedelta(hours=11))
    async with system_session(app.state.sessionmaker) as db:
        assert await invites.deliver_pending(db, platform, app.state.settings, limit=1) == 1
    async with system_session(app.state.sessionmaker) as db:
        rows = (await db.scalars(select(Invitation).order_by(Invitation.expires_at))).all()
        assert [row.status for row in rows] == ["created", "sent"]


async def test_a_quiet_tenant_does_not_block_the_next_and_a_retry_skips_claimed_links(
    client: AsyncClient, app, platform: FakePlatform, as_user
) -> None:
    clock.travel(timedelta(hours=13))
    first = await published_round(client)
    await invite(client, first["interview_id"])
    client.headers["X-Resana-Org"] = "org_other"
    as_user("usr_other", org="org_other")
    second = await published_round(client)
    await invite(client, second["interview_id"], email="second@example.test")

    async with system_session(app.state.sessionmaker) as db:
        org = await db.get(OrgSettings, "org_test")
        assert org
        org.quiet_hours = {"start": "22:00", "end": "12:00"}
    clock.travel(timedelta(hours=11))
    async with system_session(app.state.sessionmaker) as db:
        assert await invites.deliver_pending(db, platform, app.state.settings, limit=1) == 1
        async with system_session(app.state.sessionmaker) as retry:
            assert await invites.deliver_pending(retry, platform, app.state.settings) == 0
    assert [msg["to"] for msg in platform.sent] == ["second@example.test"]
    clock.travel(timedelta(hours=2))
    async with system_session(app.state.sessionmaker) as db:
        assert await invites.deliver_pending(db, platform, app.state.settings) == 1
    assert [msg["to"] for msg in platform.sent] == ["second@example.test", "mehdi@example.test"]


async def test_bad_legacy_quiet_hours_never_allow_contact_or_crash_the_sweep(
    client: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    clock.travel(timedelta(hours=13))
    await invite(client, round_["interview_id"], email="second@example.test")
    async with system_session(app.state.sessionmaker) as db:
        org = await db.get(OrgSettings, "org_test")
        assert org
        org.quiet_hours = {"start": "20:xx", "end": "08:00"}
    clock.travel(timedelta(days=3, hours=12))
    rt = runtime(app, platform, bus)
    assert (await send_invitations(rt))["sent"] == 0
    assert (await remind_invitations(rt))["reminded"] == 0
    async with system_session(app.state.sessionmaker) as db:
        org = await db.get(OrgSettings, "org_test")
        assert org
        org.quiet_hours = {"start": "22:00", "end": "08:00"}
    assert (await send_invitations(rt))["sent"] == 1
    assert (await remind_invitations(rt))["reminded"] == 1


async def test_at_most_two_reminders_and_never_in_quiet_hours(
    client: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    rt = runtime(app, platform, bus)
    clock.travel(timedelta(days=4, hours=2))  # 22 hours left, 12:00 in Tehran
    assert (await remind_invitations(rt))["reminded"] == 1
    assert (await remind_invitations(rt))["reminded"] == 0, "the second waits for the last 3 hours"
    clock.travel(timedelta(hours=19))  # 3.5 hours left, but 07:00 in Tehran: quiet hours
    assert (await remind_invitations(rt))["reminded"] == 0
    clock.travel(timedelta(hours=1, minutes=30))  # 08:30 in Tehran, 2 hours left
    assert (await remind_invitations(rt))["reminded"] == 1
    clock.travel(timedelta(minutes=30))
    assert (await remind_invitations(rt))["reminded"] == 0, "two reminders is the most"


async def test_usage_is_reported_once_per_completed_interview(
    client: AsyncClient, anonymous: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    await finished_session(client, anonymous, app, bus, platform)
    rt = runtime(app, platform, bus)
    first = await reconcile_usage(rt)
    second = await reconcile_usage(rt)
    assert len(platform.usage) == 1, platform.usage
    assert second == {"reported": 0, "failed": 0}, "everything was reported the first time"
    assert first["failed"] == 0
    _, quantity = next(iter(platform.usage.values()))
    assert quantity == 1


async def test_retention_removes_recordings_and_reports_and_audits_it(
    client: AsyncClient, anonymous: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    _, candidate = await finished_session(client, anonymous, app, bus, platform)
    clock.travel(timedelta(days=400))
    result = await apply_retention(runtime(app, platform, bus))
    assert result["reports"] >= 1
    async with system_session(app.state.sessionmaker) as db:
        left = await db.scalar(
            select(func.count())
            .select_from(TranscriptSegment)
            .where(TranscriptSegment.session_id == candidate.session_id)
        )
        assert left == 0
        audits = [
            loads(r.payload)
            for r in (await db.scalars(select(OutboxEvent))).all()
            if r.topic == "core.audit.ingest"
        ]
    assert any(
        "retention" in str(a["data"]["action"]) or "deleted" in str(a["data"]["action"])
        for a in audits
    )


async def test_every_job_has_a_name_and_a_schedule() -> None:
    assert {
        "expire_invitations",
        "send_invitations",
        "remind_invitations",
        "remind_plans",
        "close_orphans",
        "delete_practice_audio",
        "apply_retention",
        "reconcile_usage",
        "remind_reviews",
        "prebuild_audio",
        "requeue_stale_evaluations",
    } <= set(TASKS)


async def test_an_orphaned_session_is_interrupted_after_two_silent_minutes(
    client: AsyncClient, anonymous: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    from support import Candidate

    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    candidate = Candidate(anonymous, link_token(platform))
    await candidate.open()
    await ok(await candidate.consent())
    await candidate.join()
    async with system_session(app.state.sessionmaker) as db:
        sess = await db.get(Session, candidate.session_id)
        sess.status = "live"
    clock.travel(timedelta(seconds=200))
    bus._hb.clear()  # neither the room nor the interviewer has been heard from
    result = await close_orphans(runtime(app, platform, bus))
    assert result["interrupted"] == 1
    async with system_session(app.state.sessionmaker) as db:
        assert (await db.get(Session, candidate.session_id)).status == "interrupted"
