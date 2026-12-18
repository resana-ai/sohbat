"""An in-process stand-in for Resana Core, for tests and standalone demos.

Mirrors the slice of the Platform API this product uses, keeps what it was asked to do (messages,
notifications, usage, approvals, grants) so tests can assert on it, and lets a test script the AI:
``platform.ai_handlers["conductor.select_probe.v1"] = lambda data: {...}``. With no handler the AI
is unavailable, which is exactly what a local Core without an upstream key answers.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sohbat_api.errors import Problem
from sohbat_api.platform import Speech
from sohbat_api.platform.models import (
    Entitlements,
    Notification,
    OrgMember,
    OrgRef,
    OtpChallenge,
    PlatformUser,
    PolicyDecision,
    Upload,
)
from sohbat_common.ai import AiResult, AiUnavailable
from sohbat_common.ids import new_id
from sohbat_common.speech import NoSpeech


class FakePlatform:
    def __init__(
        self,
        personas: dict[str, dict[str, set[str]]] | None = None,
        names: dict[str, str] | None = None,
        orgs: dict[str, str] | None = None,
        entitlements: Entitlements | None = None,
        *,
        upload_base_url: str = "http://localhost:8800/v1/dev/uploads",
    ) -> None:
        self.personas = personas or {}
        self.names = names or {}
        self.orgs = orgs or {}
        self._entitlements = entitlements or Entitlements(
            plan="team", limits={"ai_interviews": -1, "active_kits": -1, "interview_seats": 5}
        )
        self.upload_base_url = upload_base_url
        self.speech: Speech = NoSpeech()
        self.sent: list[dict[str, Any]] = []
        self.notifications: list[Notification] = []
        self.usage: dict[str, tuple[str, int]] = {}
        self.approvals: list[dict[str, Any]] = []
        self.grants: dict[str, dict[str, Any]] = {}
        self.dsr_results: list[dict[str, Any]] = []
        self.files: dict[str, bytes] = {}
        self.parsed: dict[str, dict[str, Any]] = {}
        self.otps: dict[str, tuple[str, str]] = {}
        self.policy: PolicyDecision = "allow"
        self.policy_calls: list[dict[str, Any]] = []
        self.ai_handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}
        self.ai_calls: list[tuple[str, dict[str, Any]]] = []
        self.fail_usage = False
        self.audits: list[dict[str, Any]] = []

    # --- identity and authorisation ---------------------------------------------------------
    async def authz_check(self, *, subject: str, relation: str, object: str) -> bool:
        user = subject.removeprefix("user:")
        org = object.removeprefix("org:")
        roles = self.personas.get(user, {}).get(org, set())
        if relation == "member":
            return bool(roles)
        if relation in {"admin", "owner"}:
            return bool(roles & {"owner", "admin"})
        if relation == "recruiter":
            return bool(roles & {"owner", "admin", "recruiter"})
        return relation in roles or bool(roles & {"owner", "admin"})

    async def get_user(self, user_id: str) -> PlatformUser:
        if user_id not in self.personas and user_id not in self.names:
            raise Problem(404, "not-found", "Not found")
        orgs = [
            OrgRef(id=org, name=self.orgs.get(org, org), role=sorted(roles)[0])
            for org, roles in self.personas.get(user_id, {}).items()
            if org.startswith("org")
        ]
        return PlatformUser(id=user_id, name=self.names.get(user_id, user_id), orgs=orgs)

    async def org_profile(self, org_id: str) -> dict[str, Any]:
        return {"name": self.orgs.get(org_id, org_id)}

    async def org_members(self, org_id: str) -> list[OrgMember]:
        return [
            OrgMember(user_id=u, name=self.names.get(u, u), role=sorted(m[org_id])[0])
            for u, m in self.personas.items()
            if org_id in m
        ]

    async def send_otp(self, *, destination: str, purpose: str, binding: str) -> OtpChallenge:
        otp_id = new_id("otp")
        self.otps[otp_id] = ("123456", binding)
        return OtpChallenge(
            id=otp_id,
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
            destination_masked=destination[:4] + "***" + destination[-2:],
        )

    async def verify_otp(self, *, otp_id: str, code: str, binding: str) -> bool:
        return self.otps.get(otp_id) == (code, binding)

    # --- comms ------------------------------------------------------------------------------
    async def notify(self, notification: Notification) -> str:
        self.notifications.append(notification)
        return new_id("ntf")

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
        if idempotency_key and any(m.get("key") == idempotency_key for m in self.sent):
            return next(str(m["id"]) for m in self.sent if m.get("key") == idempotency_key)
        message_id = new_id("msg")
        self.sent.append(
            {
                "id": message_id,
                "channel": channel,
                "to": to,
                "text": text,
                "subject": subject,
                "org_id": org_id,
                "key": idempotency_key,
                "ref": ref,
            }
        )
        return message_id

    # --- files and documents ----------------------------------------------------------------
    async def create_upload(
        self, *, filename: str, content_type: str, size: int, purpose: str, org_id: str | None
    ) -> Upload:
        file_id = new_id("file")
        return Upload(
            file_id=file_id,
            upload_url=f"{self.upload_base_url}/{file_id}",
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
        )

    async def store_file(
        self, *, filename: str, content_type: str, data: bytes, purpose: str, org_id: str | None
    ) -> str:
        file_id = new_id("file")
        self.files[file_id] = data
        return file_id

    async def file_content(self, file_id: str) -> bytes:
        if file_id not in self.files:
            raise Problem(404, "not-found", "Not found")
        return self.files[file_id]

    async def file_url(self, file_id: str, *, ttl_seconds: int = 60) -> str:
        return f"http://files.test/{file_id}?ttl={ttl_seconds}"

    async def delete_file(self, file_id: str) -> None:
        self.files.pop(file_id, None)

    async def parse_document(
        self, *, file_id: str, kind: str, retain: bool = False
    ) -> dict[str, Any]:
        if file_id in self.parsed:
            return self.parsed[file_id]
        data = self.files.get(file_id)
        if data is None:
            raise Problem(404, "not-found", "Not found")
        return {"text": data.decode("utf-8", "replace"), "pages": 1}

    # --- consent, dsr, billing, agents ------------------------------------------------------
    async def create_grant(
        self,
        *,
        subject: str,
        audience: str,
        purpose: str,
        data: list[str],
        org_id: str | None = None,
    ) -> str:
        grant_id = new_id("grt")
        self.grants[grant_id] = {
            "org_id": org_id,
            "subject": subject,
            "audience": audience,
            "purpose": purpose,
            "data": data,
        }
        return grant_id

    async def revoke_grant(self, grant_id: str) -> None:
        self.grants.pop(grant_id, None)

    async def report_dsr_result(
        self, *, dsr_id: str, status: str, export_file_id: str | None = None
    ) -> None:
        self.dsr_results.append({"dsr_id": dsr_id, "status": status, "file": export_file_id})

    async def entitlements(self, org_id: str) -> Entitlements:
        return self._entitlements

    async def report_usage(
        self, *, org_id: str, metric: str, quantity: int, idempotency_key: str
    ) -> None:
        if self.fail_usage:
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable")
        self.usage.setdefault(idempotency_key, (metric, quantity))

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
        self.policy_calls.append({"action": action, "run_id": run_id, "arguments": arguments})
        return self.policy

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
        approval_id = new_id("apr")
        self.approvals.append(
            {
                "id": approval_id,
                "action": action,
                "summary": summary,
                "payload": payload,
                "org_id": org_id,
            }
        )
        return approval_id

    # --- ai ----------------------------------------------------------------------------------
    async def ai_run(
        self, name: str, data: dict[str, Any], *, locale: str = "fa", org_id: str | None = None
    ) -> AiResult:
        self.ai_calls.append((name, data))
        handler = self.ai_handlers.get(name)
        if handler is None:
            raise AiUnavailable("no model is configured")
        return AiResult(
            output=handler(data),
            model_route="test-route",
            prompt_version=f"prompts/sohbat/{name}@1",
        )

    async def ai_available(self) -> bool:
        return bool(self.ai_handlers)

    async def register_prompts(self) -> int:
        return 0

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
        self.audits.append(
            {"org_id": org_id, "actor": actor, "action": action, "subject": subject, "meta": meta}
        )

    async def aclose(self) -> None:
        return None
