"""Test doubles for the conductor: a tiny kit, a scripted probe selector, helpers on actions."""

from typing import Any

from sohbat_common import disclosure
from sohbat_conductor.engine import Config, Inbound, QuestionSpec
from sohbat_conductor.probes import Choice, Probe


def make_question(index: int, probes: int = 3, limit: int = 120) -> QuestionSpec:
    return QuestionSpec(
        id=f"q_{index}",
        competency=f"Competency {index}",
        text_fa=f"سؤال شماره {index}؟",
        text_en=f"Question number {index}?",
        time_limit_sec=limit,
        max_probes=2,
        probes=tuple(
            Probe(
                f"p_{index}{chr(97 + i)}",
                f"پیگیری {index}{chr(97 + i)}",
                f"Follow-up {index}{chr(97 + i)}",
            )
            for i in range(probes)
        ),
    )


def make_config(**overrides: Any) -> Config:
    base: dict[str, Any] = {
        "language": "en",
        "questions": tuple(make_question(i) for i in (1, 2, 3)),
        "disclosure_text": disclosure.compose("en"),
        "about_text": "",
        "accommodations": frozenset(),
    }
    base.update(overrides)
    return Config(**base)


class ScriptedSelector:
    """Always says what the test told it to (a probe by id, or next)."""

    def __init__(self, *picks: str | None) -> None:
        self.picks = list(picks)
        self.calls: list[dict[str, Any]] = []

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
        self.calls.append({"question": question, "answer": answer, "used": list(used)})
        pick = self.picks.pop(0) if self.picks else None
        if pick is None:
            return Choice("next", None, "rules")
        found = next((p for p in probes if p.id == pick), None)
        return Choice("probe", found, "model") if found else Choice("next", None, "model")


def says(actions: list[Any]) -> list[dict[str, Any]]:
    return [a.data for a in actions if a.type == "say"]


def stored(actions: list[Any]) -> list[dict[str, Any]]:
    return [a.data for a in actions if a.type == "store"]


def answer(text: str, ts: int = 1000) -> Inbound:
    return Inbound("answer", text=text, ts=ts)
