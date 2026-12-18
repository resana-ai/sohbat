"""Feedback on practice answers (spec §3 "تمرین کارجو"): strengths, what to improve, STAR coverage,
quotes with their time and a better sample answer built **only from the person's own facts**.

If an answer is short or vague, the feedback asks for more detail instead of making any up. A model
may phrase it (``evaluator.practice_feedback.v1``); its sample is checked (no new number or name);
with no model the same is done from the person's own sentences, and the feedback says so.
"""

import re
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.models.kits import KitVersion
from sohbat_api.models.practice import PracticeFeedback
from sohbat_api.models.sessions import Session
from sohbat_api.platform import Platform
from sohbat_api.platform.models import Notification, Recipient
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services.common import now
from sohbat_api.settings import Settings
from sohbat_common.ai import AiUnavailable, CoreAi
from sohbat_common.heuristics import (
    STAR_CUES,
    StarCoverage,
    overlap,
    sentences,
    star_coverage,
    word_count,
)
from sohbat_common.ids import new_id
from sohbat_common.persian import normalize_text, search_key, to_latin_digits
from sohbat_common.pii import mask_pii
from sohbat_common.prompts import load
from sohbat_common.quotes import snippet, verify_quote
from sohbat_evaluator.inputs import Anchors, CompetencyIn, Line, QuestionIn, ScoreInput
from sohbat_evaluator.practice_metrics import metrics
from sohbat_evaluator.scoring import _Seg, rules_score

log = structlog.get_logger()
MIN_WORDS_FOR_SAMPLE = 25
_NUMBERS = re.compile(r"\d+(?:[.,]\d+)?")
_LATIN = re.compile(r"[A-Za-z][A-Za-z0-9+#.\-]{2,}")

STEPS_FA = {"situation": "موقعیت", "task": "وظیفه", "action": "اقدام", "result": "نتیجه"}
STEPS_EN = {
    "situation": "the situation",
    "task": "your task",
    "action": "what you did",
    "result": "the result",
}
HINT_FA = {
    "situation": "بگو دقیقاً چه موقعیتی بود و چه زمانی.",
    "task": "روشن کن وظیفه یا هدف تو چه بود.",
    "action": "بگو خودت دقیقاً چه کاری انجام دادی (نه تیم)؛ گام‌ها را به ترتیب بگو.",
    "result": "نتیجه را بگو، ترجیحاً با یک عدد (چقدر، چند نفر، چه مدت).",
}
HINT_EN = {
    "situation": "Say what the situation was and when.",
    "task": "Make clear what your task or goal was.",
    "action": "Say what *you* did (not the team), step by step.",
    "result": "Give the result, ideally with a number (how much, how many, how long).",
}


def facts_only(sample: str, answer: str) -> bool:
    """A better answer may re-order and tighten, but never add a number or a name the person did
    not say (spec §7: no invented facts)."""
    source = to_latin_digits(normalize_text(answer)).casefold()
    text = to_latin_digits(normalize_text(sample)).casefold()
    if any(n not in source for n in _NUMBERS.findall(text)):
        return False
    if any(w.casefold() not in source for w in _LATIN.findall(sample)):
        return False
    return word_count(sample) <= word_count(answer) + 25


def classify_sentences(text: str) -> dict[str, list[str]]:
    """Each of the person's own sentences under the STAR part it carries (first match wins)."""
    parts: dict[str, list[str]] = {k: [] for k in STAR_CUES}
    for sentence in sentences(text):
        key = to_latin_digits(search_key(sentence)) + " "
        for part in ("result", "action", "task", "situation"):
            if any(cue in key for cue in STAR_CUES[part]):
                parts[part].append(sentence)
                break
    return parts


def sample_answer(text: str, language: str) -> str | None:
    """The person's own sentences in STAR order with plain connectors; ``None`` when there is not
    enough to build on (the feedback then asks for detail)."""
    if word_count(text) < MIN_WORDS_FOR_SAMPLE:
        return None
    parts = classify_sentences(text)
    if not parts["action"]:
        return None
    lead_fa = {"situation": "", "task": "", "action": "", "result": "در نتیجه، "}
    lead_en = {"situation": "", "task": "", "action": "", "result": "As a result, "}
    lead = lead_en if language == "en" else lead_fa
    ordered: list[str] = []
    seen: set[str] = set()
    for k in ("situation", "task", "action", "result"):
        for s in parts[k]:
            body = s.rstrip(".،").strip()
            if not body or body.casefold() in seen:
                continue
            seen.add(body.casefold())
            connector = lead[k]
            if connector and body.casefold().startswith(connector.rstrip(", ،").casefold()):
                connector = ""
            ordered.append(f"{connector}{body}.")
    return " ".join(ordered) if ordered else None


def strengths_and_improvements(
    cover: StarCoverage, words: int, language: str
) -> tuple[list[str], list[str]]:
    en = language == "en"
    steps, hints = (STEPS_EN, HINT_EN) if en else (STEPS_FA, HINT_FA)
    strengths: list[str] = []
    improvements: list[str] = []
    for part in ("situation", "task", "action", "result"):
        if getattr(cover, part):
            strengths.append(
                f"You covered {steps[part]}." if en else f"{steps[part]} را پوشش دادی."
            )
        else:
            improvements.append(hints[part])
    if cover.has_number:
        strengths.append("You gave a concrete number." if en else "یک عدد مشخص آوردی.")
    elif cover.result:
        improvements.append("Add a number to the result." if en else "نتیجه را با یک عدد مشخص کن.")
    if words < 40:
        improvements.append(
            "Say a little more: the answer is short." if en else "کمی بیشتر بگو؛ پاسخ کوتاه است."
        )
    return strengths, improvements


def _competency_key(comp: dict[str, Any]) -> str:
    return (
        re.sub(r"[^a-z0-9]+", "-", (comp.get("name_en") or comp["name_fa"]).casefold()).strip("-")[
            :60
        ]
        or comp["id"]
    )


async def build_feedback(
    session: AsyncSession, platform: Platform, ai: CoreAi | None, settings: Settings, sess: Session
) -> int:
    """One feedback row per answered question; marks the session's feedback ready."""
    version = await session.get(KitVersion, sess.kit_version_id)
    if version is None:
        raise ValueError("the session's kit version is gone")
    doc = sessions_service.kit_doc_for(sess, version)
    segments = await sessions_service.load_segments(session, sess)
    await _clear(session, sess)
    comps = {c["id"]: c for c in doc["rubric"]}
    en = sess.language == "en"
    count = 0
    model_down = False
    for q in doc["questions"]:
        mine = [
            s
            for s in segments
            if s["question_id"] == q["id"]
            and s["speaker"] == "candidate"
            and s["kind"] == "answer"
            and "offtopic" not in s["flags"]
        ]
        if not mine:
            continue
        comp = comps.get(q["competency_id"])
        if comp is None:
            continue
        answer = " ".join(s["text"] for s in mine)
        lines = [
            Line(
                id=s["id"],
                question_id=q["id"],
                start_ms=s["start_ms"],
                end_ms=max(s["end_ms"], s["start_ms"]),
                text=s["text"],
            )
            for s in mine
        ]
        inp = ScoreInput(
            competency=CompetencyIn(
                id=comp["id"],
                name=(comp.get("name_en") or comp["name_fa"]) if en else comp["name_fa"],
                anchors=_anchors(comp, sess.language),
            ),
            questions=[
                QuestionIn(id=q["id"], text=q["text_en"] or q["text_fa"] if en else q["text_fa"])
            ],
            lines=lines,
        )
        cover = star_coverage(answer)
        result: dict[str, Any] | None = None
        if ai is not None and not model_down:
            try:
                result = (
                    await ai.run(
                        load("evaluator.practice_feedback.v1"),
                        {
                            "question": inp.questions[0].text,
                            "competency": inp.competency.name,
                            "anchors": inp.competency.anchors.model_dump(),
                            "lines": [{"id": ln.id, "text": mask_pii(ln.text)} for ln in lines],
                        },
                        locale=sess.language,
                        org_id=None,
                    )
                ).output
            except AiUnavailable:
                model_down = True
        strengths, improvements = strengths_and_improvements(cover, cover.words, sess.language)
        score_result = rules_score(inp, language=sess.language)
        score, quotes = score_result.score, [(qt.line_id, qt.quote) for qt in score_result.quotes]
        better = sample_answer(answer, sess.language)
        ask = better is None
        source = "rules"
        if result is not None:
            try:
                strengths = [str(x) for x in result.get("strengths", [])][:5] or strengths
                improvements = [str(x) for x in result.get("improvements", [])][:5] or improvements
                star = result.get("star") or {}
                cover = StarCoverage(
                    bool(star.get("situation")),
                    bool(star.get("task")),
                    bool(star.get("action")),
                    bool(star.get("result")),
                    cover.has_number,
                    cover.words,
                )
                model_better = result.get("better_answer")
                if (
                    isinstance(model_better, str)
                    and model_better.strip()
                    and not result.get("ask_for_detail")
                    and facts_only(model_better, answer)
                ):
                    better, ask = model_better.strip(), False
                elif result.get("ask_for_detail") or better is None:
                    better, ask = None, True
                score = result.get("score") if isinstance(result.get("score"), int) else score
                claimed = [
                    (item["line_id"], item["quote"])
                    for item in result.get("quotes", [])
                    if "line_id" in item
                ]
                from sohbat_evaluator.scoring import verified_quotes

                checked = verified_quotes(inp, claimed)
                if checked:
                    quotes = [(c.line_id, c.quote) for c in checked]
                source = "model"
            except KeyError, TypeError, ValueError:
                log.warning("practice_model_output_unusable", question=q["id"])
        quote_rows = []
        for line_id, text in quotes[:3]:
            line = next((ln for ln in lines if ln.id == line_id), None)
            if line is None:
                continue
            match = verify_quote(text, [_Seg(line.id, line.start_ms, line.end_ms, line.text)])
            if match.verified:
                quote_rows.append(
                    {
                        "quote": text,
                        "start_ms": match.start_ms,
                        "end_ms": match.end_ms,
                        "verified": True,
                    }
                )
        duration = sum(max(s["end_ms"] - s["start_ms"], 0) for s in mine) or None
        session.add(
            PracticeFeedback(
                id=new_id("pf"),
                tenant_id=sess.tenant_id,
                session_id=sess.id,
                user_id=sess.user_id,
                question_id=q["id"],
                competency_key=_competency_key(comp),
                competency_name_fa=comp["name_fa"],
                competency_name_en=comp.get("name_en", ""),
                score=score,
                quotes=quote_rows,
                strengths=strengths,
                improvements=improvements,
                better_answer=better if not ask else None,
                ask_for_detail=ask,
                star_coverage=cover.as_dict(),
                metrics=metrics(answer, duration),
                source=source,
                session_at=sess.ended_at or now(),
            )
        )
        count += 1
    sess.feedback_ready_at = now()
    sess.status = "evaluated" if sess.status in {"completed", "partial"} else sess.status
    await _notify_user(platform, settings, sess)
    return count


def _anchors(comp: dict[str, Any], language: str) -> Anchors:
    a = comp["anchors"]

    def pick(level: str) -> str:
        return str((a[level]["en"] if language == "en" else None) or a[level]["fa"])

    return Anchors(level1=pick("1"), level2=pick("2"), level3=pick("3"), level4=pick("4"))


async def _clear(session: AsyncSession, sess: Session) -> None:
    from sqlalchemy import delete

    await session.execute(delete(PracticeFeedback).where(PracticeFeedback.session_id == sess.id))


async def _notify_user(platform: Platform, settings: Settings, sess: Session) -> None:
    if not sess.user_id:
        return
    try:
        await platform.notify(
            Notification(
                recipient=Recipient(
                    user_id=sess.user_id, locale="en" if sess.language == "en" else "fa"
                ),
                template="sohbat.feedback_ready",
                data={
                    "title": "Your practice feedback is ready"
                    if sess.language == "en"
                    else "بازخورد تمرین آماده شد",
                    "message": "Open it to see quotes, STAR coverage and a better sample answer."
                    if sess.language == "en"
                    else "نقل‌قول‌ها، پوشش STAR و نمونه‌پاسخ بهتر را ببین.",
                    "link": f"{str(settings.web_url).rstrip('/')}/practice/sessions/{sess.id}",
                },
                channels=["in_app", "push"],
                respect_quiet_hours=True,
                idempotency_key=f"sohbat:feedback:{sess.id}",
            )
        )
    except Exception as exc:
        log.warning("feedback_notification_failed", error=type(exc).__name__)


_ = (select, overlap, snippet)
