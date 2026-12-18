"""The conductor's view of the product API (``/internal/v1``): configuration in, turns and the end out."""

from typing import Any, Protocol

from sohbat_common.coreclient import CoreClient, CoreError


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"{status} {message}")
        self.status = status


class ApiClient(Protocol):
    async def config(self, session_id: str) -> dict[str, Any]: ...
    async def turns(
        self,
        session_id: str,
        segments: list[dict[str, Any]],
        question_index: int | None,
        *,
        live: bool = False,
    ) -> dict[str, Any]: ...
    async def status(self, session_id: str, status: str) -> dict[str, Any]: ...
    async def complete(
        self, session_id: str, completion: str, reason: str | None = None
    ) -> dict[str, Any]: ...
    async def void(self, session_id: str, reason: str) -> dict[str, Any]: ...
    async def aclose(self) -> None: ...


class HttpApiClient:
    """Authenticates with the product's own Core service client (``scope=platform``)."""

    def __init__(self, client: CoreClient) -> None:
        self._c = client

    async def _call(self, method: str, path: str, **kw: Any) -> dict[str, Any]:
        try:
            body = await self._c.request(method, f"/internal/v1/sessions/{path}", **kw)
        except CoreError as exc:
            raise ApiError(exc.status, exc.message) from exc
        return dict(body or {})

    async def config(self, session_id: str) -> dict[str, Any]:
        return await self._call("GET", f"{session_id}/config", idempotent=True)

    async def turns(
        self,
        session_id: str,
        segments: list[dict[str, Any]],
        question_index: int | None,
        *,
        live: bool = False,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"segments": segments}
        if question_index is not None:
            body["question_index"] = question_index
        if live:
            body["status"] = "live"
        return await self._call("POST", f"{session_id}/turns", json=body)

    async def status(self, session_id: str, status: str) -> dict[str, Any]:
        return await self._call(
            "POST", f"{session_id}/status", json={"status": status}, idempotent=True
        )

    async def complete(
        self, session_id: str, completion: str, reason: str | None = None
    ) -> dict[str, Any]:
        return await self._call(
            "POST",
            f"{session_id}/complete",
            json={"completion": completion, "reason": reason},
            idempotent=True,
        )

    async def void(self, session_id: str, reason: str) -> dict[str, Any]:
        return await self._call(
            "POST", f"{session_id}/void", json={"reason": reason}, idempotent=True
        )

    async def aclose(self) -> None:
        await self._c.aclose()
