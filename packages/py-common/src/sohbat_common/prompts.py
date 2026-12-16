"""Versioned prompts (``prompts/sohbat/*.json``) and their golden sets (``prompts/sohbat/evals``).

The files are the source of truth; at startup a service registers each with Core's prompt
registry (``PUT /platform/v1/ai/prompts/<id>``), which keeps versions by content digest.
"""

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

PROMPT_IDS = (
    "conductor.select_probe.v1",
    "evaluator.score_competency.v1",
    "evaluator.practice_feedback.v1",
    "kit.draft_from_jd.v1",
    "kit.lint_fairness.v1",
    "practice.job_template.v1",
    "copilot.scorecard_draft.v1",
    "copilot.summary.v1",
)


@dataclass(frozen=True, slots=True)
class Prompt:
    id: str  # prompts/sohbat/<name>
    title: str
    system: str
    user: str
    output_schema: dict[str, Any]
    params: dict[str, Any]
    thresholds: dict[str, float]

    def registration(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "system": self.system,
            "user": self.user,
            "output_schema": self.output_schema,
            "params": self.params,
        }


def prompts_dir() -> Path:
    env = os.environ.get("SOHBAT_PROMPTS_DIR")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "prompts" / "sohbat"
        if candidate.is_dir():
            return candidate
    return Path("/app/prompts/sohbat")


def missing() -> list[str]:
    """Prompts without a file: production does not start without them (``SOHBAT_PROMPTS_DIR``)."""
    folder = prompts_dir()
    return [name for name in PROMPT_IDS if not (folder / f"{name}.json").is_file()]


@lru_cache
def load(name: str) -> Prompt:
    raw = json.loads((prompts_dir() / f"{name}.json").read_text(encoding="utf-8"))
    return Prompt(
        id=f"prompts/sohbat/{name}",
        title=raw["title"],
        system=raw["system"],
        user=raw["user"],
        output_schema=raw["output_schema"],
        params=raw.get("params", {}),
        thresholds=raw.get("thresholds", {}),
    )


def load_all() -> list[Prompt]:
    return [load(name) for name in PROMPT_IDS if (prompts_dir() / f"{name}.json").exists()]


def golden_set(name: str) -> list[dict[str, Any]]:
    path = prompts_dir() / "evals" / f"{name}.jsonl"
    if not path.exists():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
