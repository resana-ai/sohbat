"""Every event Sohbat publishes is a whole CloudEvent that matches its published contract."""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from sohbat_api.events.catalog import EVENTS, EXAMPLES, schema_for

REPO = Path(__file__).resolve().parents[4]
CONTRACTS = REPO / "contracts" / "events"
ENVELOPE = json.loads(
    (Path(__file__).resolve().parents[1] / "data" / "cloudevent.json").read_text()
)
FORBIDDEN = {
    "name",
    "full_name",
    "first_name",
    "last_name",
    "email",
    "phone",
    "mobile",
    "address",
    "answers",
    "resume",
    "resume_text",
    "body",
    "note",
    "score",
    "match_score",
    "band",
    "compensation",
    "salary_offer",
    "amount_offered",
    "rating",
    "evidence",
    "quote",
    "transcript",
}


def validator(event_type: str) -> Draft202012Validator:
    registry: Registry = Registry().with_resource(ENVELOPE["$id"], Resource.from_contents(ENVELOPE))
    schema = json.loads((CONTRACTS / f"{event_type}.json").read_text())
    return Draft202012Validator(
        schema, registry=registry, format_checker=Draft202012Validator.FORMAT_CHECKER
    )


def keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in keys(v)}
    return set()


@pytest.mark.parametrize("event_type", sorted(EVENTS))
def test_the_published_contract_is_the_one_the_code_generates(event_type: str) -> None:
    published = json.loads((CONTRACTS / f"{event_type}.json").read_text())
    assert published == json.loads(json.dumps(schema_for(event_type, EVENTS[event_type]))), (
        "run `make events`"
    )


@pytest.mark.parametrize("event_type", sorted(EVENTS))
def test_the_example_is_a_valid_whole_event(event_type: str) -> None:
    schema = json.loads((CONTRACTS / f"{event_type}.json").read_text())
    for example in schema["examples"]:
        validator(event_type).validate(example)
        assert example["tenantid"], "an event belongs to an organisation (or a person's own space)"


@pytest.mark.parametrize("event_type", sorted(EVENTS))
def test_data_carries_ids_and_statuses_never_personal_data(event_type: str) -> None:
    assert not keys(EXAMPLES[event_type]["data"]) & FORBIDDEN
    schema = json.loads((CONTRACTS / f"{event_type}.json").read_text())
    assert schema["properties"]["data"]["additionalProperties"] is False


def test_an_event_with_a_score_is_refused_by_the_contract() -> None:
    bad = json.loads((CONTRACTS / "sohbat.report.ready.json").read_text())["examples"][0]
    bad["data"]["score"] = 4
    with pytest.raises(Exception, match="score"):
        validator("sohbat.report.ready").validate(bad)


def test_the_report_ready_event_always_says_a_person_must_review() -> None:
    bad = json.loads((CONTRACTS / "sohbat.report.ready.json").read_text())["examples"][0]
    bad["data"]["needs_human_review"] = False
    with pytest.raises(Exception, match=r"needs_human_review|True|const"):
        validator("sohbat.report.ready").validate(bad)


def test_every_contract_matches_the_manifest() -> None:
    import yaml

    manifest = yaml.safe_load((REPO / "deploy" / "resana" / "product.yaml").read_text())
    assert set(manifest["events"]["publishes"]) == set(EVENTS)
    consumed = {p.stem for p in (CONTRACTS / "consumed").glob("*.json")}
    assert {c for c in manifest["events"]["consumes"] if not c.endswith("*")} <= consumed
