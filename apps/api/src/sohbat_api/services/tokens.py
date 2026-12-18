"""Candidate-facing tokens: invitation links (``iv_``), public links (``pl_``), practice links
(``pr_``) and the short-lived session token a candidate gets after joining."""

import secrets
from datetime import timedelta
from typing import Any

import jwt

from sohbat_api.errors import Problem
from sohbat_api.services.common import now
from sohbat_api.settings import get_settings
from sohbat_common.crypto import token_hash

PREFIXES = {
    "iv": "invitation",
    "pl": "public_link",
    "pr": "practice",
    "cs": "consent",
    "lv": "live",
}
AUDIENCE = "sohbat-session"


def new_link_token(prefix: str) -> str:
    return f"{prefix}_{secrets.token_urlsafe(12)}"


def link_kind(token: str) -> str | None:
    return PREFIXES.get(token.partition("_")[0]) if "_" in token else None


def hash_link(token: str) -> str:
    return token_hash(token)


def issue_session_token(
    *, session_id: str, tenant_id: str, device_id: str, kind: str
) -> tuple[str, int]:
    settings = get_settings()
    ttl = timedelta(minutes=settings.session_token_minutes)
    claims = {
        "sid": session_id,
        "tid": tenant_id,
        "dev": device_id,
        "knd": kind,
        "aud": AUDIENCE,
        "iat": int(now().timestamp()),
        "exp": int((now() + ttl).timestamp()),
    }
    token = jwt.encode(claims, settings.secret_key.get_secret_value(), algorithm="HS256")
    return token, int(ttl.total_seconds())


def read_session_token(token: str) -> dict[str, Any]:
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            get_settings().secret_key.get_secret_value(),
            algorithms=["HS256"],
            audience=AUDIENCE,
            options={"require": ["exp", "sid", "tid", "dev"], "verify_exp": False},
        )
    except jwt.PyJWTError as exc:
        raise Problem(401, "invalid-token", "Invalid or expired token") from exc
    if int(claims["exp"]) <= int(now().timestamp()):  # the product clock, so time can be moved
        raise Problem(401, "invalid-token", "Invalid or expired token")
    return claims
