"""How this product is known to Resana Core.

The manifest ``deploy/resana/product.yaml`` is the single source of truth: Core reads it at start-up
(``CORE_PRODUCT_MANIFESTS``) and derives the OIDC clients, scopes, event routing, MCP gateway
entry, tool classes, plans and quotas from it. This module loads the same file for two jobs:

- the tool catalogue and the manifest must agree (a test holds them together), and
- ``SOHBAT_CORE_REGISTER=true`` PUTs it to ``/platform/v1/products/sohbat`` at start-up, for a Core
  that does not load files (the client then needs ``core.products:write``). Off by default.

Prompts are registered with Core's prompt registry separately and always in ``http`` mode: they are
not part of the manifest. Registration runs in the background, retries until Core answers and never
stops the API.
"""

import os
import re
from pathlib import Path
from typing import Any

import anyio
import httpx
import structlog
import yaml

from sohbat_api.settings import Settings
from sohbat_common.ai import CoreAi
from sohbat_common.coreclient import CoreClient
from sohbat_common.prompts import PROMPT_IDS

log = structlog.get_logger()

PRODUCT = "sohbat"
_VARIABLE = re.compile(r"\$\{(\w+)(?::-([^}]*))?\}")


def manifest_file(settings: Settings | None = None) -> Path:
    """The manifest next to the sources (a checkout) or in the image (``/app/deploy/resana``)."""
    configured = settings.manifest_path if settings else os.environ.get("SOHBAT_MANIFEST_PATH")
    if configured:
        return Path(configured)
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "deploy" / "resana" / "product.yaml"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("deploy/resana/product.yaml was not found; set SOHBAT_MANIFEST_PATH")


def expand(text: str, env: dict[str, str] | None = None) -> str:
    """``${VAR:-default}`` as Core expands it, so the file means the same in both places."""
    source = os.environ if env is None else env
    return _VARIABLE.sub(lambda m: source.get(m.group(1)) or (m.group(2) or ""), text)


def manifest(settings: Settings | None = None, env: dict[str, str] | None = None) -> dict[str, Any]:
    loaded = yaml.safe_load(expand(manifest_file(settings).read_text(encoding="utf-8"), env))
    if not isinstance(loaded, dict) or loaded.get("id") != PRODUCT:
        raise ValueError("deploy/resana/product.yaml is not Sohbat's manifest")
    return loaded


def manifest_scopes(data: dict[str, Any] | None = None) -> list[str]:
    return [str(s["name"]) for s in (data or manifest())["scopes"]]


def manifest_tools(data: dict[str, Any] | None = None) -> dict[str, str]:
    return {str(k): str(v) for k, v in (data or manifest())["tools"].items()}


async def register(settings: Settings, http: httpx.AsyncClient | None = None) -> dict[str, Any]:
    if settings.platform_token_url is None:
        raise RuntimeError("SOHBAT_PLATFORM_TOKEN_URL is required to register with Core")
    async with http or httpx.AsyncClient(timeout=settings.platform_timeout_seconds) as client:
        token = await client.post(
            str(settings.platform_token_url),
            data={"grant_type": "client_credentials", "scope": "platform"},
            auth=(settings.platform_client_id, settings.platform_client_secret.get_secret_value()),
        )
        token.raise_for_status()
        response = await client.put(
            f"{str(settings.platform_api_url).rstrip('/')}/products/{PRODUCT}",
            json=manifest(settings),
            headers={"Authorization": f"Bearer {token.json()['access_token']}"},
        )
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        return body


async def register_prompts(settings: Settings) -> int:
    client = CoreClient(
        api_url=str(settings.platform_api_url),
        token_url=str(settings.platform_token_url) if settings.platform_token_url else None,
        client_id=settings.platform_client_id,
        client_secret=settings.platform_client_secret.get_secret_value(),
        timeout=settings.platform_timeout_seconds,
        user_agent="sohbat-api",
    )
    try:
        return await CoreAi(client).register_prompts()
    finally:
        await client.aclose()


async def register_until_done(
    settings: Settings, *, attempts: int = 40, delay: float = 2.0
) -> bool:
    for attempt in range(attempts):
        try:
            if settings.core_register:
                await register(settings)
                log.info("core_registered", product=PRODUCT)
            count = await register_prompts(settings)
        except (httpx.HTTPError, RuntimeError, KeyError) as exc:
            log.warning("core_registration_retry", attempt=attempt + 1, error=repr(exc)[:300])
            await anyio.sleep(min(delay * 2**attempt, 30.0))
            continue
        if count != len(PROMPT_IDS):
            log.warning("prompt_registration_incomplete", count=count, expected=len(PROMPT_IDS))
            if attempt + 1 < attempts:
                await anyio.sleep(min(delay * 2**attempt, 30.0))
            continue
        log.info("prompts_registered", count=count)
        return True
    log.error("core_registration_gave_up", product=PRODUCT)
    return False
