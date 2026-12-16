"""A small authenticated client for Core's Platform API, shared by the API and the workers.

Client-credentials token, cached until a minute before it expires; bounded retries on transport
errors and 502/503/504 for idempotent calls. Core errors surface as :class:`CoreError` with the
HTTP status, so callers can tell "not found" from "Core is down".
"""

import time
from typing import Any

import anyio
import httpx
import structlog

log = structlog.get_logger()
_RETRYABLE = {502, 503, 504}


class CoreError(Exception):
    def __init__(self, status: int, message: str, *, code: str | None = None) -> None:
        super().__init__(f"{status} {message}")
        self.status = status
        self.code = code
        self.message = message


class CoreClient:
    def __init__(
        self,
        *,
        api_url: str,
        token_url: str | None,
        client_id: str,
        client_secret: str,
        timeout: float = 5.0,
        transport: httpx.AsyncBaseTransport | None = None,
        user_agent: str = "sohbat",
    ) -> None:
        self._api_url = api_url.rstrip("/")
        self._token_url = token_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._http = httpx.AsyncClient(
            timeout=timeout, transport=transport, headers={"User-Agent": user_agent}
        )
        self._token: str | None = None
        self._expires = 0.0
        self._lock = anyio.Lock()

    async def service_token(self) -> str:
        async with self._lock:
            if self._token and time.monotonic() < self._expires - 60:
                return self._token
            if self._token_url is None:
                raise CoreError(503, "no token url configured", code="not_configured")
            try:
                response = await self._http.post(
                    self._token_url,
                    data={"grant_type": "client_credentials", "scope": "platform"},
                    auth=(self._client_id, self._client_secret),
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise CoreError(503, "Core token endpoint unavailable", code="unavailable") from exc
            body = response.json()
            self._token = str(body["access_token"])
            self._expires = time.monotonic() + float(body.get("expires_in", 300))
            return self._token

    async def request(
        self,
        method: str,
        path: str,
        *,
        idempotent: bool | None = None,
        org: str | None = None,
        timeout: float | None = None,  # noqa: ASYNC109
        raw: bool = False,
        **kwargs: Any,
    ) -> Any:
        """One call. ``raw=True`` returns the body's bytes (a file) instead of parsed JSON."""
        retries = (
            2
            if (idempotent if idempotent is not None else method in {"GET", "PUT", "DELETE"})
            else 0
        )
        extra = dict(kwargs.pop("headers", {}))
        if org:
            extra["X-Resana-Org"] = org
        for attempt in range(retries + 1):
            try:
                headers = {"Authorization": f"Bearer {await self.service_token()}", **extra}
                response = await self._http.request(
                    method,
                    f"{self._api_url}{path}",
                    headers=headers,
                    timeout=timeout if timeout is not None else httpx.USE_CLIENT_DEFAULT,
                    **kwargs,
                )
            except httpx.TransportError as exc:
                if attempt < retries:
                    await anyio.sleep(0.2 * 2**attempt)
                    continue
                log.warning("core_call_failed", path=path, error=type(exc).__name__)
                raise CoreError(503, "Core is unavailable", code="unavailable") from exc
            if response.status_code in _RETRYABLE and attempt < retries:
                await anyio.sleep(0.2 * 2**attempt)
                continue
            if response.status_code >= 400:
                code = None
                message = response.reason_phrase
                try:
                    body = response.json()
                    code = body.get("code") if isinstance(body, dict) else None
                    detail = body.get("detail") if isinstance(body, dict) else None
                    message = str(detail)[:300] if detail else message
                except ValueError:
                    pass
                raise CoreError(response.status_code, message, code=code)
            if raw:
                return response.content
            return response.json() if response.content else None
        raise AssertionError("unreachable")  # pragma: no cover

    async def aclose(self) -> None:
        await self._http.aclose()
