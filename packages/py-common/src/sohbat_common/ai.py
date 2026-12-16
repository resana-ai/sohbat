"""Core's AI API, the only way this product reaches a language model (spec §8).

``CoreAi.run`` posts a registered prompt and its input to ``/platform/v1/ai/chat/completions`` and
returns the structured output. When Core answers "ai unavailable" (no model, budget used, timeout)
it raises :class:`AiUnavailable`; every caller has a rule-based path for that, and says so.

No model names or ids live here: the route Core used comes back in ``model_version`` and is stored
with the report, never chosen by this product.
"""

from dataclasses import dataclass
from typing import Any

import structlog

from sohbat_common.coreclient import CoreClient, CoreError
from sohbat_common.prompts import Prompt, load_all

log = structlog.get_logger()


class AiUnavailable(Exception):  # noqa: N818
    """No model answered: not configured, over budget, too slow or invalid output."""


@dataclass(frozen=True, slots=True)
class AiResult:
    output: dict[str, Any]
    model_route: str
    prompt_version: str


class CoreAi:
    def __init__(self, client: CoreClient, *, timeout: float = 20.0) -> None:
        self._client = client
        self._timeout = timeout
        self._registered = False

    async def register_prompts(self) -> int:
        """Register every prompt file with Core; safe to repeat (Core keeps versions by digest)."""
        done = 0
        for prompt in load_all():
            try:
                await self._client.request(
                    "PUT", f"/ai/prompts/{prompt.id}", json=prompt.registration(), idempotent=True
                )
                done += 1
            except CoreError as exc:
                log.warning("prompt_registration_failed", prompt=prompt.id, status=exc.status)
        self._registered = done > 0
        return done

    async def run(
        self,
        prompt: Prompt,
        data: dict[str, Any],
        *,
        locale: str = "fa",
        org_id: str | None = None,
        timeout: float | None = None,  # noqa: ASYNC109
    ) -> AiResult:
        try:
            body = await self._client.request(
                "POST",
                "/ai/chat/completions",
                json={"prompt_id": prompt.id, "input": data, "locale": locale},
                org=org_id,
                timeout=timeout or self._timeout,
                idempotent=False,
            )
        except CoreError as exc:
            if exc.status == 404 and not self._registered:
                await self.register_prompts()
            raise AiUnavailable(f"{exc.status} {exc.code or exc.message}") from exc
        output = body.get("output") if isinstance(body, dict) else None
        if not isinstance(output, dict):
            raise AiUnavailable("model returned no structured output")
        return AiResult(
            output=output,
            model_route=str(body.get("model_version") or "model"),
            prompt_version=str(body.get("prompt_version") or prompt.id),
        )

    async def available(self) -> bool:
        """Cheap probe for the retry job: does Core currently have a model?"""
        try:
            caps = await self._client.request("GET", "/capabilities", idempotent=True)
        except CoreError:
            return False
        return bool(isinstance(caps, dict) and caps.get("ai"))
