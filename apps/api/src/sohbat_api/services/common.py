"""Helpers every service uses: field encryption, contact keys, tenant binding, the clock."""

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api import clock
from sohbat_api.settings import get_settings
from sohbat_common.crypto import FieldCipher, contact_key
from sohbat_common.phone import normalize_phone

_cipher: FieldCipher | None = None


def cipher() -> FieldCipher:
    global _cipher
    if _cipher is None:
        _cipher = FieldCipher(get_settings().secret_bytes)
    return _cipher


def enc(tenant_id: str, value: str | None) -> str | None:
    return cipher().encrypt(tenant_id, value) if value else None


def dec(tenant_id: str, token: str | None) -> str:
    if not token:
        return ""
    try:
        return cipher().decrypt(tenant_id, token)
    except Exception:  # a key rotation or a corrupted value must not take a page down
        return ""


def normalize_contact(value: str) -> str:
    """A phone in E.164 or a lower-cased e-mail: the form contact keys are computed on."""
    value = value.strip()
    if "@" in value:
        return value.lower()
    return normalize_phone(value) or value


def contact_hmac(tenant_id: str, value: str) -> str:
    return contact_key(get_settings().secret_bytes, tenant_id, normalize_contact(value))


async def bind_tenant(session: AsyncSession, tenant_id: str) -> None:
    """After resolving a token in a public request, scope the rest of the transaction by RLS."""
    await session.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": tenant_id})


def now() -> datetime:
    return clock.now()


def month_key(at: datetime | None = None) -> str:
    return (at or now()).strftime("%Y-%m")


def drop_none(data: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in data.items() if v is not None}
