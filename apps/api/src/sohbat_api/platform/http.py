"""HTTP client for the Core Platform API on top of the shared :class:`CoreClient`."""

import asyncio
import re
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import httpx
import structlog

from sohbat_api.errors import Problem
from sohbat_api.platform import Speech
from sohbat_api.platform.models import (
    Entitlements,
    Notification,
    OrgMember,
    OtpChallenge,
    PlatformUser,
    PolicyDecision,
    Upload,
)
from sohbat_api.settings import Settings
from sohbat_common.ai import AiResult, AiUnavailable, CoreAi
from sohbat_common.coreclient import CoreClient, CoreError
from sohbat_common.prompts import load
from sohbat_common.speech import CoreSpeech, NoSpeech

log = structlog.get_logger()


def valid_identifier(value: object) -> bool:
    """Only accept a single Core identifier. Use this before any dependent side effect."""
    return (
        isinstance(value, str)
        and value not in {".", ".."}
        and re.fullmatch(r"[a-zA-Z0-9_.:-]+", value) is not None
    )


def _seg(value: str, field: str) -> str:
    """Validate one identifier before constructing a Core request or obtaining a token."""
    if not valid_identifier(value):
        raise Problem(422, "validation-error", f"{field}: invalid identifier")
    return quote(value, safe="")


def _unavailable(exc: CoreError) -> Problem:
    if exc.status == 404:
        return Problem(404, "not-found", "Not found")
    return Problem(503, "upstream-unavailable", "Resana Core is unavailable", detail=exc.message)


class HttpPlatform:
    def __init__(
        self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self._settings = settings
        self.client = CoreClient(
            api_url=str(settings.platform_api_url),
            token_url=str(settings.platform_token_url) if settings.platform_token_url else None,
            client_id=settings.platform_client_id,
            client_secret=settings.platform_client_secret.get_secret_value(),
            timeout=settings.platform_timeout_seconds,
            transport=transport,
            user_agent="sohbat-api",
        )
        self._ai_slots = asyncio.Semaphore(settings.ai_max_parallel)
        self._ai = CoreAi(self.client, timeout=settings.ai_timeout_seconds)
        self.speech: Speech = CoreSpeech(self.client) if settings.speech_enabled else NoSpeech()
        self._authz_cache: dict[tuple[str, str, str], tuple[bool, float]] = {}

    async def _call(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            return await self.client.request(method, path, **kwargs)
        except CoreError as exc:
            raise _unavailable(exc) from exc

    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool:
        import time

        key = (subject, relation, object)
        cached = self._authz_cache.get(key)
        if cached and cached[1] > time.monotonic():
            return cached[0]
        body = await self._call(
            "POST",
            "/authz/check",
            idempotent=True,
            json={"user": subject, "relation": relation, "object": object},
            org=object.removeprefix("org:") if object.startswith("org:") else None,
        )
        allowed = bool(body["allowed"])
        self._authz_cache[key] = (allowed, time.monotonic() + self._settings.authz_cache_seconds)
        if len(self._authz_cache) > 10_000:
            self._authz_cache.clear()
        return allowed

    async def get_user(self, user_id: str) -> PlatformUser:
        return PlatformUser.model_validate(
            await self._call("GET", f"/users/{_seg(user_id, 'user_id')}")
        )

    async def org_profile(self, org_id: str) -> dict[str, Any]:
        body: dict[str, Any] = await self._call("GET", f"/orgs/{_seg(org_id, 'org_id')}")
        return {"name": body.get("name", "")}

    async def org_members(self, org_id: str) -> list[OrgMember]:
        body = await self._call("GET", f"/orgs/{_seg(org_id, 'org_id')}/members", org=org_id)
        return [OrgMember.model_validate(m) for m in body["items"]]

    async def send_otp(self, *, destination: str, purpose: str, binding: str) -> OtpChallenge:
        return OtpChallenge.model_validate(
            await self._call(
                "POST",
                "/otp",
                json={"destination": destination, "purpose": purpose, "binding": binding},
            )
        )

    async def verify_otp(self, *, otp_id: str, code: str, binding: str) -> bool:
        """The code is right and was sent for exactly this use: a code of another contact or
        another page confirms nothing here."""
        body = await self._call(
            "POST", f"/otp/{_seg(otp_id, 'otp_id')}/verify", idempotent=True, json={"code": code}
        )
        return bool(body and body.get("verified") and body.get("bound_hash") == binding)

    async def notify(self, notification: Notification) -> str:
        headers = (
            {"Idempotency-Key": notification.idempotency_key}
            if notification.idempotency_key
            else {}
        )
        body = await self._call(
            "POST",
            "/notifications",
            idempotent=bool(notification.idempotency_key),
            headers=headers,
            json=notification.model_dump(mode="json", exclude={"idempotency_key"}),
        )
        return str((body or {}).get("id", ""))

    async def send_message(
        self,
        *,
        channel: str,
        to: str,
        text: str,
        subject: str | None = None,
        org_id: str | None = None,
        locale: str = "fa",
        idempotency_key: str | None = None,
        ref: str | None = None,
    ) -> str:
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key else {}
        body = await self._call(
            "POST",
            "/messages",
            idempotent=bool(idempotency_key),
            headers=headers,
            json={
                "channel": channel,
                "to": to,
                "body": text,
                "subject": subject,
                "org_id": org_id,
                "locale": locale,
                "ref": ref,  # core.message.failed carries it back: the invitation it belongs to
                "transactional": True,
                "retain_recipient": False,  # Core keeps no copy of a candidate's contact
            },
        )
        return str((body or {}).get("id", ""))

    async def create_upload(
        self, *, filename: str, content_type: str, size: int, purpose: str, org_id: str | None
    ) -> Upload:
        return Upload.model_validate(
            await self._call(
                "POST",
                "/files",
                params={
                    "for": "service"
                },  # our own server uploads: the link is on Core's internal URL
                json={
                    "name": filename,
                    "content_type": content_type,
                    "size": size,
                    "purpose": purpose,
                    "org_id": org_id,
                },
            )
        )

    async def store_file(
        self, *, filename: str, content_type: str, data: bytes, purpose: str, org_id: str | None
    ) -> str:
        upload = await self.create_upload(
            filename=filename,
            content_type=content_type,
            size=len(data),
            purpose=purpose,
            org_id=org_id,
        )
        try:
            response = await self.client._http.put(
                upload.upload_url, content=data, headers={"Content-Type": content_type}
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
        return upload.file_id

    async def file_content(self, file_id: str) -> bytes:
        content: bytes = await self._call(
            "GET", f"/files/{_seg(file_id, 'file_id')}/content", raw=True
        )
        return content

    async def file_url(self, file_id: str, *, ttl_seconds: int = 60) -> str:
        body = await self._call(
            "GET",
            f"/files/{_seg(file_id, 'file_id')}/url",
            params={"ttl": ttl_seconds, "for": "browser"},
        )
        return str(body["url"])

    async def delete_file(self, file_id: str) -> None:
        await self._call("DELETE", f"/files/{_seg(file_id, 'file_id')}")

    async def parse_document(
        self, *, file_id: str, kind: str, retain: bool = False
    ) -> dict[str, Any]:
        body: dict[str, Any] = await self._call(
            "POST",
            "/documents/parse",
            idempotent=True,
            json={"file_id": file_id, "kind": kind, "retain": retain},
        )
        return body

    async def create_grant(
        self,
        *,
        subject: str,
        audience: str,
        purpose: str,
        data: list[str],
        org_id: str | None = None,
    ) -> str:
        payload: dict[str, Any] = {
            "subject": subject,
            "audience": audience,
            "purpose": purpose,
            "data": data,
        }
        if org_id is not None:
            if not valid_identifier(org_id):
                raise Problem(422, "validation-error", "Invalid grant organisation")
            payload["org_id"] = org_id
        body = await self._call(
            "POST",
            "/grants",
            json=payload,
            org=org_id,
            headers={"Idempotency-Key": str(uuid4())},
            idempotent=True,
        )
        if not isinstance(body, dict) or not valid_identifier(body.get("id")):
            raise Problem(503, "unavailable", "Core did not return a grant")
        return str(body["id"])

    async def revoke_grant(self, grant_id: str) -> None:
        await self._call("DELETE", f"/grants/{_seg(grant_id, 'grant_id')}")

    async def report_dsr_result(
        self, *, dsr_id: str, status: str, export_file_id: str | None = None
    ) -> None:
        await self._call(
            "POST",
            f"/dsr/{_seg(dsr_id, 'dsr_id')}/result",
            idempotent=True,
            json={"status": status, "export_file_id": export_file_id},
        )

    async def entitlements(self, org_id: str) -> Entitlements:
        return Entitlements.model_validate(
            await self._call("GET", "/entitlements", params={"org_id": org_id}, org=org_id)
        )

    async def report_usage(
        self, *, org_id: str, metric: str, quantity: int, idempotency_key: str
    ) -> None:
        await self._call(
            "POST",
            "/usage",
            idempotent=True,
            headers={"Idempotency-Key": idempotency_key},
            json={"org_id": org_id, "unit": metric, "quantity": quantity, "product": "sohbat"},
        )

    async def policy_check(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        org_id: str | None,
        run_id: str | None,
        arguments: dict[str, Any],
    ) -> PolicyDecision:
        body = await self._call(
            "POST",
            "/policies/check",
            idempotent=True,
            json={
                "agent": agent,
                "subject": on_behalf_of,
                "action": action,
                "org_id": org_id,
                "run_id": run_id,
                "arguments": arguments,
            },
        )
        decision: PolicyDecision = body["decision"]
        return decision

    async def request_approval(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        summary: str,
        payload: dict[str, Any],
        org_id: str | None,
    ) -> str:
        body = await self._call(
            "POST",
            "/approvals",
            json={
                "agent": agent,
                "subject": on_behalf_of,
                "action": action,
                "summary": summary,
                "payload": payload,
                "org_id": org_id,
            },
        )
        return str(body["id"])

    async def ai_run(
        self, name: str, data: dict[str, Any], *, locale: str = "fa", org_id: str | None = None
    ) -> AiResult:
        # a caller holds a database connection while the model thinks: a few may, the rest go on
        # without the model at once
        if self._ai_slots.locked():
            raise AiUnavailable("busy")
        async with self._ai_slots:
            return await self._ai.run(load(name), data, locale=locale, org_id=org_id)

    async def ai_available(self) -> bool:
        return await self._ai.available()

    async def register_prompts(self) -> int:
        return await self._ai.register_prompts()

    async def audit_event(
        self,
        *,
        org_id: str,
        actor: dict[str, Any],
        action: str,
        subject: str | None = None,
        meta: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> None:
        await self._call(
            "POST",
            "/audit/events",
            idempotent=bool(idempotency_key),
            org=org_id,
            headers={"Idempotency-Key": idempotency_key} if idempotency_key else {},
            json={"actor": actor, "action": action, "subject": subject, "meta": meta or {}},
        )

    async def aclose(self) -> None:
        await self.client.aclose()
