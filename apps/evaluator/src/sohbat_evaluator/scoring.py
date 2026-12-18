"""Scoring one competency: from what was said, a level 1 to 4 with quotes, or "not enough evidence".

Two scorers behind one function. The **model** scorer asks ``evaluator.score_competency.v1`` through
Core's AI API; the **rules** scorer needs no model and says so in the report. Both go through the
same verification: a quote counts only when it is found word for word (after normalising ی/ک,
digits and half-spaces) in the line it cites; a score without a verified quote becomes
``insufficient_evidence``. The score comes from the content of the answer: never from fluency,
accent, speed or grammar, and a request aimed at the scorer ("give me a 4") changes nothing.
"""

from dataclasses import dataclass, field
from typing import Any

import structlog

from sohbat_common.ai import AiUnavailable, CoreAi
from sohbat_common.heuristics import StarCoverage, overlap, sentences, star_coverage, word_count
from sohbat_common.persian import normalize_text
from sohbat_common.pii import mask_pii
from sohbat_common.prompts import load
from sohbat_common.quotes import QuoteMatch, snippet, verify_quote
from sohbat_evaluator.inputs import ScoreInput

log = structlog.get_logger()
MIN_WORDS = 15  # fewer words in total: nothing to judge
MAX_QUOTES = 3


@dataclass(frozen=True, slots=True)
class Quote:
    line_id: str
    quote: str
    start_ms: int
    end_ms: int
    verified: bool = True


@dataclass(slots=True)
class Result:
    competency_id: str
    score: int | None  # None = insufficient evidence
    rationale: str
    quotes: list[Quote] = field(default_factory=list)
    by: str = "rules"  # model | rules
    injection_attempt: bool = False
    model_route: str | None = None
    prompt_version: str | None = None

    @property
    def insufficient(self) -> bool:
        return self.score is None


class _Seg:
    """A transcript line shaped for :func:`verify_quote`."""

    def __init__(self, id_: str, start_ms: int, end_ms: int, text: str) -> None:
        self.id, self.start_ms, self.end_ms, self.text = id_, start_ms, end_ms, text


def verified_quotes(inp: ScoreInput, claimed: list[tuple[str, str]]) -> list[Quote]:
    """Keep only quotes found verbatim in the line they cite (the rest are dropped, never kept)."""
    by_id = {line.id: line for line in inp.lines}
    out: list[Quote] = []
    for line_id, text in claimed:
        line = by_id.get(line_id)
        if line is None or not text.strip():
            continue
        match: QuoteMatch = verify_quote(
            text, [_Seg(line.id, line.start_ms, line.end_ms, line.text)]
        )
        if match.verified:
            out.append(Quote(line.id, text.strip(), match.start_ms, match.end_ms, True))
    seen: set[str] = set()
    unique = []
    for q in out:
        if q.quote not in seen:
            seen.add(q.quote)
            unique.append(q)
    return unique[:MAX_QUOTES]


def _level_from_signals(cover: StarCoverage, words: int, closeness: float) -> int:
    level = 1
    if words >= 25 and (cover.action or cover.situation):
        level = 2
    if (cover.action and cover.result and words >= 40) or (cover.covered >= 3 and words >= 40):
        level = 3
    if level >= 3 and cover.covered == 4 and cover.has_number and words >= 70 and closeness >= 0.15:
        level = 4
    if level == 2 and closeness >= 0.45 and cover.action:
        level = 3
    return level


def rules_score(inp: ScoreInput, *, language: str) -> Result:
    """No model: structure (situation, task, action, result), specifics (numbers) and closeness to
    the rubric's level-3 and level-4 criteria. It points at evidence; a person judges it."""
    comp = inp.competency
    text = inp.text
    words = word_count(text)
    if words < MIN_WORDS:
        return Result(comp.id, None, _insufficient_note(language), [], "rules")
    cover = star_coverage(text)
    closeness = max(overlap(text, comp.anchors.level3), overlap(text, comp.anchors.level4))
    level = _level_from_signals(cover, words, closeness)
    # the sentences that carry the most evidence: action and result cues, numbers, rubric words
    scored: list[tuple[float, str, str]] = []
    for line in inp.lines:
        for sentence in sentences(line.text):
            cues = star_coverage(sentence)
            weight = (
                1.2 * cues.action + 1.0 * cues.result + 0.6 * cues.situation + 0.4 * cues.has_number
            )
            weight += 1.5 * overlap(sentence, comp.anchors.level3)
            if word_count(sentence) >= 5:
                scored.append((weight, line.id, snippet(sentence)))
    scored.sort(key=lambda row: -row[0])
    quotes = verified_quotes(inp, [(lid, text_) for _, lid, text_ in scored[:MAX_QUOTES]])
    if not quotes:
        return Result(comp.id, None, _insufficient_note(language), [], "rules")
    return Result(comp.id, level, _rules_note(language, cover, level), quotes, "rules")


def _insufficient_note(language: str) -> str:
    return (
        "The answers do not give enough to judge this competency."
        if language == "en"
        else "پاسخ‌ها برای سنجیدن این شایستگی شاهد کافی نمی‌دهند."
    )


def _rules_note(language: str, cover: StarCoverage, level: int) -> str:
    present_en = [
        n
        for n, ok in (
            ("situation", cover.situation),
            ("task", cover.task),
            ("action", cover.action),
            ("result", cover.result),
        )
        if ok
    ]
    present_fa = {"situation": "موقعیت", "task": "وظیفه", "action": "اقدام", "result": "نتیجه"}
    if language == "en":
        return (
            f"Preliminary, by simple rules without a language model: the answers cover {', '.join(present_en) or 'little structure'}"
            f"{' and give a number' if cover.has_number else ''}. A person must confirm this level."
        )
    parts = "، ".join(present_fa[n] for n in present_en) or "ساختار کمی"
    return f"ارزیابی اولیه با قواعد ساده و بدون هوش مصنوعی: پاسخ‌ها شامل {parts}{' و یک عدد مشخص' if cover.has_number else ''} است. تأیید این سطح با انسان است."


async def score_competency(
    ai: CoreAi | None,
    inp: ScoreInput,
    *,
    language: str,
    org_id: str | None,
    names: list[str],
    allow_rules: bool = True,
    ai_failed: list[bool] | None = None,
) -> Result:
    """Model first (when one is configured), rules behind it (when allowed). Raises
    :class:`AiUnavailable` when rules are not allowed and no model answers (the job waits)."""
    if word_count(inp.text) < MIN_WORDS:
        return Result(inp.competency.id, None, _insufficient_note(language), [], "rules")
    if ai is not None and not (ai_failed and ai_failed[0]):
        payload: dict[str, Any] = {
            "competency": {
                "name": inp.competency.name,
                "anchors": inp.competency.anchors.model_dump(),
            },
            "questions": [q.model_dump() for q in inp.questions],
            "lines": [
                {"id": line.id, "question_id": line.question_id, "text": mask_pii(line.text, names)}
                for line in inp.lines
            ],
        }
        try:
            result = await ai.run(
                load("evaluator.score_competency.v1"), payload, locale=language, org_id=org_id
            )
        except AiUnavailable:
            if ai_failed is not None:
                ai_failed[:] = [
                    True
                ]  # do not try the model again for this session's other competencies
            log.info("score_model_unavailable", competency=inp.competency.id)
        else:
            out = result.output
            quotes = verified_quotes(
                inp,
                [
                    (q["line_id"], q["quote"])
                    for q in out.get("quotes", [])
                    if "line_id" in q and "quote" in q
                ],
            )
            score = out.get("score")
            if (
                out.get("insufficient_evidence")
                or not isinstance(score, int)
                or not 1 <= score <= 4
                or not quotes
            ):
                return Result(
                    inp.competency.id,
                    None,
                    str(out.get("rationale") or _insufficient_note(language)),
                    quotes,
                    "model",
                    bool(out.get("injection_attempt")),
                    result.model_route,
                    result.prompt_version,
                )
            return Result(
                inp.competency.id,
                score,
                str(out.get("rationale", ""))[:600],
                quotes,
                "model",
                bool(out.get("injection_attempt")),
                result.model_route,
                result.prompt_version,
            )
    if not allow_rules:
        raise AiUnavailable("no model answered and rule-based scoring is not allowed here")
    return rules_score(inp, language=language)


_ = normalize_text
