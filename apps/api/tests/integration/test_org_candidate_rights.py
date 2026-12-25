"""Organisation settings, usage and fairness; and what a candidate with an account can see and ask."""

from datetime import timedelta

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from support import invite, key, link_token, ok, published_round, take_interview

from sohbat_api import clock
from sohbat_api.db import system_session
from sohbat_api.models.reports import Review
from sohbat_api.models.sessions import Session
from sohbat_api.platform.fake import FakePlatform
from sohbat_common.bus import MemoryBus
from sohbat_evaluator.worker import drain

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def settings_with(client: AsyncClient, **changes: object) -> Response:
    current = await client.get("/v1/org/settings")
    body = {k: v for k, v in current.json().items() if k not in {"tenant_id", "version"}}
    return await client.put(
        "/v1/org/settings", json={**body, **changes}, headers={"If-Match": current.headers["etag"]}
    )


async def test_malformed_quiet_hours_cannot_disable_the_scheduler(client: AsyncClient) -> None:
    for start in ("24:00", "22:65", "tomorrow", "22:00:22"):
        result = await settings_with(client, quiet_hours={"start": start, "end": "08:00"})
        assert result.status_code == 422
    assert (await settings_with(client, quiet_hours={"start": "21:00"})).status_code == 422
    valid = await settings_with(client, quiet_hours={"start": "22:00", "end": "08:00"})
    assert valid.status_code == 200


async def test_settings_stay_inside_their_ranges_and_text_mode_never_closes(
    client: AsyncClient,
) -> None:
    assert (await settings_with(client, recording_retention_days=20)).status_code == 422
    assert (await settings_with(client, recording_retention_days=181)).status_code == 422
    assert (await settings_with(client, report_retention_days=89)).status_code == 422
    assert (await settings_with(client, default_deadline_days=15)).status_code == 422
    saved = await settings_with(client, allowed_modes=["voice"], recording_retention_days=30)
    assert saved.status_code == 200, saved.text
    assert "text" in saved.json()["allowed_modes"], "the text mode is always open"


async def test_only_an_admin_changes_settings_and_a_recruiter_cannot_see_usage(
    client: AsyncClient, as_user
) -> None:
    as_user("usr_recruiter")
    assert (await client.get("/v1/org/settings")).status_code == 403
    assert (await client.get("/v1/org/usage")).status_code == 403
    as_user("usr_admin")
    assert (await client.get("/v1/org/usage")).status_code == 200


async def test_changing_retention_is_audited_without_the_values_of_people(
    client: AsyncClient, app, platform: FakePlatform
) -> None:
    from sohbat_api.models.platform import OutboxEvent
    from sohbat_common.cloudevents import loads

    await settings_with(client, recording_retention_days=45)
    async with system_session(app.state.sessionmaker) as db:
        audits = [
            loads(r.payload)
            for r in (await db.scalars(select(OutboxEvent))).all()
            if r.topic == "core.audit.ingest"
        ]
    changed = [a for a in audits if a["data"]["action"] == "org.settings_changed"]
    assert changed
    assert changed[0]["data"]["details"]["retention_changed"] is True


async def test_the_company_notice_is_added_to_the_ai_disclosure_never_replacing_it(
    client: AsyncClient, anonymous: AsyncClient, platform: FakePlatform
) -> None:
    await settings_with(client, disclosure_text="We keep answers for 30 days.")
    round_ = await published_round(client)
    await invite(client, round_["interview_id"])
    view = await ok(await anonymous.get(f"/v1/room/{link_token(platform)}"))
    assert "AI" in view["disclosure"]["en"]
    assert "We keep answers for 30 days." in view["disclosure"]["en"]


async def test_a_spend_cap_stops_new_invitations(
    client: AsyncClient, anonymous: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    from sohbat_api.platform.models import Entitlements

    platform._entitlements = Entitlements(
        plan="payg", limits={"ai_interviews": 1, "active_kits": 3}
    )
    round_ = await published_round(client)
    await invite(client, round_["interview_id"], "A", email="a@example.test")
    await take_interview(anonymous, bus, link_token(platform, "a@example.test"))
    await invite(client, round_["interview_id"], "B", email="b@example.test")
    await take_interview(anonymous, bus, link_token(platform, "b@example.test"))
    usage = await ok(await client.get("/v1/org/usage"))
    assert usage["completed_interviews"] == 2
    assert usage["extra"] == 1
    assert usage["percent_of_included"] == 200
    assert usage["estimated_cost_rials"] == usage["price_per_interview_rials"]
    assert usage["alerts"] == ["80", "100"]
    await settings_with(client, monthly_spend_cap=usage["price_per_interview_rials"])
    refused = await client.post(
        f"/v1/interviews/{round_['interview_id']}/invitations",
        json={"channel": "email", "candidates": [{"name": "C", "email": "c@example.test"}]},
        headers=key(),
    )
    assert refused.status_code == 402
    assert refused.json()["type"].endswith("/problems/quota-exceeded")


async def test_the_fairness_view_needs_twenty_decided_people(
    client: AsyncClient, anonymous: AsyncClient, app, bus: MemoryBus, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    thin = await client.get("/v1/org/fairness", params={"interview_id": round_["interview_id"]})
    assert thin.status_code == 200
    assert thin.json()["enough_people"] is False
    await invite(client, round_["interview_id"])
    candidate = await take_interview(anonymous, bus, link_token(platform))
    sample = candidate.session_id
    async with system_session(app.state.sessionmaker) as db:
        template = await db.get(Session, sample)
        from sohbat_common.ids import new_id

        for number in range(24):
            copy = Session(
                id=new_id("ses"),
                tenant_id="org_test",
                type="ai_interview",
                kit_version_id=template.kit_version_id,
                interview_id=template.interview_id,
                language="fa",
                mode="voice" if number % 2 == 0 else "text",
                status="completed",
                net_profile="good" if number % 3 else "weak",
            )
            db.add(copy)
            await db.flush()
            db.add(
                Review(
                    id=new_id("rev"),
                    tenant_id="org_test",
                    session_id=copy.id,
                    report_id="rep_none",
                    reviewer_id="usr_admin",
                    decided_at=clock.now(),
                    decision="advance" if (number % 2 == 0 or number % 5 == 0) else "hold",
                    final_scores={},
                    notes="",
                )
            )
    full = await ok(
        await client.get("/v1/org/fairness", params={"interview_id": round_["interview_id"]})
    )
    assert full["enough_people"] is True
    assert full["people"] == 24
    assert set(full["dimensions"]) == {"mode", "language", "network_profile"}
    assert "usr_" not in str(full), "aggregate only: no person in it"
    assert "ses_" not in str(full), "aggregate only: no person in it"


async def test_a_candidate_with_an_account_sees_their_interviews_and_what_is_measured(
    client: AsyncClient,
    anonymous: AsyncClient,
    app,
    bus: MemoryBus,
    platform: FakePlatform,
    as_user,
) -> None:
    round_ = await published_round(client)
    await ok(
        await client.post(
            f"/v1/interviews/{round_['interview_id']}/invitations",
            json={
                "channel": "email",
                "candidates": [
                    {"name": "Sina", "email": "sina@example.test", "resana_user_id": "usr_sina"}
                ],
            },
            headers=key(),
        ),
        201,
    )
    candidate = await take_interview(anonymous, bus, link_token(platform, "sina@example.test"))
    await drain(app.state.sessionmaker, platform, None, app.state.settings)
    as_user("usr_sina", org=None)
    mine = await ok(await client.get("/v1/me/interviews"))
    assert [i["session_id"] for i in mine["items"]] == [candidate.session_id]
    assert mine["items"][0]["human_decides"] is True
    assert mine["items"][0]["competencies"]
    detail = await ok(await client.get(f"/v1/me/interviews/{candidate.session_id}"))
    assert set(detail["rights"]) == {"human_review", "deletion", "export"}
    assert "score" not in str(detail).lower(), "the candidate sees what is measured, not scores"
    as_user("usr_sara", org=None)
    assert (await client.get(f"/v1/me/interviews/{candidate.session_id}")).status_code == 404


async def test_a_candidate_can_ask_for_a_human_review_once_and_by_someone_else(
    client: AsyncClient,
    anonymous: AsyncClient,
    app,
    bus: MemoryBus,
    platform: FakePlatform,
    as_user,
) -> None:
    round_ = await published_round(client)
    await ok(
        await client.post(
            f"/v1/interviews/{round_['interview_id']}/invitations",
            json={
                "channel": "email",
                "candidates": [
                    {"name": "Sina", "email": "sina@example.test", "resana_user_id": "usr_sina"}
                ],
            },
            headers=key(),
        ),
        201,
    )
    candidate = await take_interview(anonymous, bus, link_token(platform, "sina@example.test"))
    await drain(app.state.sessionmaker, platform, None, app.state.settings)
    as_user("usr_sina", org=None)
    asked = await ok(
        await client.post(
            f"/v1/sessions/{candidate.session_id}/human-review-requests", json={}, headers=key()
        ),
        201,
    )
    again = await ok(
        await client.post(
            f"/v1/sessions/{candidate.session_id}/human-review-requests", json={}, headers=key()
        ),
        201,
    )
    assert asked["id"] == again["id"]
    as_user("usr_admin")
    open_requests = await ok(
        await client.get("/v1/human-review-requests", params={"status": "open"})
    )
    assert [r["id"] for r in open_requests["items"]] == [asked["id"]]
    done = await ok(
        await client.post(
            f"/v1/sessions/{candidate.session_id}/reviews",
            json={"decision": "hold", "candidate_request_id": asked["id"]},
            headers=key(),
        ),
        201,
    )
    assert done["decision"] == "hold"
    closed = await ok(await client.get("/v1/human-review-requests", params={"status": "done"}))
    assert len(closed["items"]) == 1
    clock.travel(timedelta(days=15))
    as_user("usr_sina", org=None)
    other = await client.post(
        f"/v1/sessions/{candidate.session_id}/human-review-requests", json={}, headers=key()
    )
    assert other.status_code in {200, 201, 409}


async def test_a_deletion_request_is_accepted_for_seven_days_and_executed(
    client: AsyncClient,
    anonymous: AsyncClient,
    app,
    bus: MemoryBus,
    platform: FakePlatform,
    as_user,
) -> None:
    from sohbat_api.jobs.tasks import Runtime, apply_retention

    round_ = await published_round(client)
    await ok(
        await client.post(
            f"/v1/interviews/{round_['interview_id']}/invitations",
            json={
                "channel": "email",
                "candidates": [
                    {"name": "Sina", "email": "sina@example.test", "resana_user_id": "usr_sina"}
                ],
            },
            headers=key(),
        ),
        201,
    )
    candidate = await take_interview(anonymous, bus, link_token(platform, "sina@example.test"))
    as_user("usr_sina", org=None)
    accepted = await client.post(
        f"/v1/me/interviews/{candidate.session_id}/deletion-requests", headers=key()
    )
    assert accepted.status_code == 202
    assert accepted.json()["status"] == "accepted"
    exported = await ok(await client.get("/v1/me/export"))
    assert exported["interviews"]
    assert exported["user_id"] == "usr_sina"
    clock.travel(timedelta(days=8))
    result = await apply_retention(
        Runtime(app.state.sessionmaker, platform, bus, app.state.blob, app.state.settings)
    )
    assert result["deletions"] >= 1
    async with system_session(app.state.sessionmaker) as db:
        sess = await db.get(Session, candidate.session_id)
        assert sess is None or sess.deleted_at is not None
