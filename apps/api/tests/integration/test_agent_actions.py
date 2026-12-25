"""A tool of ``mcp/actions.py`` is the page's own route: one that acts, one refused, one that waits
for approval, one that only returns the page."""

from typing import Annotated, Any

import pytest
from fastapi import Depends
from httpx import AsyncClient

from sohbat_api import security
from sohbat_api.platform.fake import FakePlatform

from .test_mcp import SCOPES, Mcp, jwks, mcp, token  # noqa: F401 - fixtures

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
DEP = security.current_principal
AGENT = {"sub": "resana.hire_copilot"}


@pytest.fixture(autouse=True)
def caller(app: Any, client: AsyncClient) -> None:
    """``client`` is a person in their browser; a route behind a tool sees the tool's own caller."""
    person = app.dependency_overrides[DEP]

    async def who(found: Annotated[Any, Depends(person)]) -> Any:
        return security.CLEARED.get() or found

    app.dependency_overrides[DEP] = who


def done(result: dict[str, Any]) -> dict[str, Any]:
    assert not result["isError"], result
    return dict(result["structuredContent"])


async def draft(mcp: Mcp) -> str:  # noqa: F811
    made = done(
        await mcp.call(
            token(),
            "create_interview_kit",
            title="Support",
            kit_template_id="customer_support",
            language="en",
        )
    )
    return str(made["kit_id"])


async def test_a_write_acts_and_says_how_to_undo_it(mcp: Mcp, platform: FakePlatform) -> None:  # noqa: F811
    kit = await draft(mcp)
    out = done(await mcp.call(token(act=AGENT), "update_kit", kit_id=kit, title="Support, autumn"))
    assert out["status"] == "ok"
    assert out["result"]["title"] == "Support, autumn"
    assert out["undo"]
    assert out["link"].endswith(f"/org/kits/{kit}")
    assert platform.approvals == []
    listed = done(await mcp.call(token(act=AGENT), "list_kits"))["result"]["items"]
    assert listed[0]["page"].endswith(f"/org/kits/{kit}")


async def test_an_outward_action_waits_for_the_person(mcp: Mcp, platform: FakePlatform) -> None:  # noqa: F811
    kit = await draft(mcp)
    platform.policy = "approval"
    missing = done(await mcp.call(token(act=AGENT), "publish_kit", kit_id=kit))
    assert missing["status"] == "requires_human"
    assert platform.approvals == []
    version = done(await mcp.call(token(), "get_kit", kit_id=kit))["result"]["version"]
    args = {"kit_id": kit, "expected_version": version}
    waiting = done(await mcp.call(token(act=AGENT), "publish_kit", **args))
    assert waiting["status"] == "pending_approval"
    assert waiting["approval_id"]
    assert done(await mcp.call(token(), "get_kit", kit_id=kit))["result"]["status"] == "draft"
    platform.policy = "allow"
    assert done(await mcp.call(token(act=AGENT), "publish_kit", **args))["status"] == "ok"
    assert done(await mcp.call(token(), "get_kit", kit_id=kit))["result"]["status"] == "published"


async def test_a_critical_action_only_returns_the_page(mcp: Mcp) -> None:  # noqa: F811
    out = done(await mcp.call(token(act=AGENT), "delete_bank_question", item_id="qb_1"))
    assert out["status"] == "requires_human"
    assert out["link"].endswith("/org/question-bank")


async def test_version_search_and_direct_publication_preserve_scope(mcp: Mcp) -> None:  # noqa: F811
    kit = await draft(mcp)
    published = done(await mcp.call(token(), "publish_kit", kit_id=kit))
    assert published["status"] == "ok"
    page = done(
        await mcp.call(token(act=AGENT), "search_kit_versions", q="Support", version=1, limit=10)
    )
    [row] = page["result"]["items"]
    assert row["kit_id"] == kit
    assert row["page"].endswith(f"/org/kits/{kit}")
    assert "questions_json" not in row
    missing = done(await mcp.call(token(), "search_kit_versions", version=2))
    assert missing["result"]["items"] == []


async def test_changed_draft_is_not_published_by_an_old_approval(
    mcp: Mcp,  # noqa: F811 - pytest fixture
    platform: FakePlatform,
) -> None:
    kit = await draft(mcp)
    version = done(await mcp.call(token(), "get_kit", kit_id=kit))["result"]["version"]
    args = {"kit_id": kit, "expected_version": version}
    platform.policy = "approval"
    waiting = done(await mcp.call(token(act=AGENT), "publish_kit", **args))
    assert waiting["status"] == "pending_approval"
    changed = done(await mcp.call(token(), "update_kit", kit_id=kit, title="Support, winter"))
    assert changed["result"]["version"] == version + 1
    platform.policy = "allow"
    refusal = await mcp.call(token(act=AGENT), "publish_kit", **args)
    assert refusal["isError"]
    assert "Nothing was changed" in str(refusal)
    current = done(await mcp.call(token(), "get_kit", kit_id=kit))["result"]
    assert current["status"] == "draft"
    assert current["title"] == "Support, winter"
    assert current["current_version_id"] is None


async def test_no_right_and_no_scope_mean_no(mcp: Mcp) -> None:  # noqa: F811
    kit = await draft(mcp)
    lower = await mcp.call(token("usr_interviewer"), "update_kit", kit_id=kit, title="Other title")
    assert lower["isError"]
    assert "Nothing was changed" in str(lower)
    # an agent has no scope for decisions and settings, whatever the person may do
    missing = await mcp.call(
        token(act=AGENT), "review_interview", session_id="s", decision="advance", notes="x"
    )
    assert missing["isError"]
    settings = await mcp.call(token(act=AGENT), "get_company_settings")
    assert settings["isError"]
    assert "sohbat.org:admin" in str(settings)
