"""Choosing a follow-up: only ever from the kit's approved probes, at most two per question.

``ModelSelector`` asks ``conductor.select_probe.v1`` through Core's AI API with an 800 ms budget and
checks the answer against the list; anything else (no model, timeout, a probe that is not on the
list or was used) falls back. ``RuleSelector`` needs no model: a thin answer (few words, an
incomplete STAR) gets the next approved probe, a full one moves on. Both leave a trace of who chose.
"""

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import structlog

from sohbat_common.ai import AiUnavailable, CoreAi
from sohbat_common.heuristics import star_coverage
from sohbat_common.pii import mask_pii
from sohbat_common.prompts import load

log = structlog.get_logger()
THIN_WORDS = 45


@dataclass(frozen=True, slots=True)
class Probe:
    id: str
    text_fa: str
    text_en: str

    def text(self, language: str) -> str:
        return (self.text_en or self.text_fa) if language == "en" else self.text_fa


@dataclass(frozen=True, slots=True)
class Choice:
    action: Literal["next", "probe"]
    probe: Probe | None = None
    by: Literal["model", "rules", "none"] = "none"
    latency_ms: float = 0.0


class Selector(Protocol):
    async def choose(
        self,
        *,
        question: str,
        competency: str,
        answer: str,
        probes: list[Probe],
        used: list[str],
        language: str,
    ) -> Choice: ...


class RuleSelector:
    """No model: thin answers get the next unused approved probe, complete ones move on."""

    async def choose(
        self,
        *,
        question: str,
        competency: str,
        answer: str,
        probes: list[Probe],
        used: list[str],
        language: str,
    ) -> Choice:
        start = time.perf_counter()
        remaining = [p for p in probes if p.id not in used]
        if not remaining:
            return Choice("next", None, "rules", 0.0)
        cover = star_coverage(answer)
        complete = cover.words >= THIN_WORDS and cover.covered >= 3 and cover.has_number
        rich = cover.words >= 80 and cover.covered >= 3
        if complete or rich:
            return Choice("next", None, "rules", (time.perf_counter() - start) * 1000)
        return Choice("probe", remaining[0], "rules", (time.perf_counter() - start) * 1000)


class ModelSelector:
    def __init__(
        self, ai: CoreAi, *, timeout_ms: int, fallback: Selector | None, org_id: str | None = None
    ) -> None:
        self._ai = ai
        self._timeout = timeout_ms / 1000
        self._fallback = fallback
        self._org = org_id
        self.available = True

    async def choose(
        self,
        *,
        question: str,
        competency: str,
        answer: str,
        probes: list[Probe],
        used: list[str],
        language: str,
    ) -> Choice:
        remaining = [p for p in probes if p.id not in used]
        if not remaining:
            return Choice("next", None, "none", 0.0)
        start = time.perf_counter()
        payload: dict[str, Any] = {
            "question": question,
            "competency": competency,
            "answer": mask_pii(answer),
            "used_probe_ids": used,
            "probes": [{"id": p.id, "text": p.text(language)} for p in remaining],
        }
        try:
            result = await asyncio.wait_for(
                self._ai.run(
                    load("conductor.select_probe.v1"),
                    payload,
                    locale=language,
                    org_id=self._org,
                    timeout=self._timeout,
                ),
                timeout=self._timeout + 0.05,
            )
            out = result.output
            action = out.get("action")
            probe_id = out.get("probe_id")
            elapsed = (time.perf_counter() - start) * 1000
            if action == "next":
                return Choice("next", None, "model", elapsed)
            chosen = next((p for p in remaining if p.id == probe_id), None)
            if action == "probe" and chosen is not None:  # a probe off the list is never asked
                return Choice("probe", chosen, "model", elapsed)
            log.warning("probe_outside_list", probe_id=probe_id)
        except (AiUnavailable, TimeoutError, KeyError, ValueError) as exc:
            log.info("probe_model_unavailable", error=type(exc).__name__)
        if self._fallback is not None:
            return await self._fallback.choose(
                question=question,
                competency=competency,
                answer=answer,
                probes=probes,
                used=used,
                language=language,
            )
        return Choice(
            "next", None, "none", (time.perf_counter() - start) * 1000
        )  # spec: error or delay → next question


def build_selector(
    mode: str, ai: CoreAi | None, *, timeout_ms: int, org_id: str | None = None
) -> Selector:
    """``auto``: the model with the rules behind it; ``model``: the model, else the next question
    (the spec's strict reading); ``rules``: never calls a model."""
    rules = RuleSelector()
    if mode == "rules" or ai is None:
        return rules
    return ModelSelector(
        ai, timeout_ms=timeout_ms, fallback=rules if mode == "auto" else None, org_id=org_id
    )
