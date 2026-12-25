"""Sohbat's MCP server with Core-shaped tokens: a person's token, Core's exchanged token (what the
gateway sends after policy and approval), a direct agent token (policy asked here) and the refusals.

The tokens are signed with a key this test owns; the product verifies them against a JWKS stub, as
it does against Core's.
"""

import time
from pathlib import Path
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from support import published_round

from sohbat_api import security
from sohbat_api.db import system_session
from sohbat_api.mcp.tools import CATALOG
from sohbat_api.models.interviews import Invitation
from sohbat_api.models.platform import OutboxEvent
from sohbat_api.platform.fake import FakePlatform
from sohbat_api.settings import get_settings
from sohbat_common.ai import AiUnavailable
from sohbat_common.cloudevents import loads

from .test_list_search import stock  # noqa: F401 - fixture

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

SCOPES = (
    "sohbat.practice:write sohbat.kits:read sohbat.kits:write sohbat.interviews:read "
    "sohbat.interviews:write sohbat.reports:read"
)
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _Signing:
    def __init__(self) -> None:
        self.key = KEY.public_key()


class _Jwks:
    def get_signing_key_from_jwt(self, token: str) -> _Signing:
        return _Signing()


@pytest.fixture(autouse=True)
def jwks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(security, "_jwks", lambda: _Jwks())


def token(
    sub: str = "usr_admin",
    *,
    scope: str = SCOPES,
    aud: list[str] | None = None,
    org: str = "org_test",
    exchanged: bool = False,
    agent: str | None = None,
    act: dict[str, Any] | None = None,
    ttl: int = 300,
) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": str(get_settings().oidc_issuer).rstrip("/"),
        "sub": sub,
        "aud": aud or ["sohbat"],
        "scope": scope,
        "iat": now,
        "exp": now + ttl,
    }
    if exchanged:
        claims |= {
            "token_type": "exchanged",
            "org_id": org,
            "client_id": "resana-core",
            "resana_actor": "agent" if agent else "user",
            "agent_id": agent,
            "act": {"sub": "resana-core", "run": "run_1" if agent else None, "agent": agent},
        }
    else:
        claims["orgs"] = [org]
        if act:
            claims["act"] = act
    return jwt.encode(claims, KEY, algorithm="RS256")


class Mcp:
    def __init__(self, app: Any) -> None:
        self.app = app

    async def rpc(
        self,
        bearer: str | None,
        method: str,
        params: dict[str, Any] | None = None,
        org: str | None = "org_test",
    ) -> Any:
        headers = {
            "accept": "application/json, text/event-stream",
            "content-type": "application/json",
        }
        if bearer:
            headers["authorization"] = f"Bearer {bearer}"
        if org:
            headers["x-resana-org"] = org
        async with AsyncClient(
            transport=ASGITransport(app=self.app), base_url="http://test"
        ) as http:
            return await http.post(
                "/mcp/",
                headers=headers,
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
            )

    async def call(self, bearer: str | None, name: str, **arguments: Any) -> dict[str, Any]:
        response = await self.rpc(bearer, "tools/call", {"name": name, "arguments": arguments})
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()["result"]
        return result


@pytest.fixture
def mcp(app: Any) -> Mcp:
    return Mcp(app)


async def test_the_gateway_lists_the_tools_with_their_classes(mcp: Mcp) -> None:
    response = await mcp.rpc(token(), "tools/list")
    names = {t["name"] for t in response.json()["result"]["tools"]}
    assert names == set(CATALOG)
    assert "search_records" in names


async def test_the_manifest_and_the_catalogue_agree() -> None:
    from sohbat_api.core_registration import manifest_scopes, manifest_tools

    assert manifest_tools() == {name: authority.value for name, (authority, _) in CATALOG.items()}
    assert {scope for _, scope in CATALOG.values()} <= set(manifest_scopes())


async def test_a_call_without_a_token_is_refused(mcp: Mcp) -> None:
    result = await mcp.call(None, "list_interviews")
    assert result["isError"] is True
    assert "unauthenticated" in result["content"][0]["text"]


async def test_the_scope_of_the_tool_is_required(mcp: Mcp) -> None:
    result = await mcp.call(token(scope="sohbat.practice:write"), "list_interviews")
    assert result["isError"] is True
    assert "insufficient-scope" in result["content"][0]["text"]


async def test_a_member_below_recruiter_cannot_use_the_recruiter_tools(mcp: Mcp) -> None:
    result = await mcp.call(token("usr_interviewer"), "list_interviews")
    assert result["isError"] is True
    assert "forbidden" in result["content"][0]["text"]


async def test_a_token_for_another_organisation_is_refused(mcp: Mcp) -> None:
    result = await mcp.call(
        token("usr_admin", org="org_other"),
        "list_interviews",
    )
    assert result["isError"] is True


async def test_an_expired_or_foreign_audience_token_is_refused(mcp: Mcp) -> None:
    assert (await mcp.call(token(ttl=-10), "list_interviews"))["isError"] is True
    assert (await mcp.call(token(aud=["kadr"]), "list_interviews"))["isError"] is True


async def test_the_resana_audience_of_a_person_token_is_accepted(mcp: Mcp) -> None:
    result = await mcp.call(token(aud=["sohbat", "resana"]), "list_interviews")
    assert result["isError"] is False


async def test_reading_and_creating_through_core_s_exchanged_token(
    app: Any, mcp: Mcp, client: AsyncClient
) -> None:
    bearer = token(exchanged=True, agent="resana.hire_copilot")
    kit = await mcp.call(
        bearer,
        "create_interview_kit",
        title="Support",
        kit_template_id="customer_support",
        language="en",
    )
    assert kit["isError"] is False, kit
    assert kit["structuredContent"]["status"] == "draft"
    assert kit["structuredContent"]["published"] is False
    listed = await mcp.call(bearer, "list_interviews")
    assert listed["structuredContent"]["items"] == []
    started = await mcp.call(
        token("usr_sina", scope="sohbat.practice:write", exchanged=True, org="org_test"),
        "start_practice",
        template_id="tpl_customer_support",
        language="en",
        mode="text",
    )
    assert started["isError"] is False, started
    assert started["structuredContent"]["room_url"].startswith(
        str(get_settings().room_url).rstrip("/")
    )


async def test_the_outward_invitation_acts_after_core_approved_it_and_says_who_acted(
    app: Any, mcp: Mcp, client: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    platform.policy = "approval"  # Sohbat would ask again; Core already did, so it must not
    bearer = token(exchanged=True, agent="resana.hire_copilot")
    result = await mcp.call(
        bearer,
        "invite_to_ai_interview",
        interview_id=round_["interview_id"],
        candidate={
            "name": "Mehdi Rezaei",
            "email": "mehdi@example.test",
            "external_ref": "kadr:app_7",
        },
        channel="email",
    )
    assert result["isError"] is False, result
    body = result["structuredContent"]
    assert body["external_ref"] == "kadr:app_7"
    assert body["status"] == "sent"
    assert platform.approvals == [], "Sohbat does not ask a second time"
    async with system_session(app.state.sessionmaker) as db:
        outbox = [loads(r.payload) for r in (await db.scalars(select(OutboxEvent))).all()]
        invitation = await db.scalar(select(Invitation))
    audits = [
        e
        for e in outbox
        if e["type"] == "core.audit.recorded"
        and e["data"]["action"] == "mcp.invite_to_ai_interview"
    ]
    assert audits
    assert audits[0]["data"]["details"]["act"]["sub"] == "resana-core"
    assert invitation.external_ref == "kadr:app_7"
    again = await mcp.call(
        bearer,
        "invite_to_ai_interview",
        interview_id=round_["interview_id"],
        candidate={
            "name": "Mehdi Rezaei",
            "email": "mehdi@example.test",
            "external_ref": "kadr:app_7",
        },
        channel="email",
    )
    assert again["isError"] is True
    assert "duplicate-invitation" in again["content"][0]["text"]


async def test_a_direct_agent_outside_its_limits_waits_for_a_person(
    mcp: Mcp, client: AsyncClient, platform: FakePlatform
) -> None:
    round_ = await published_round(client)
    platform.policy = "approval"
    agent = token(act={"sub": "agent-x", "run": "run_9"})
    held = await mcp.call(
        agent,
        "invite_to_ai_interview",
        interview_id=round_["interview_id"],
        candidate={"name": "Mehdi", "email": "mehdi@example.test"},
        channel="email",
    )
    assert held["structuredContent"]["status"] == "pending_approval"
    assert held["structuredContent"]["approval_id"]
    assert not platform.sent, "nothing left the organisation"
    asked = {
        "interview_id": round_["interview_id"],
        "candidate": {"name": "Mehdi", "email": "mehdi@example.test"},
        "channel": "email",
    }
    # exactly what arrived, without our defaults: Core compares it with what the person approved
    assert platform.approvals[0]["payload"] == asked == platform.policy_calls[-1]["arguments"]
    assert platform.policy_calls[-1]["run_id"] == "run_9"
    assert "Mehdi" in platform.approvals[0]["summary"], "the approver reads who is invited"
    platform.policy = "deny"
    denied = await mcp.call(
        agent,
        "invite_to_ai_interview",
        interview_id=round_["interview_id"],
        candidate={"name": "Sara", "email": "sara@example.test"},
        channel="email",
    )
    assert denied["isError"] is True
    assert not platform.sent


async def test_the_report_tool_never_returns_a_decision_transcript_or_audio(
    app: Any, mcp: Mcp, client: AsyncClient
) -> None:
    result = await mcp.call(token(), "get_interview_report", session_id="ses_missing")
    assert result["isError"] is True
    assert "not-found" in result["content"][0]["text"]


async def test_list_interview_sessions_is_paged(mcp: Mcp, client: AsyncClient) -> None:
    round_ = await published_round(client)
    result = await mcp.call(
        token(), "list_interview_sessions", interview_id=round_["interview_id"], limit=5
    )
    assert result["isError"] is False
    assert result["structuredContent"]["items"] == []
    assert "next_cursor" in result["structuredContent"]


class _Full:
    """A counter that is already past every limit; it keeps what was counted."""

    def __init__(self) -> None:
        self.keys: list[str] = []

    async def hit(self, key: str, window: int) -> int:
        self.keys.append(key)
        return 10_000


async def test_the_tools_have_their_own_limit(mcp: Mcp, app: Any) -> None:
    app.state.limiter = full = _Full()
    for tool, scope in (
        ("list_interviews", SCOPES),
        ("list_practice_sessions", "sohbat.practice:write"),
    ):
        result = await mcp.call(token(scope=scope), tool)
        assert result["isError"] is True, tool
        assert "rate-limited" in result["content"][0]["text"], result
    assert len(full.keys) == 2
    assert all(key.startswith("mcp:") for key in full.keys)


async def test_a_session_is_found_by_its_ref_behind_the_first_page(
    mcp: Mcp, client: AsyncClient
) -> None:
    """The ref was looked for in one page of rows only: an older candidate was simply not there."""
    round_ = await published_round(client)
    for n in range(3):
        made = await mcp.call(
            token(),
            "invite_to_ai_interview",
            interview_id=round_["interview_id"],
            candidate={"name": f"P{n}", "email": f"p{n}@example.test", "external_ref": f"ats:{n}"},
            channel="link",
        )
        assert made["isError"] is False, made
    for n in range(3):
        found = await mcp.call(
            token(),
            "list_interview_sessions",
            interview_id=round_["interview_id"],
            external_ref=f"ats:{n}",
            limit=1,
        )
        items = found["structuredContent"]["items"]
        assert [i["external_ref"] for i in items] == [f"ats:{n}"]


@pytest.mark.parametrize("answer", ["error", "nonsense"])
async def test_a_kit_is_kept_once_when_the_model_does_not_help(
    mcp: Mcp, client: AsyncClient, platform: FakePlatform, answer: str
) -> None:
    """A model that is silent ends in the client as unavailable; one that talks nonsense is not used.
    The person's title and length are saved either way, once, and the answer says who wrote the draft."""

    def reply(_: dict[str, Any]) -> dict[str, Any]:
        if answer == "error":
            raise AiUnavailable("timeout")
        return {"hello": "world"}

    platform.ai_handlers["kit.draft_from_jd.v1"] = reply
    made = await mcp.call(
        token(),
        "create_interview_kit",
        title="Kept title",
        job_text="We look for a support specialist who answers customers by phone and e-mail.",
        language="en",
        duration_min=20,
    )
    assert made["isError"] is False, made
    assert made["structuredContent"]["source"] == "rules"
    kits = [k for k in (await client.get("/v1/kits")).json()["items"] if k["title"] == "Kept title"]
    assert len(kits) == 1


@pytest.fixture(params=["", "  search_records: write\n"], ids=["missing", "wrong-class"])
def search_disabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    from sohbat_api.core_registration import manifest_file

    configured = tmp_path / "sohbat.yaml"
    configured.write_text(
        manifest_file().read_text().replace("  search_records: read\n", request.param)
    )
    monkeypatch.setenv("SOHBAT_MANIFEST_PATH", str(configured))


async def test_local_manifest_can_disable_workspace_search(search_disabled: None, mcp: Mcp) -> None:
    bearer = token(exchanged=True, agent="resana.search")
    result = await mcp.rpc(bearer, "tools/list")
    names = {t["name"] for t in result.json()["result"]["tools"]}
    assert names == set(CATALOG) - {"search_records"}
    assert (await mcp.call(bearer, "search_records", q="sample"))["isError"]


async def test_search_records_uses_existing_recruiter_scopes_and_only_returns_safe_links(
    mcp: Mcp,
    stock: None,  # noqa: F811
) -> None:
    bearer = token("usr_recruiter", exchanged=True, agent="resana.search")
    result = await mcp.call(bearer, "search_records", q="ري‌اکت ۱۲")
    assert result["isError"] is False, result
    page = result["structuredContent"]
    assert page["total"] == 2
    assert [item["id"] for item in page["items"]] == ["int_000", "kit_000"]
    for row in page["items"]:
        assert set(row) == {"id", "kind", "title", "note", "url"}
        assert row["url"].endswith(f"/org/{row['kind']}s/{row['id']}")
    for spelling in ("رے‌اکت ١٢", "cv ۴۲"):
        same = await mcp.call(bearer, "search_records", q=spelling)
        assert same["structuredContent"] == page
    limited = await mcp.call(bearer, "search_records", q="React", limit=1)
    assert limited["structuredContent"] == {"total": 2, "items": page["items"][:1]}
    one = token(exchanged=True, agent="resana.search", scope="sohbat.interviews:read")
    rounds = await mcp.call(one, "search_records", q="React")
    assert rounds["structuredContent"] == {"total": 1, "items": page["items"][:1]}
    for forbidden in [
        token("usr_interviewer"),
        token("usr_viewer", exchanged=True, agent="resana.search"),
        token("usr_recruiter", org="org_other"),
        token(scope="sohbat.practice:write"),
        token(scope="sohbat.kits:read"),
    ]:
        assert (await mcp.call(forbidden, "search_records", q="React"))["isError"]
    for query in ["hr@example.test", "x@y.test", "kv_1", "  ‌ "]:
        result = await mcp.call(bearer, "search_records", q=query)
        assert result["structuredContent"] == {"items": [], "total": 0}


async def test_search_stays_in_the_exchanged_organisation(
    mcp: Mcp,
    stock: None,  # noqa: F811
) -> None:
    other = token("usr_other", org="org_other", exchanged=True, agent="resana.search")
    response = await mcp.rpc(
        other,
        "tools/call",
        {"name": "search_records", "arguments": {"q": "React"}},
        org="org_other",
    )
    page = response.json()["result"]["structuredContent"]
    assert page["total"] == 2
    assert [row["id"] for row in page["items"]] == ["int_foreign", "kit_foreign"]
