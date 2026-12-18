"""Run code only on the connected Tavan service, under a room-specific identifier."""

import hashlib
import re
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from sohbat_api.errors import Problem
from sohbat_api.models.kits import KitVersion
from sohbat_api.models.sessions import Session
from sohbat_api.services.sessions import kit_doc_for
from sohbat_api.settings import Settings


class Snippet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: str = Field(min_length=1, max_length=120)
    language: Literal["python", "javascript", "typescript", "go", "java", "cpp", "php", "sql"]
    source: str = Field(min_length=1, max_length=100_000)
    stdin: str = Field(default="", max_length=100_000)


def available_questions(sess: Session, version: KitVersion | None, settings: Settings) -> list[str]:
    if not (
        settings.tavan_enabled
        and settings.tavan_url
        and settings.platform_token_url
        and version
        and sess.interview_id
        and not sess.preview
        and sess.disclosure_confirmed_at
    ):
        return []
    return [
        q["id"] for q in kit_doc_for(sess, version)["questions"] if q.get("type") == "technical"
    ]


async def run(
    sess: Session,
    version: KitVersion | None,
    settings: Settings,
    question_id: str,
    *,
    snippet: Snippet | None = None,
    run_id: str = "",
) -> dict[str, Any]:
    enabled = available_questions(sess, version, settings)
    if not enabled or not version:
        raise Problem(404, "tavan-unavailable", "Coding is not available in this room")
    questions = kit_doc_for(sess, version)["questions"]
    if (
        sess.status != "live"
        or question_id not in enabled
        or not 0 <= sess.question_index < len(questions)
        or questions[sess.question_index]["id"] != question_id
    ):
        raise Problem(403, "forbidden", "Only the current technical question can run code")
    if not snippet and not re.fullmatch(r"run_[a-zA-Z0-9_-]{1,64}", run_id):
        raise Problem(404, "not-found", "Run not found")
    # Stable across retries and separate for every question, room and tenant.
    room = hashlib.sha256(f"{sess.tenant_id}/{sess.id}/{question_id}".encode()).hexdigest()[:32]
    url = str(settings.tavan_url).rstrip("/") + "/v1/integrations/sohbat/runs"
    try:
        async with httpx.AsyncClient(
            timeout=settings.platform_timeout_seconds, follow_redirects=False
        ) as client:
            issued = await client.post(
                str(settings.platform_token_url),
                auth=(
                    settings.platform_client_id,
                    settings.platform_client_secret.get_secret_value(),
                ),
                data={
                    "grant_type": "client_credentials",
                    "scope": "tavan.sandbox:write",
                    "audience": "tavan",
                },
            )
            issued.raise_for_status()
            headers = {
                "Authorization": "Bearer " + issued.json()["access_token"],
                "X-Resana-Org": sess.tenant_id,
            }
            if snippet:
                response = await client.post(
                    url,
                    headers=headers,
                    json={"room_id": room, **snippet.model_dump(exclude={"question_id"})},
                )
            else:
                response = await client.get(
                    f"{url}/{run_id}", headers=headers, params={"room_id": room}
                )
            if response.status_code in (403, 404, 422, 429):
                raise Problem(
                    response.status_code, "tavan-unavailable", "Tavan cannot complete this run"
                )
            response.raise_for_status()
            payload = response.json()
            return {
                k: payload[k]
                for k in ("id", "status", "verdict", "cases", "compile_output", "cpu_ms")
                if k in payload
            }
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise Problem(503, "tavan-unavailable", "Tavan is currently unavailable") from exc
