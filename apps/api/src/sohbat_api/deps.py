"""Request-scoped dependencies: the tenant-bound DB session and the Platform client."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.db import SessionMaker, set_tenant, system_session
from sohbat_api.errors import Problem
from sohbat_api.platform import Platform, get_platform
from sohbat_api.security import Principal, current_principal

PlatformDep = Annotated[Platform, Depends(get_platform)]


def get_sessionmaker(request: Request) -> SessionMaker:
    sessionmaker: SessionMaker = request.app.state.sessionmaker
    return sessionmaker


async def tenant_db(
    request: Request, principal: Annotated[Principal, Depends(current_principal)]
) -> AsyncIterator[AsyncSession]:
    """One transaction per request, scoped by RLS to the active organisation."""
    async with get_sessionmaker(request)() as session, session.begin():
        if principal.org_id:
            await set_tenant(session, principal.org_id)
        yield session


# scope="function": the transaction commits when the handler returns, before the response is sent,
# so a 2xx means the write is stored and the client's next request sees it.
TenantDB = Annotated[AsyncSession, Depends(tenant_db, scope="function")]


async def user_db(
    request: Request, principal: Annotated[Principal, Depends(current_principal)]
) -> AsyncIterator[AsyncSession]:
    """A person's own space (practice, plans, their candidate view): the tenant is the user id,
    so one person can never read another's practice, even through a bug."""
    if principal.kind == "service":
        raise Problem(403, "forbidden", "Not allowed for service tokens")
    async with get_sessionmaker(request)() as session, session.begin():
        await set_tenant(session, principal.sub)
        yield session


UserDB = Annotated[AsyncSession, Depends(user_db, scope="function")]


async def public_db(request: Request) -> AsyncIterator[AsyncSession]:
    """A transaction with no organisation yet: public handlers resolve a token first and then
    bind the tenant (``services.common.bind_tenant``)."""
    async with get_sessionmaker(request)() as session, session.begin():
        yield session


PublicDB = Annotated[AsyncSession, Depends(public_db, scope="function")]


async def system_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Cross-tenant work of trusted internal endpoints (conductor) and token lookups."""
    async with system_session(get_sessionmaker(request)) as session:
        yield session


SystemDB = Annotated[AsyncSession, Depends(system_db, scope="function")]


def get_bus(request: Request) -> Bus:
    bus: Bus = request.app.state.bus
    return bus


def get_blob(request: Request) -> BlobStore:
    blob: BlobStore = request.app.state.blob
    return blob


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


from sohbat_api.services.blob import BlobStore  # noqa: E402
from sohbat_api.settings import Settings  # noqa: E402
from sohbat_common.bus import Bus  # noqa: E402

BusDep = Annotated[Bus, Depends(get_bus)]
BlobDep = Annotated[BlobStore, Depends(get_blob)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
