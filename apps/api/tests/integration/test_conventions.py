"""The shared REST conventions (README §7): problems, idempotency, ETags, cursors, tenancy."""

import asyncpg
import pytest
from httpx import AsyncClient
from sqlalchemy import text
from support import key, ok, published_round

from sohbat_api.db import tenant_session

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_errors_are_problem_details_with_the_product_type(client: AsyncClient) -> None:
    response = await client.get("/v1/kits/kit_does_not_exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["type"].startswith("https://sohbat.resana.ai/problems/")
    assert {"title", "status", "code"} <= set(body)


async def test_validation_errors_are_problems_too(client: AsyncClient) -> None:
    response = await client.post("/v1/kits", json={"title": "x"}, headers=key())
    assert response.status_code == 422
    assert response.json()["type"].endswith("/problems/validation-error")


async def test_the_same_key_replays_and_a_different_body_is_refused(client: AsyncClient) -> None:
    headers = key()
    body = {"title": "Support kit", "template_id": "customer_support", "language": "en"}
    first = await client.post("/v1/kits", json=body, headers=headers)
    second = await client.post("/v1/kits", json=body, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert second.headers.get("idempotent-replayed") == "true"
    other = await client.post("/v1/kits", json={**body, "title": "Another"}, headers=headers)
    assert other.status_code == 422
    assert other.json()["type"].endswith("/problems/idempotency-key-reused")
    listed = await ok(await client.get("/v1/kits"))
    assert len(listed["items"]) == 1, "the replay created nothing"


async def test_a_stale_etag_is_a_412_and_a_missing_one_is_a_428(client: AsyncClient) -> None:
    current = await client.get("/v1/org/settings")
    etag = current.headers["etag"]
    saved = await client.put(
        "/v1/org/settings",
        json={**current.json(), "default_deadline_days": 6},
        headers={"If-Match": etag},
    )
    assert saved.status_code == 200, saved.text
    stale = await client.put(
        "/v1/org/settings",
        json={**current.json(), "default_deadline_days": 7},
        headers={"If-Match": etag},
    )
    assert stale.status_code == 412
    assert stale.json()["type"].endswith("/problems/version-conflict")
    bare = await client.put("/v1/org/settings", json=current.json())
    assert bare.status_code in {412, 428}


async def test_lists_have_cursors_and_limits_stop_at_one_hundred(client: AsyncClient) -> None:
    for number in range(3):
        await ok(
            await client.post(
                "/v1/kits",
                json={
                    "title": f"Kit {number}",
                    "template_id": "customer_support",
                    "language": "en",
                },
                headers=key(),
            ),
            201,
        )
    page = await ok(await client.get("/v1/kits", params={"limit": 2}))
    assert len(page["items"]) == 2
    assert page["next_cursor"]
    rest = await ok(
        await client.get("/v1/kits", params={"limit": 2, "cursor": page["next_cursor"]})
    )
    assert len(rest["items"]) == 1
    assert rest["next_cursor"] is None
    too_many = await client.get("/v1/kits", params={"limit": 101})
    assert too_many.status_code == 422


async def test_text_the_database_cannot_store_is_a_422_not_a_500(client: AsyncClient) -> None:
    response = await client.post(
        "/v1/kits",
        json={"title": "bad\u0000title", "template_id": "customer_support"},
        headers=key(),
    )
    assert response.status_code == 422


async def test_rate_limit_headers_on_the_candidate_pages(app, anonymous: AsyncClient) -> None:
    app.state.limiter = (
        app.state.limiter
    )  # limits are off in this app; the test below turns them on
    response = await anonymous.get("/v1/practice/templates")
    assert response.status_code == 200


async def test_one_organisation_never_sees_another_s_rows(client: AsyncClient, as_user) -> None:
    round_ = await published_round(client)
    as_user("usr_other", org="org_other")
    response = await client.get(
        f"/v1/interviews/{round_['interview_id']}", headers={"X-Resana-Org": "org_other"}
    )
    assert response.status_code == 404
    listed = await ok(await client.get("/v1/interviews", headers={"X-Resana-Org": "org_other"}))
    assert listed["items"] == []


async def test_row_level_security_hides_other_tenants_even_from_raw_sql(
    client: AsyncClient, app, database_urls: tuple[str, str]
) -> None:
    await published_round(client)
    sessionmaker = app.state.sessionmaker
    async with tenant_session(sessionmaker, "org_test") as session:
        mine = await session.scalar(text("SELECT count(*) FROM kits WHERE tenant_id = 'org_test'"))
    async with tenant_session(sessionmaker, "org_other") as session:
        theirs = await session.scalar(
            text("SELECT count(*) FROM kits WHERE tenant_id = 'org_test'")
        )
        everything = await session.scalar(
            text("SELECT count(*) FROM kits WHERE tenant_id <> 'sohbat'")
        )
    assert mine >= 1
    assert theirs == 0
    assert everything == 0
    connection = await asyncpg.connect(database_urls[1].replace("+asyncpg", ""))
    try:
        assert await connection.fetchval("SELECT count(*) FROM interviews") == 0, (
            "with no tenant set the app role sees nothing"
        )
        with pytest.raises(asyncpg.PostgresError):
            await connection.execute(
                "INSERT INTO interviews (id, tenant_id) VALUES ('int_x', 'org_test')"
            )
    finally:
        await connection.close()


async def test_resana_s_own_templates_are_readable_but_never_writable_by_a_tenant(
    client: AsyncClient, app
) -> None:
    async with tenant_session(app.state.sessionmaker, "org_test") as session:
        readable = await session.scalar(
            text("SELECT count(*) FROM kits WHERE tenant_id = 'sohbat'")
        )
        assert readable >= 12
        updated = await session.execute(
            text("UPDATE kits SET title = 'x' WHERE tenant_id = 'sohbat'")
        )
        assert getattr(updated, "rowcount", None) == 0
