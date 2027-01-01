"""Question bank entries must remain usable and fair through every edit and copy."""

from typing import Any

import pytest
from httpx import AsyncClient
from support import key, ok, published_round

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
BANK = "/v1/question-bank"
KITS = "/v1/kits"
PROBE = {"text_fa": "نتیجه چه بود؟", "text_en": "What was the outcome?"}
ENTRY = {
    "competency_name": "Customer impact",
    "text_fa": "چگونه تاثیر تغییر را سنجیدید؟",
    "text_en": "How did you measure the impact of the change?",
    "type": "technical",
    "probes": [PROBE],
}
JD = "Customer support specialist responsible for incidents, escalations and customer feedback."


async def test_bilingual_question_history(client: AsyncClient, as_user: Any) -> None:
    first = await ok(await client.post(BANK, json=ENTRY, headers=key()), 201)
    next_entry = {
        **ENTRY,
        "text_fa": "چطور بازخورد گرفتید؟",
        "text_en": "How did you obtain feedback?",
    }
    second = await ok(await client.post(BANK, json=next_entry, headers=key()), 201)
    page = await ok(await client.get(BANK, params={"limit": 1}))
    assert page["items"] == [second]
    following = await ok(await client.get(BANK, params={"limit": 1, "cursor": page["next_cursor"]}))
    assert following == {"items": [first], "next_cursor": None}
    path = f"{BANK}/{first['id']}"
    body = {
        "bank_item_ids": [first["id"], second["id"]],
        "title": "Customer impact round",
        "language": "en",
    }
    created = await ok(await client.post(KITS, json=body, headers=key()), 201)
    assert created["source"] == "bank"
    doc = created["doc"]
    assert len(doc["competencies"]) == 1
    assert [q["text_en"] for q in doc["questions"]] == [ENTRY["text_en"], next_entry["text_en"]]
    assert doc["questions"][0]["probes"][0]["text_en"] == PROBE["text_en"]
    as_user("usr_other", org="org_other")
    other = {"X-Resana-Org": "org_other"}
    assert (await ok(await client.get(BANK, headers=other)))["items"] == []
    assert (await client.post(KITS, json=body, headers={**key(), **other})).status_code == 404
    assert (await client.delete(path, headers={**key(), **other})).status_code == 404
    as_user()
    await ok(await client.delete(path, headers=key()), 204)
    assert (await client.post(KITS, json=body, headers=key())).status_code == 404
    assert (await ok(await client.get(f"{KITS}/{created['id']}")))["doc"] == doc


async def test_lint_both_languages_of_followup_on_create_and_patch(client: AsyncClient) -> None:
    prohibited = {"probes": [{**PROBE, "text_en": "Are you married?"}]}
    first = await ok(await client.post(BANK, json={**ENTRY, **prohibited}, headers=key()), 201)
    assert first["lint_status"] == "blocked"
    path = f"{BANK}/{first['id']}"
    body = {"bank_item_ids": [first["id"]], "title": "Customer impact round"}
    assert (await client.post(KITS, json=body, headers=key())).status_code == 422
    fixed = await ok(await client.patch(path, json={"probes": [PROBE]}, headers=key()))
    assert fixed["lint_status"] != "blocked"
    blocked = await ok(await client.patch(path, json=prohibited, headers=key()))
    assert blocked["lint_status"] == "blocked"
    assert (await client.post(KITS, json=body, headers=key())).status_code == 422


async def test_bank_edits_obey_creation_and_copy_constraints(client: AsyncClient) -> None:
    first = await ok(await client.post(BANK, json=ENTRY, headers=key()), 201)
    path = f"{BANK}/{first['id']}"
    for update in (
        {"text_fa": "x"},
        {"competency_name": "  "},
        {"text_fa": None},
        {"type": None},
        {"probes": None},
        {"probes": [PROBE] * 5},
        {"probes": [{"text_en": "Never silently drop a probe."}]},
        {"probes": [{**PROBE, "text_en": "a" * 401}]},
    ):
        assert (await client.patch(path, json=update, headers=key())).status_code == 422
        assert (await client.post(BANK, json={**ENTRY, **update}, headers=key())).status_code == 422
    assert (await ok(await client.get(BANK)))["items"] == [first]
    too_many = {"bank_item_ids": [first["id"]] * 21, "title": "Too many questions"}
    assert (await client.post(KITS, json=too_many, headers=key())).status_code == 422


async def test_preview_draft_publish_copy_and_retire(client: AsyncClient) -> None:
    round_ = await published_round(client)
    path = f"{KITS}/{round_['kit_id']}"
    original = await ok(await client.get(path))
    preview = await ok(await client.post(path + "/preview-sessions", headers=key()), 201)
    assert preview["preview"] is True
    assert preview["session_id"]
    assert "/en/r/" in preview["room_url"]
    assert (
        await client.post(path + "/draft-questions", json={"job_text": JD}, headers=key())
    ).status_code == 409
    edit = await ok(await client.post(path + "/reopen", headers=key()))
    assert edit["status"] == "draft"
    proposal = await ok(
        await client.post(path + "/draft-questions", json={"job_text": JD}, headers=key())
    )
    assert proposal["draft_only"] is True
    assert proposal["applied"] is False
    assert proposal["draft"]["questions"]
    assert (await ok(await client.get(path)))["doc"] == original["doc"]
    await ok(await client.post(path + "/lint", headers=key()))
    await ok(
        await client.patch(
            path, json={"title": "Escalation round"}, headers={"If-Match": f'"{edit["version"]}"'}
        )
    )
    next_version = await ok(await client.post(path + "/publish", headers=key()))
    versions = await ok(await client.get(path + "/versions", params={"limit": 1}))
    assert versions["items"] == [next_version["version"]]
    previous = await ok(
        await client.get(path + "/versions", params={"limit": 1, "cursor": versions["next_cursor"]})
    )
    assert previous["items"][0]["id"] == round_["kit_version_id"]
    old = await ok(await client.get(f"/v1/kit-versions/{round_['kit_version_id']}"))
    assert old["title"] == original["title"]
    assert old["questions_json"]
    await ok(await client.post(path + "/archive", headers=key()))
    assert (await client.post(path + "/publish", headers=key())).status_code == 409
    copy = await ok(await client.post(path + "/duplicate", headers=key()), 201)
    assert copy["status"] == "draft"
    assert copy["doc"]["questions"][0]["id"] != original["doc"]["questions"][0]["id"]
    child = f"{KITS}/{copy['id']}"
    applied = await ok(
        await client.post(
            child + "/draft-questions", json={"job_text": JD, "apply": True}, headers=key()
        )
    )
    assert applied["applied"] is True
    assert (await ok(await client.get(child)))["source"] == "jd"
    assert (await ok(await client.get(path)))["doc"] == original["doc"]
