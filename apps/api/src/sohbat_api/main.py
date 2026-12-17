import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from sohbat_api import __version__
from sohbat_api.api.v1 import internal_router
from sohbat_api.api.v1 import router as v1
from sohbat_api.core_registration import register_until_done
from sohbat_api.db import create_sessionmaker, system_session
from sohbat_api.errors import install_problem_handlers, problem_only_openapi
from sohbat_api.health import router as health
from sohbat_api.idempotency import MemoryStore, RedisStore
from sohbat_api.mcp import ToolDeps, build_mcp
from sohbat_api.observability import setup_telemetry
from sohbat_api.platform import Platform
from sohbat_api.ratelimit import Limiter, PgLimiter, RedisLimiter, WithoutRateLimits
from sohbat_api.services.blob import build_blob_store, ensure_bucket
from sohbat_api.services.kits import ensure_templates
from sohbat_api.services.media import build_media
from sohbat_api.settings import Settings, get_settings
from sohbat_api.textguard import TextGuard
from sohbat_common.bus import REDIS_SOCKET_TIMEOUT, Bus, MemoryBus, RedisBus


def build_platform(settings: Settings) -> Platform:
    if settings.platform_mode == "fake":
        from sohbat_api.platform.fake import FakePlatform
        from sohbat_api.platform.personas import ENTITLEMENTS, NAMES, ORGS, PERSONAS

        upload = f"http://localhost:{8800}/v1/dev/uploads"
        return FakePlatform(PERSONAS, NAMES, ORGS, ENTITLEMENTS, upload_base_url=upload)
    from sohbat_api.platform.http import HttpPlatform

    return HttpPlatform(settings)


def create_app(platform: Platform | None = None, bus: Bus | None = None) -> FastAPI:
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(
        str(settings.database_url),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    platform = platform or build_platform(settings)
    redis = (
        Redis.from_url(str(settings.redis_url), socket_timeout=REDIS_SOCKET_TIMEOUT)
        if settings.redis_url
        else None
    )
    session_bus: Bus = bus or (RedisBus(redis) if redis else MemoryBus())
    blob = build_blob_store(settings)
    media = build_media(settings)
    tool_deps = ToolDeps(
        sessionmaker=sessionmaker,
        platform=platform,
        settings=settings,
        bus=session_bus,
        blob=blob,
    )
    mcp_server, mcp_app = build_mcp(
        settings,
        tool_deps,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.idempotency = RedisStore(redis) if redis else MemoryStore()
        limiter: Limiter = RedisLimiter(redis) if redis else PgLimiter(sessionmaker)
        app.state.limiter = limiter if settings.rate_limits else WithoutRateLimits(limiter)
        await ensure_bucket(settings)
        async with system_session(sessionmaker) as session:  # Resana's own practice templates
            await ensure_templates(session)
        registration = (
            asyncio.create_task(register_until_done(settings))
            if settings.platform_mode == "http"
            else None
        )
        async with mcp_server.session_manager.run():
            try:
                yield
            finally:
                if registration is not None:
                    registration.cancel()
                app.state.shutting_down = True
                if redis is not None:
                    await redis.aclose()
                await platform.aclose()
                if media is not None:
                    await media.aclose()
                await engine.dispose()

    app = FastAPI(
        title="sohbat API",
        version=__version__,
        description="Sohbat — AI interviews from practice to hiring, part of Resana AI. Conventions: README §7 of the Resana docs.",
        lifespan=lifespan,
        openapi_tags=[
            {"name": "practice", "description": "Practice interviews, plans and progress"},
            {"name": "kits", "description": "Interview kits, versions and the question bank"},
            {"name": "interviews", "description": "AI interview rounds and invitations"},
            {
                "name": "room",
                "description": "The candidate's room: consents, joining, text and asynchronous modes",
            },
            {"name": "reports", "description": "Evidence-based reports, reviews and exports"},
            {"name": "live", "description": "The human interview assistant"},
            {"name": "org", "description": "Settings, usage, fairness and operations"},
        ],
        generate_unique_id_function=lambda route: route.name,
    )
    app.state.sessionmaker = sessionmaker
    tool_deps.app = app
    app.state.platform = platform
    app.state.settings = settings
    app.state.bus = session_bus
    app.state.blob = blob
    app.state.media = media
    install_problem_handlers(app)
    problem_only_openapi(app)
    app.add_middleware(TextGuard)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "ETag",
            "Location",
            "RateLimit-Limit",
            "RateLimit-Remaining",
            "RateLimit-Reset",
            "Upload-Offset",
            "Upload-Length",
            "Tus-Resumable",
        ],
    )
    app.include_router(health)
    app.include_router(v1, prefix="/v1")
    app.include_router(internal_router)  # /internal/v1/... for the conductor
    if settings.platform_mode == "fake":
        from sohbat_api.api.v1.dev import router as dev

        app.include_router(dev, prefix="/v1")
    app.mount("/mcp", mcp_app)  # MCP server (Streamable HTTP) for the Core MCP gateway
    setup_telemetry(
        app,
        service_name="sohbat-api",
        endpoint=settings.otel_endpoint,
        log_level=settings.log_level,
    )
    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn sohbat_api.main:app` builds the app lazily, so importing this module needs no env.
    if name == "app":
        return create_app()
    raise AttributeError(name)
