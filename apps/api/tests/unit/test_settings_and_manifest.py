"""Settings guards for staging and production, and the manifest file that Core also reads."""

from typing import Any

import pytest
from pydantic import ValidationError

from sohbat_api.core_registration import expand, manifest, manifest_scopes, manifest_tools
from sohbat_api.mcp.tools import AGENT_SCOPES, CATALOG
from sohbat_api.settings import Settings

BASE: dict[str, Any] = {
    "database_url": "postgresql+asyncpg://u:p@db/x",
    "oidc_issuer": "https://core.test",
    "oidc_jwks_url": "https://core.test/jwks",
    "secret_key": "k" * 40,
}


def test_production_needs_valkey_kafka_a_long_key_and_rate_limits() -> None:
    prod: dict[str, Any] = {
        **BASE,
        "env": "prod",
        "platform_mode": "http",
        "public_link_otp": True,
        "platform_client_secret": "c" * 40,
        "redis_url": "redis://v:6379/0",
        "kafka_bootstrap": "k:9092",
    }
    assert Settings(**prod).env == "prod"
    with pytest.raises(ValidationError):
        Settings(**{**prod, "redis_url": None})
    with pytest.raises(ValidationError):
        Settings(**{**prod, "kafka_bootstrap": None})
    with pytest.raises(ValidationError):
        Settings(**{**prod, "secret_key": "short"})
    with pytest.raises(ValidationError):
        Settings(**{**prod, "rate_limits": False})
    with pytest.raises(ValidationError):
        Settings(**{**prod, "platform_mode": "fake"})
    with pytest.raises(ValidationError):
        Settings(**{**prod, "public_link_otp": False})


def test_development_is_lenient() -> None:
    assert Settings(**BASE, platform_mode="fake").env in {"dev", "test"}


def test_defaults_name_the_manifest_client() -> None:
    settings = Settings(**BASE)
    assert settings.platform_client_id == "sohbat-api"
    assert settings.internal_clients == ["sohbat-api"]
    assert settings.core_register is False, "Core reads the manifest file; nothing is announced"


def test_variables_expand_like_cores_loader() -> None:
    assert expand("${A:-fallback}/x", {}) == "fallback/x"
    assert expand("${A:-fallback}/x", {"A": "http://a"}) == "http://a/x"
    assert expand("${A}", {}) == ""


def test_the_manifest_is_sohbats_and_has_the_clients_and_events() -> None:
    data = manifest(env={})
    assert data["id"] == "sohbat"
    assert data["mcp"]["url"].endswith("/mcp/")
    assert data["mcp"]["audience"] == "sohbat"
    clients = {c["client_id"]: c for c in data["oidc_clients"]}
    assert clients["sohbat-web"]["type"] == "public"
    assert clients["sohbat-api"]["grant_types"] == ["client_credentials"]
    assert set(data["events"]["publishes"]) == {
        "sohbat.practice.completed",
        "sohbat.session.completed",
        "sohbat.report.ready",
        "sohbat.invitation.status_changed",
    }
    assert {event for event in data["events"]["consumes"] if not event.startswith("core.")} == {
        "vaght.booking.created",
        "vaght.booking.rescheduled",
        "vaght.booking.cancelled",
    }


def test_every_tool_class_in_the_manifest_is_the_one_the_code_enforces() -> None:
    assert manifest_tools() == {n: a.value for n, (a, _) in CATALOG.items()}
    classes = manifest_tools()
    assert classes["invite_to_ai_interview"] == "outward"
    # a decision is the person's: these tools call nothing and only answer with the page
    for tool in (
        "review_interview",
        "submit_scorecard",
        "correct_transcript",
        "update_company_settings",
    ):
        assert classes[tool] == "critical"


def test_every_scope_the_code_asks_for_is_declared_and_agent_scopes_cover_the_tools() -> None:
    data = manifest()
    declared = {s["name"]: s for s in data["scopes"]}
    assert set(manifest_scopes()) == set(declared)
    from sohbat_api.api import v1  # noqa: F401 - imports every router

    assert {n for n, s in declared.items() if s.get("agent")} == AGENT_SCOPES
    assert declared["sohbat.ops"]["staff_only"] is True
    assert not any(
        s.get("agent")
        for n, s in declared.items()
        if n in {"sohbat.reviews:write", "sohbat.live:write", "sohbat.org:admin"}
    ), "an agent never holds the scopes that record a decision or change settings"


def test_plans_and_limits_match() -> None:
    data = manifest()
    limits = set(data["limits"])
    for plan in data["plans"]:
        assert set(plan["limits"]) <= limits, plan["id"]
    assert data["unlimited_limit"] == -1
