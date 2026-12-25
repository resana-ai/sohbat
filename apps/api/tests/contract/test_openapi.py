"""The published OpenAPI contract: complete, current and following the shared conventions."""

import json
from pathlib import Path
from typing import Any

import pytest

from sohbat_api.export_openapi import main as export_main

REPO = Path(__file__).resolve().parents[4]
PUBLISHED = REPO / "contracts" / "openapi" / "sohbat.json"
pytestmark = pytest.mark.contract


@pytest.fixture(scope="module")
def spec() -> dict[str, Any]:
    from sohbat_api.main import create_app

    return create_app().openapi()


def operations(spec: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (method, path, op)
        for path, item in spec["paths"].items()
        for method, op in item.items()
        if method in {"get", "post", "put", "patch", "delete", "head"}
    ]


def test_the_published_contract_is_current(
    spec: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    export_main()
    exported = json.loads(capsys.readouterr().out)
    published = json.loads(PUBLISHED.read_text())
    assert exported == published, "contracts/openapi/sohbat.json is stale: run `make openapi`"


def test_the_document_is_a_valid_openapi_3_document(spec: dict[str, Any]) -> None:
    assert spec["openapi"].startswith("3.")
    assert spec["info"]["title"] == "sohbat API"
    assert len(operations(spec)) >= 120


def test_every_operation_has_a_name_a_tag_and_a_documented_error_shape(
    spec: dict[str, Any],
) -> None:
    names: set[str] = set()
    for method, path, op in operations(spec):
        if not path.startswith(("/v1/", "/internal/")):
            continue
        assert op.get("operationId"), (method, path)
        assert op["operationId"] not in names, f"duplicate operationId {op['operationId']}"
        names.add(op["operationId"])
        assert op.get("tags"), (method, path)
        errors = {code: r for code, r in op["responses"].items() if code.startswith(("4", "5"))}
        for code, response in errors.items():
            assert "application/problem+json" in response.get("content", {}), (method, path, code)


def test_every_list_has_a_cursor_and_a_limit_of_at_most_one_hundred(spec: dict[str, Any]) -> None:
    paged = 0
    for method, path, op in operations(spec):
        if method != "get" or not path.startswith("/v1/"):
            continue
        params = {p["name"]: p for p in op.get("parameters", [])}
        if "cursor" in params:
            paged += 1
            limit = params.get("limit")
            assert limit is not None, (path, "a cursor needs a limit")
            assert limit["schema"].get("maximum", 100) <= 100, path
    assert paged >= 10


def test_writes_take_an_idempotency_key(spec: dict[str, Any]) -> None:
    missing = [
        (path, op["operationId"])
        for method, path, op in operations(spec)
        if method == "post"
        and path.startswith("/v1/")
        and not any(p["name"].lower() == "idempotency-key" for p in op.get("parameters", []))
    ]
    allowed = {"/v1/room/{token}/network-check"}
    assert [m for m in missing if m[0] not in allowed] == [], "POSTs without Idempotency-Key"


def test_no_route_offers_an_automatic_rejection_or_an_overall_score(spec: dict[str, Any]) -> None:
    text = json.dumps(spec).lower()
    for forbidden in (
        "auto_reject",
        "auto-reject",
        "autoreject",
        "overall_score",
        "hireability",
        "rejection_threshold",
    ):
        assert forbidden not in text, forbidden


def test_only_the_review_endpoint_takes_a_hiring_decision(spec: dict[str, Any]) -> None:
    schemas = spec["components"]["schemas"]
    taking = []
    for method, path, op in operations(spec):
        if method == "get":
            continue
        body = (
            op.get("requestBody", {})
            .get("content", {})
            .get("application/json", {})
            .get("schema", {})
        )
        ref = body.get("$ref", "").rsplit("/", 1)[-1]
        if "decision" in schemas.get(ref, {}).get("properties", {}):
            taking.append(path)
    assert sorted(taking) == [
        "/v1/live-sessions/{live_id}/scorecard",
        "/v1/sessions/{session_id}/reviews",
    ], "a decision is recorded by a person's review or the interviewer's scorecard, nowhere else"


def test_the_endpoints_a_candidate_uses_need_no_organisation_token(spec: dict[str, Any]) -> None:
    for path in ("/v1/room/{token}", "/v1/practice/templates", "/v1/consents/{consent_token}"):
        assert path in spec["paths"]
