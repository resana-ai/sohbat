"""The Core client sends and reads exactly what Resana Core v2's Platform API documents."""

import json
from typing import Any

import httpx
import pytest

from sohbat_api.errors import Problem
from sohbat_api.platform.http import HttpPlatform
from sohbat_api.platform.models import Notification, Recipient
from sohbat_api.settings import Settings
from sohbat_common.ai import AiUnavailable

pytestmark = pytest.mark.anyio


class Core:
    """A Core stand-in that records requests and answers from a table."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.answers: dict[tuple[str, str], tuple[int, Any]] = {}

    def answer(self, method: str, path: str, body: Any = None, status: int = 200) -> None:
        self.answers[(method, f"/platform/v1{path}")] = (status, body)

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "svc-token", "expires_in": 3600})
        status, body = self.answers.get((request.method, request.url.path), (404, {"detail": "no"}))
        if isinstance(body, bytes):
            return httpx.Response(status, content=body)
        return httpx.Response(status, json=body)

    def last(self) -> httpx.Request:
        return self.requests[-1]

    def sent(self) -> Any:
        return json.loads(self.last().content)


@pytest.fixture
def core() -> Core:
    return Core()


@pytest.fixture
def platform(core: Core) -> HttpPlatform:
    settings = Settings(
        database_url="postgresql+asyncpg://u:p@localhost/x",
        oidc_issuer="http://core.test",
        oidc_jwks_url="http://core.test/jwks",
        secret_key="k" * 40,
        platform_api_url="http://core.test/platform/v1",
        platform_token_url="http://core.test/oauth/token",
        platform_client_secret="s",
    )
    return HttpPlatform(settings, transport=httpx.MockTransport(core.handler))


async def test_the_client_signs_in_with_its_manifest_client(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer("POST", "/authz/check", {"allowed": True, "role": "owner"})
    await platform.authz_check(subject="user:usr_1", relation="member", object="org:org_1")
    token_call = core.requests[0]
    assert token_call.url.path == "/oauth/token"
    assert b"grant_type=client_credentials" in token_call.content
    assert b"scope=platform" in token_call.content
    assert token_call.headers["authorization"].startswith("Basic ")
    assert core.last().headers["authorization"] == "Bearer svc-token"


async def test_authz_check_names_the_org_and_is_cached(core: Core, platform: HttpPlatform) -> None:
    core.answer("POST", "/authz/check", {"allowed": True, "role": "recruiter"})
    for _ in range(3):
        assert await platform.authz_check(
            subject="user:usr_1", relation="recruiter", object="org:org_1"
        )
    assert sum(1 for r in core.requests if r.url.path.endswith("/authz/check")) == 1
    assert core.last().headers["x-resana-org"] == "org_1"
    assert core.sent() == {"user": "user:usr_1", "relation": "recruiter", "object": "org:org_1"}


async def test_members_are_read_with_their_org_roles(core: Core, platform: HttpPlatform) -> None:
    core.answer(
        "GET",
        "/orgs/org_1/members",
        {
            "items": [
                {
                    "user_id": "usr_1",
                    "name": "Negar",
                    "role": "owner",
                    "department": None,
                    "avatar_url": None,
                }
            ]
        },
    )
    members = await platform.org_members("org_1")
    assert [(m.user_id, m.role) for m in members] == [("usr_1", "owner")]


async def test_a_one_time_code_binds_to_the_link(core: Core, platform: HttpPlatform) -> None:
    core.answer(
        "POST",
        "/otp",
        {
            "otp_id": "otp_1",
            "id": "otp_1",
            "expires_at": "2026-12-01T10:00:00Z",
            "destination_masked": "0912***67",
        },
        201,
    )
    challenge = await platform.send_otp(
        destination="09121234567", purpose="public_link", binding="pl_1"
    )
    assert challenge.id == "otp_1"
    assert core.sent() == {
        "destination": "09121234567",
        "purpose": "public_link",
        "binding": "pl_1",
    }
    core.answer(
        "POST", "/otp/otp_1/verify", {"verified": False, "reason": "wrong", "attempts_left": 2}
    )
    assert await platform.verify_otp(otp_id="otp_1", code="1", binding="pl_1") is False
    core.answer("POST", "/otp/otp_1/verify", {"verified": True, "bound_hash": "pl_1"})
    assert await platform.verify_otp(otp_id="otp_1", code="2", binding="pl_1") is True
    assert await platform.verify_otp(otp_id="otp_1", code="2", binding="pl_2") is False


async def test_a_notification_names_a_template_of_the_manifest(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer("POST", "/notifications", {"id": "ntf_1"}, 201)
    ntf = Notification(
        recipient=Recipient(user_id="usr_1"),
        template="sohbat.report_ready",
        data={"title": "t", "message": "m", "link": "http://x"},
        channels=["in_app"],
        org_id="org_1",
        idempotency_key="sohbat:report:rep_1",
    )
    assert await platform.notify(ntf) == "ntf_1"
    assert core.last().headers["idempotency-key"] == "sohbat:report:rep_1"
    body = core.sent()
    assert body["template"] == "sohbat.report_ready"
    assert body["recipient"]["user_id"] == "usr_1"
    assert "idempotency_key" not in body


async def test_a_message_keeps_no_copy_of_the_candidate_and_carries_its_ref(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer("POST", "/messages", {"id": "msg_1"}, 202)
    await platform.send_message(
        channel="sms",
        to="09121234567",
        text="hi",
        subject=None,
        org_id="org_1",
        locale="fa",
        idempotency_key="sohbat:inv:sinv_1:send",
        ref="sohbat:inv:sinv_1",
    )
    body = core.sent()
    assert body["retain_recipient"] is False
    assert body["transactional"] is True
    assert body["ref"] == "sohbat:inv:sinv_1"
    assert body["body"] == "hi"
    assert core.last().headers["idempotency-key"] == "sohbat:inv:sinv_1:send"


async def test_uploads_use_the_internal_link_and_bytes_come_back_raw(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer(
        "POST",
        "/files",
        {
            "id": "file_1",
            "file_id": "file_1",
            "upload_url": "http://core.test/up",
            "expires_at": "2026-12-01T10:00:00Z",
        },
        201,
    )
    upload = await platform.create_upload(
        filename="a.csv", content_type="text/csv", size=3, purpose="export", org_id="org_1"
    )
    assert upload.file_id == "file_1"
    assert core.last().url.params["for"] == "service"
    core.answer("GET", "/files/file_1/content", b"a,b\n")
    assert await platform.file_content("file_1") == b"a,b\n"
    core.answer(
        "GET", "/files/file_1/url", {"url": "http://core.test/dl", "ttl": 300, "for": "browser"}
    )
    assert await platform.file_url("file_1", ttl_seconds=300) == "http://core.test/dl"
    assert core.last().url.params["for"] == "browser"


async def test_a_grant_and_a_data_request_answer(core: Core, platform: HttpPlatform) -> None:
    core.answer("POST", "/grants", {"id": "grt_1", "grant_id": "grt_1"}, 201)
    assert (
        await platform.create_grant(
            subject="usr_1", audience="sohbat", purpose="sohbat.recording", data=["ses_1"]
        )
        == "grt_1"
    )
    assert core.sent()["subject"] == "usr_1"
    core.answer("POST", "/dsr/dsr_1/result", {"ok": True})
    await platform.report_dsr_result(dsr_id="dsr_1", status="completed", export_file_id="file_9")
    assert core.sent() == {"status": "completed", "export_file_id": "file_9"}


async def test_room_grants_distinguish_workspace_from_product(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer("POST", "/grants", {"id": "grt_interview"}, 201)
    grant = await platform.create_grant(
        subject="usr_candidate",
        audience="sohbat",
        org_id="org_interview",
        purpose="sohbat.recording",
        data=["ses_interview"],
    )
    assert grant == "grt_interview"
    assert core.last().headers["x-resana-org"] == "org_interview"
    assert core.last().headers["idempotency-key"]
    assert core.sent() == {
        "subject": "usr_candidate",
        "audience": "sohbat",
        "org_id": "org_interview",
        "purpose": "sohbat.recording",
        "data": ["ses_interview"],
    }
    core.answer("POST", "/grants", {"id": None}, 201)
    with pytest.raises(Problem):
        await platform.create_grant(
            subject="usr_candidate",
            audience="sohbat",
            org_id="org_interview",
            purpose="sohbat.recording",
            data=["ses_interview"],
        )


async def test_entitlements_read_core_v2_flags_and_unlimited_counts(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer(
        "GET",
        "/entitlements",
        {
            "plan": "sohbat-team",
            "limits": {"ai_interviews": 100, "active_kits": None, "api": 1},
            "features": {"api": 1, "mcp": 0},
        },
    )
    ent = await platform.entitlements("org_1")
    assert ent.limit("active_kits") == -1
    assert ent.limit("ai_interviews") == 100
    assert ent.features == ["api"]
    assert core.last().headers["x-resana-org"] == "org_1"


async def test_usage_is_reported_with_one_key_per_interview(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer("POST", "/usage", {"accepted": True, "replayed": False}, 202)
    await platform.report_usage(
        org_id="org_1", metric="ai_interview", quantity=1, idempotency_key="sohbat:usage:ses_1"
    )
    assert core.last().headers["idempotency-key"] == "sohbat:usage:ses_1"
    assert core.sent()["unit"] == "ai_interview"
    assert core.sent()["org_id"] == "org_1"


async def test_policy_and_approval_for_an_agents_outward_action(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer(
        "POST",
        "/policies/check",
        {"decision": "approval", "reason": "outward", "tool_class": "outward"},
    )
    assert (
        await platform.policy_check(
            agent="a",
            on_behalf_of="user:usr_1",
            action="sohbat.invite_to_ai_interview",
            org_id="org_1",
            run_id="run_1",
            arguments={"x": 1},
        )
        == "approval"
    )
    assert core.sent()["arguments"] == {"x": 1}
    assert core.sent()["run_id"] == "run_1"
    assert "payload" not in core.sent()
    core.answer("POST", "/approvals", {"id": "apv_1"}, 201)
    assert (
        await platform.request_approval(
            agent="a",
            on_behalf_of="user:usr_1",
            action="sohbat.invite_to_ai_interview",
            summary="s",
            payload={"x": 1},
            org_id="org_1",
        )
        == "apv_1"
    )
    assert core.sent()["payload"] == {"x": 1}
    assert "run_id" not in core.sent()


async def test_the_audit_trail_entry(core: Core, platform: HttpPlatform) -> None:
    core.answer("POST", "/audit/events", {"accepted": True, "id": "aud_1", "hash": "h"}, 202)
    await platform.audit_event(
        org_id="org_1",
        actor={"type": "user", "id": "usr_1"},
        action="report.viewed",
        subject="ses_1",
        meta={},
    )
    assert core.last().headers["x-resana-org"] == "org_1"
    assert core.sent()["action"] == "report.viewed"


async def test_a_prompt_runs_through_the_ai_layer_and_reads_its_output(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer(
        "POST",
        "/ai/chat/completions",
        {
            "output": {"score": 3},
            "prompt_version": "prompts/sohbat/evaluator.score_competency.v1@2",
            "model_version": "route-fast",
        },
    )
    result = await platform.ai_run(
        "evaluator.score_competency.v1", {"a": 1}, locale="en", org_id="org_1"
    )
    assert result.output == {"score": 3}
    assert result.prompt_version.endswith("@2")
    body = core.sent()
    assert body["prompt_id"] == "prompts/sohbat/evaluator.score_competency.v1"
    assert body["input"] == {"a": 1}


async def test_when_no_model_answers_the_ai_is_unavailable_not_an_error(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer("POST", "/ai/chat/completions", {"detail": "no model"}, 502)
    with pytest.raises(AiUnavailable):
        await platform.ai_run("kit.draft_from_jd.v1", {}, locale="fa", org_id="org_1")


async def test_prompts_are_registered_with_their_product_prefix(
    core: Core, platform: HttpPlatform
) -> None:
    core.answers = {
        ("PUT", f"/platform/v1/ai/prompts/prompts/sohbat/{n}"): (200, {})
        for n in (
            "conductor.select_probe.v1",
            "evaluator.score_competency.v1",
            "evaluator.practice_feedback.v1",
            "kit.draft_from_jd.v1",
            "kit.lint_fairness.v1",
            "practice.job_template.v1",
            "copilot.scorecard_draft.v1",
            "copilot.summary.v1",
        )
    }
    assert await platform.register_prompts() == 8


async def test_a_missing_thing_is_a_404_and_an_outage_is_a_503(
    core: Core, platform: HttpPlatform
) -> None:
    with pytest.raises(Problem) as missing:
        await platform.get_user("usr_nobody")
    assert missing.value.status == 404
    core.answer("GET", "/orgs/org_1", {"detail": "down"}, 500)
    with pytest.raises(Problem) as down:
        await platform.org_profile("org_1")
    assert down.value.status == 503


async def test_when_every_ai_place_is_taken_the_next_caller_uses_the_rules_at_once(
    core: Core, platform: HttpPlatform
) -> None:
    core.answer("POST", "/ai/chat/completions", {"output": {"score": 3}})
    places = platform._ai_slots
    taken = 0
    while not places.locked():
        await places.acquire()
        taken += 1
    assert taken == 4
    with pytest.raises(AiUnavailable, match="busy"):
        await platform.ai_run("kit.draft_from_jd.v1", {}, locale="fa", org_id="org_1")
    assert core.requests == []
    places.release()
    assert (await platform.ai_run("kit.draft_from_jd.v1", {}, org_id="org_1")).output == {
        "score": 3
    }


async def test_an_id_never_leads_to_another_address_of_core(
    core: Core, platform: HttpPlatform
) -> None:
    client = platform
    seen = core.requests
    core.answer("GET", "/users/read:2026.a-b", {"id": "read:2026.a-b", "name": "Sam"})
    for value in (
        "",
        ".",
        "..",
        "../",
        "%2e%2e%2f",
        "a/b",
        "a?b",
        "a#b",
        "a b",
        "a\nb",
        "۱۲",
        "{id}",
    ):
        with pytest.raises(Problem):
            await client.get_user(value)
        with pytest.raises(Problem):
            await client.org_profile(value)
        with pytest.raises(Problem):
            await client.org_members(value)
        with pytest.raises(Problem):
            await client.verify_otp(otp_id=value, code="example", binding="example")
        with pytest.raises(Problem):
            await client.file_content(value)
        with pytest.raises(Problem):
            await client.file_url(value)
        with pytest.raises(Problem):
            await client.delete_file(value)
        with pytest.raises(Problem):
            await client.revoke_grant(value)
        with pytest.raises(Problem):
            await client.report_dsr_result(dsr_id=value, status="done")
    assert seen == []
    await client.get_user("read:2026.a-b")
    asked = [r.url.raw_path for r in seen if not r.url.path.endswith("/token")]
    assert asked == [b"/platform/v1/users/read%3A2026.a-b"]
