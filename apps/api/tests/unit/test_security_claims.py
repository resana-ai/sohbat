"""Who a Core token says is calling: a person, a service of a product, an agent, or Core's gateway."""

from typing import Any

from sohbat_api.security import principal_from_claims


def claims(**extra: object) -> dict[str, Any]:
    return {
        "sub": "usr_1",
        "scope": "sohbat.reports:read openid",
        "aud": ["sohbat", "resana"],
        **extra,
    }


def test_a_person_with_an_org_list() -> None:
    who = principal_from_claims(claims(orgs=["org_1", "org_2"]), "t", "org_1")
    assert (who.kind, who.is_human, who.org_id) == ("user", True, "org_1")
    assert who.orgs == {"org_1", "org_2"}
    assert "sohbat.reports:read" in who.scopes
    assert not who.via_core


def test_an_org_given_as_objects() -> None:
    who = principal_from_claims(claims(orgs=[{"id": "org_9", "role": "owner"}]), "t", None)
    assert who.orgs == {"org_9"}


def test_a_service_token_is_never_a_person() -> None:
    who = principal_from_claims(
        {
            "sub": "sohbat-api",
            "token_type": "service",
            "client_id": "sohbat-api",
            "product": "sohbat",
            "scope": "platform",
        },
        "t",
        None,
    )
    assert who.kind == "service"
    assert not who.is_human
    assert (who.client_id, who.product) == ("sohbat-api", "sohbat")


def test_an_agent_with_an_actor_claim_is_not_a_person() -> None:
    who = principal_from_claims(claims(act={"sub": "agent-x"}), "t", "org_1")
    assert who.kind == "agent"
    assert who.agent == "agent-x"
    assert not who.is_human
    assert not who.via_core


def test_core_s_gateway_token_for_a_person_without_an_agent() -> None:
    who = principal_from_claims(
        claims(
            token_type="exchanged",
            org_id="org_1",
            agent_id=None,
            act={"sub": "resana-core", "run": None, "agent": None},
        ),
        "t",
        None,
    )
    assert who.via_core
    assert who.is_human
    assert who.kind == "user"
    assert who.org_id == "org_1"
    assert who.orgs == {"org_1"}
    assert who.act == {"sub": "resana-core", "run": None, "agent": None}


def test_core_s_gateway_token_for_an_agent_names_the_agent_not_core() -> None:
    who = principal_from_claims(
        claims(
            token_type="exchanged",
            org_id="org_1",
            agent_id="resana.hire_copilot",
            resana_actor="agent",
            act={"sub": "resana-core", "run": "run_1", "agent": "resana.hire_copilot"},
        ),
        "t",
        "org_1",
    )
    assert who.via_core
    assert who.agent == "resana.hire_copilot"
    assert who.kind == "agent"
    assert who.sub == "usr_1", "the person stays the subject"
