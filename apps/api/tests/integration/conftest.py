"""Every integration test starts from empty tables (the container is shared by the session)."""

import asyncio

import asyncpg
import pytest


async def _truncate(owner_url: str) -> None:
    connection = await asyncpg.connect(owner_url.replace("+asyncpg", ""))
    try:
        tables = await connection.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
            "AND tablename <> 'alembic_version'"
        )
        names = ", ".join(f'"{row["tablename"]}"' for row in tables)
        await connection.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
    finally:
        await connection.close()


@pytest.fixture(autouse=True)
def clean_database(database_urls: tuple[str, str]) -> None:
    asyncio.run(_truncate(database_urls[0]))
