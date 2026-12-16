"""Resana Core Platform API (``/platform/v1``): the only way this product reaches identity,
organisations and authorisation, comms, files, documents, consent, billing, agents and AI.

``get_platform`` returns the app-wide client: :class:`HttpPlatform` against a real Core,
:class:`FakePlatform` for tests and standalone demos (``SOHBAT_PLATFORM_MODE=fake``).
"""

from typing import Any, Protocol

from fastapi import Request

from sohbat_api.platform.models import (
    Entitlements,
    Notification,
    OrgMember,
    OtpChallenge,
    PlatformUser,
    PolicyDecision,
    Upload,
)
from sohbat_common.ai import AiResult
from sohbat_common.speech import Asr, Tts


class Speech(Asr, Tts, Protocol):
    """ASR and TTS together (Core has no speech endpoints yet; see docs/integration-requests.md)."""


class Platform(Protocol):
    speech: Speech

    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool: ...
    async def get_user(self, user_id: str) -> PlatformUser: ...
    async def org_profile(self, org_id: str) -> dict[str, Any]: ...
    async def org_members(self, org_id: str) -> list[OrgMember]: ...
    async def send_otp(self, *, destination: str, purpose: str, binding: str) -> OtpChallenge: ...
    async def verify_otp(self, *, otp_id: str, code: str, binding: str) -> bool: ...
    async def notify(self, notification: Notification) -> str: ...
    # comms: one transactional message to a contact (SMS, e-mail, Telegram or Bale)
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
    ) -> str: ...
    async def create_upload(
        self, *, filename: str, content_type: str, size: int, purpose: str, org_id: str | None
    ) -> Upload: ...
    async def store_file(
        self, *, filename: str, content_type: str, data: bytes, purpose: str, org_id: str | None
    ) -> str: ...
    async def file_content(self, file_id: str) -> bytes: ...
    async def file_url(self, file_id: str, *, ttl_seconds: int = 60) -> str: ...
    async def delete_file(self, file_id: str) -> None: ...
    async def parse_document(
        self, *, file_id: str, kind: str, retain: bool = False
    ) -> dict[str, Any]: ...
    async def create_grant(
        self,
        *,
        subject: str,
        audience: str,
        purpose: str,
        data: list[str],
        org_id: str | None = None,
    ) -> str: ...
    async def revoke_grant(self, grant_id: str) -> None: ...
    async def report_dsr_result(
        self, *, dsr_id: str, status: str, export_file_id: str | None = None
    ) -> None: ...
    async def entitlements(self, org_id: str) -> Entitlements: ...
    async def report_usage(
        self, *, org_id: str, metric: str, quantity: int, idempotency_key: str
    ) -> None: ...
    async def policy_check(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        org_id: str | None,
        run_id: str | None,
        arguments: dict[str, Any],
    ) -> PolicyDecision: ...
    async def request_approval(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        summary: str,
        payload: dict[str, Any],
        org_id: str | None,
    ) -> str: ...
    # ai: structured prompts of this product through Core's AI API (raises AiUnavailable)
    async def ai_run(
        self, name: str, data: dict[str, Any], *, locale: str = "fa", org_id: str | None = None
    ) -> AiResult: ...
    async def ai_available(self) -> bool: ...
    async def register_prompts(self) -> int: ...
    # audit: one entry of Core's tamper-evident audit trail (a service call, never personal data)
    async def audit_event(
        self,
        *,
        org_id: str,
        actor: dict[str, Any],
        action: str,
        subject: str | None = None,
        meta: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> None: ...
    async def aclose(self) -> None: ...


def get_platform(request: Request) -> Platform:
    platform: Platform = request.app.state.platform
    return platform


__all__ = ["Platform", "get_platform"]
