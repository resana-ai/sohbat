"""The interview kits and rounds are searched, filtered, sorted and counted over the whole stock, not over one page:
a record behind 130 others is found in every spelling, by its own organisation only."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from sohbat_api.db import system_session
from sohbat_api.models.interviews import Interview
from sohbat_api.models.kits import Kit

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
OLD = datetime(2026, 1, 1, tzinfo=UTC)
# one record, typed as people type: half-space or none, Arabic letters, Persian digits, a part of a word
SPELLINGS = (
    "نرم‌افزار",
    "نرم افزار",
    "نرمافزار",
    "ارشد نرم",
    "react",
    "REACT 12",
    "ری‌اکت ۱۲",
    "كارشناس",
    "افزا",
    "رے‌اکت ١٢",
    "ک\u0670ار\u06d6شناس",
    "cv ۴۲",
)
TITLE = "کارشناس ارشد نرم‌افزار React ری‌اکت ۱۲ ＣＶ４２"


async def every_page(client: AsyncClient, path: str, **params: Any) -> list[dict[str, Any]]:
    """All rows by following the cursor; every page but the last is full."""
    rows: list[dict[str, Any]] = []
    cursor = None
    while True:
        query = {**params, "limit": 50} | ({"cursor": cursor} if cursor else {})
        response = await client.get(path, params=query)
        assert response.status_code == 200, response.text
        page = response.json()
        rows += page["items"]
        cursor = page["next_cursor"]
        if cursor is None:
            assert page["total"] == len(rows) == len({r["id"] for r in rows})
            return rows
        assert len(page["items"]) == 50


async def refused(client: AsyncClient, path: str) -> None:
    """Odd input is an empty result or a clear refusal, never a fault of the server."""
    for q in ("%", "_", "\\", "'; --", "\x00", "\u200c", "((", "😀", " "):
        assert (await client.get(path, params={"q": q})).status_code in (200, 400, 422), q
    for cursor in ("x", "W10", "WyJhIiwxLCJiIl0", "٣"):
        assert (await client.get(path, params={"cursor": cursor})).status_code == 400, cursor


async def test_tied_long_persian_titles_page_without_lost_rows(
    client: AsyncClient, app: Any, stock: None
) -> None:
    async with system_session(app.state.sessionmaker) as session:
        for key in ("int_001", "int_002"):
            row = await session.get(Interview, key)
            assert row is not None
            row.title = "مدیریت محصول " * 7

    params = {"q": "مديريت محصول", "limit": "1", "sort": "title"}
    first = (await client.get("/v1/interviews", params=params)).json()
    assert first["total"] == 2
    assert [item["id"] for item in first["items"]] == ["int_001"]
    second = (
        await client.get("/v1/interviews", params={**params, "cursor": first["next_cursor"]})
    ).json()
    assert second["total"] == 2
    assert second["next_cursor"] is None
    assert [item["id"] for item in second["items"]] == ["int_002"]


@pytest.fixture
async def stock(app: Any) -> None:
    async with system_session(app.state.sessionmaker) as session:
        for n in range(131):
            title = TITLE if n == 0 else f"مصاحبه‌ی فروش {n:03d}"
            common: dict[str, Any] = {
                "tenant_id": "org_test",
                "title": title,
                "language": "en" if n % 3 == 0 else "fa",
                "duration_min": 10 + n % 4 * 10,
                "created_at": OLD + timedelta(hours=n),
            }
            session.add(Kit(id=f"kit_{n:03d}", role="customer_support", status="draft", **common))
            session.add(
                Interview(
                    id=f"int_{n:03d}",
                    kit_version_id="kv_1",
                    alt_path_contact="hr@example.test",
                    status="closed" if n % 2 else "open",
                    **common,
                )
            )
        foreign = {"tenant_id": "org_other", "title": TITLE}
        session.add(Kit(id="kit_foreign", **foreign))
        session.add(
            Interview(
                id="int_foreign", kit_version_id="kv_1", alt_path_contact="x@y.test", **foreign
            )
        )


@pytest.mark.parametrize("path", ["/v1/kits", "/v1/interviews"])
async def test_the_oldest_record_is_found_in_every_spelling(
    client: AsyncClient, stock: None, path: str
) -> None:
    first = (await client.get(path, params={"limit": 50})).json()
    assert first["total"] == 131
    assert TITLE not in [r["title"] for r in first["items"]]
    for q in SPELLINGS:
        found = (await client.get(path, params={"q": q})).json()
        assert [r["title"] for r in found["items"]] == [TITLE], q
        assert found["total"] == 1, q
    nothing = (await client.get(path, params={"q": "نجار"})).json()
    assert nothing == {"items": [], "next_cursor": None, "total": 0}


@pytest.mark.parametrize("path", ["/v1/kits", "/v1/interviews"])
async def test_filters_and_order_work_together_over_all_pages(
    client: AsyncClient, stock: None, path: str
) -> None:
    rows = await every_page(client, path)
    assert len(rows) == 131
    assert rows[-1]["title"] == TITLE  # newest first
    english = await every_page(client, path, language="en", max_minutes=20, q="فروش")
    assert english
    assert all(r["language"] == "en" and r["duration_min"] <= 20 for r in english)
    longest = await every_page(client, path, sort="-duration")
    assert [r["duration_min"] for r in longest] == sorted(
        (r["duration_min"] for r in rows), reverse=True
    )
    named = await every_page(client, path, sort="title")
    assert [r["id"] for r in named] != [r["id"] for r in rows]
    await refused(client, path)
    mixed = (await client.get(path, params={"limit": 50})).json()["next_cursor"]
    wrong = await client.get(path, params={"sort": "title", "cursor": mixed})
    assert wrong.status_code == 400  # a cursor belongs to its own order
