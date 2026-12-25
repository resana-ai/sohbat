"""Shared fixtures: a real PostgreSQL 18 (Testcontainers), migrations, a non-superuser app role (so
Row-Level Security is actually enforced), the fake Platform and authenticated HTTP clients."""

import asyncio
import os
import sys
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from httpx import ASGITransport, AsyncClient

sys.path.insert(0, str(Path(__file__).parent))  # tests share support.py
os.environ.setdefault("SOHBAT_DATABASE_URL", "postgresql+asyncpg://unused:unused@localhost:1/x")
os.environ.setdefault("SOHBAT_OIDC_ISSUER", "https://id.test/resana")
os.environ.setdefault("SOHBAT_OIDC_JWKS_URL", "https://id.test/resana/jwks")
os.environ.setdefault("SOHBAT_SECRET_KEY", "test-secret-key-test-secret-key-0000")
os.environ.setdefault("SOHBAT_PLATFORM_MODE", "fake")
os.environ.setdefault("SOHBAT_ENV", "test")

from sohbat_api.platform.fake import FakePlatform
from sohbat_api.platform.personas import ENTITLEMENTS
from sohbat_api.security import Principal, current_principal
from sohbat_api.settings import get_settings
from sohbat_common.bus import MemoryBus

POSTGRES_IMAGE = os.environ.get("TEST_POSTGRES_IMAGE", "postgres:18-alpine")
APP_ROLE, APP_PASSWORD = "sohbat_app", "sohbat_app"

ALL_SCOPES = frozenset(
    {
        "sohbat.practice:write",
        "sohbat.kits:read",
        "sohbat.kits:write",
        "sohbat.interviews:read",
        "sohbat.interviews:write",
        "sohbat.reports:read",
        "sohbat.reviews:write",
        "sohbat.live:write",
        "sohbat.org:admin",
    }
)
OPS_SCOPES = frozenset({"sohbat.ops"})
FROZEN_AT = datetime(2026, 11, 1, 6, 30, tzinfo=UTC)  # a Sunday, 10:00 in Tehran


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


async def _create_app_role(owner_url: str) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(owner_url)
    async with engine.begin() as conn:
        await conn.execute(
            text(f"CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{APP_PASSWORD}' NOSUPERUSER NOBYPASSRLS")
        )
        await conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}"))
        await conn.execute(
            text(
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}"
            )
        )
        await conn.execute(
            text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}")
        )
    await engine.dispose()


@contextmanager
def _test_postgres() -> Iterator[str]:
    """Use an isolated loopback test cluster in OpenSandbox, or Testcontainers by default."""
    if url := os.getenv("TEST_DISPOSABLE_POSTGRES"):
        from sqlalchemy.engine import make_url

        db = make_url(url)
        if (
            db.drivername != "postgresql+asyncpg"
            or db.host != "127.0.0.1"
            or db.query
            or not (db.database or "").startswith("test_sohbat_")
        ):
            raise ValueError(
                "Expected a disposable loopback test_sohbat_ database without connection overrides"
            )
        yield url
        return

    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer(POSTGRES_IMAGE, driver="asyncpg") as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session")
def database_urls() -> Iterator[tuple[str, str]]:
    """(owner url, app-role url). The owner runs migrations; the app role is subject to RLS."""

    from sohbat_api.migrate import config

    with _test_postgres() as owner_url:
        from alembic import command

        command.upgrade(config(owner_url), "head")
        asyncio.run(_create_app_role(owner_url))
        user_part, host_part = owner_url.split("@", 1)
        scheme = user_part.split("://", 1)[0]
        yield owner_url, f"{scheme}://{APP_ROLE}:{APP_PASSWORD}@{host_part}"


@pytest.fixture(autouse=True)
def frozen_clock() -> Iterator[datetime]:
    from sohbat_api import clock

    clock.freeze(FROZEN_AT)
    yield FROZEN_AT
    clock.reset()


@pytest.fixture
def platform() -> FakePlatform:
    return FakePlatform(
        personas={
            "usr_admin": {"org_test": {"owner", "admin"}},
            "usr_recruiter": {"org_test": {"recruiter"}},
            "usr_manager": {"org_test": {"hiring_manager"}},
            "usr_interviewer": {"org_test": {"interviewer"}},
            "usr_interviewer2": {"org_test": {"interviewer"}},
            "usr_viewer": {"org_test": {"viewer"}},
            "usr_member": {"org_test": {"member"}},
            "usr_other": {"org_other": {"owner", "admin"}},
            "usr_ops": {"product:sohbat": {"ops"}},
            "usr_sina": {},
            "usr_sara": {},
        },
        names={
            "usr_admin": "مهسا احمدی",
            "usr_recruiter": "مریم رضایی",
            "usr_manager": "حمید کاظمی",
            "usr_interviewer": "سینا نوری",
            "usr_interviewer2": "نیما صبوری",
            "usr_viewer": "پریا شریفی",
            "usr_member": "رضا کریمی",
            "usr_other": "سارا محمدی",
            "usr_sina": "سینا",
            "usr_sara": "سارا",
        },
        orgs={"org_test": "شرکت آزمایشی", "org_other": "شرکت دیگر"},
        entitlements=ENTITLEMENTS,
        upload_base_url="http://test/v1/dev/uploads",
    )


@pytest.fixture
def bus() -> MemoryBus:
    return MemoryBus()


@pytest.fixture
async def app(
    database_urls: tuple[str, str],
    platform: FakePlatform,
    bus: MemoryBus,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[FastAPI]:
    monkeypatch.setenv("SOHBAT_DATABASE_URL", database_urls[1])
    monkeypatch.setenv("SOHBAT_RATE_LIMITS", "false")
    get_settings.cache_clear()
    from sohbat_api.main import create_app

    application = create_app(platform=platform, bus=bus)
    async with application.router.lifespan_context(application):
        yield application
    get_settings.cache_clear()


type AsUser = Callable[..., Principal]

CONDUCTOR = Principal(
    sub="sohbat",
    scopes=frozenset(),
    org_id=None,
    token="svc",
    kind="service",
    client_id="sohbat-api",
)


@pytest.fixture
def as_user(app: FastAPI) -> AsUser:
    """Switch the authenticated caller: ``as_user("usr_member", scopes={...})``.

    A request that carries ``X-Test-As: conductor`` is the conductor's service token whatever the
    current caller is, so a person and the interviewer can act in the same test at the same time.
    """
    current: dict[str, Principal] = {}

    def resolve(request: Request) -> Principal:
        if request.headers.get("x-test-as") == "conductor":
            return CONDUCTOR
        return current["principal"]

    app.dependency_overrides[current_principal] = resolve

    def switch(
        sub: str = "usr_admin",
        org: str | None = "org_test",
        scopes: frozenset[str] = ALL_SCOPES,
        agent: str | None = None,
        kind: str = "user",
        client_id: str | None = None,
    ) -> Principal:
        principal = Principal(
            sub=sub,
            scopes=frozenset(scopes),
            org_id=org,
            token="test-token",
            agent=agent,
            kind="agent" if agent else kind,
            client_id=client_id,
        )
        current["principal"] = principal
        return principal

    return switch


@pytest.fixture
async def client(app: FastAPI, as_user: AsUser) -> AsyncIterator[AsyncClient]:
    as_user()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"X-Resana-Org": "org_test", "Accept-Language": "fa"},
    ) as http:
        yield http


@pytest.fixture
async def anonymous(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """A client with no authentication, like a candidate's browser opening the invitation link."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers={"Accept-Language": "fa"}
    ) as http:
        yield http


@pytest.fixture(scope="session")
def valkey_url() -> Iterator[str]:
    """A throwaway Valkey (the image the stack uses): the session bus, limits and idempotency."""
    if os.getenv("TEST_DISPOSABLE_VALKEY") == "1":
        yield "redis://127.0.0.1:6399/0"
        return

    from testcontainers.core.container import DockerContainer
    from testcontainers.core.wait_strategies import LogMessageWaitStrategy

    image = os.environ.get("TEST_VALKEY_IMAGE", "valkey/valkey:9-alpine")
    container = (
        DockerContainer(image)
        .with_exposed_ports(6379)
        .waiting_for(LogMessageWaitStrategy("Ready to accept connections"))
    )
    with container:
        yield f"redis://{container.get_container_host_ip()}:{container.get_exposed_port(6379)}/0"


@pytest.fixture(scope="session")
def minio_settings() -> Iterator[dict[str, str]]:
    """A throwaway MinIO (the image the stack uses) for the S3 blob store."""
    if os.getenv("TEST_DISPOSABLE_MINIO") == "1":
        yield {
            "endpoint": "http://127.0.0.1:9626",
            "access_key": "test",
            "secret_key": "test-secret-key",
        }
        return

    from testcontainers.core.container import DockerContainer
    from testcontainers.core.wait_strategies import LogMessageWaitStrategy

    image = os.environ.get("TEST_MINIO_IMAGE", "pgsty/minio:RELEASE.2026-08-04T00-00-00Z")
    container = (
        DockerContainer(image)
        .with_exposed_ports(9000)
        .with_env("MINIO_ROOT_USER", "test")
        .with_env("MINIO_ROOT_PASSWORD", "test-secret-key")
        .with_command("server /data")
        .waiting_for(LogMessageWaitStrategy("API:"))
    )
    with container:
        yield {
            "endpoint": f"http://{container.get_container_host_ip()}:{container.get_exposed_port(9000)}",
            "access_key": "test",
            "secret_key": "test-secret-key",
        }
