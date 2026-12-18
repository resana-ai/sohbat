"""The interview copilot (``sohbat-copilot``, a module of the evaluator): for a human interview it
turns the transcript into a summary and a **draft** scorecard with evidence.

Nothing here records anything: the interviewer edits the draft and submits it themselves. During
the session no score is shown (coverage only); after it, each proposed score carries quotes that
were verified against the transcript, or says there is not enough evidence.
"""

from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.models.kits import KitVersion
from sohbat_api.models.live import LiveSession, ScorecardDraft
from sohbat_api.models.sessions import Session
from sohbat_api.platform import Platform
from sohbat_api.platform.models import Notification, Recipient
from sohbat_api.services import sessions as sessions_service
from sohbat_api.settings import Settings
from sohbat_common.ai import AiUnavailable, CoreAi
from sohbat_common.heuristics import keywords, sentences
from sohbat_common.ids import new_id
from sohbat_common.pii import mask_pii
from sohbat_common.prompts import load
from sohbat_evaluator.inputs import Line, QuestionIn
from sohbat_evaluator.report import competency_input
from sohbat_evaluator.scoring import score_competency

log = structlog.get_logger()


def assign_questions(doc: dict[str, Any], segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Give each candidate piece the question the interviewer was on (the interviewer's words that
    share the question's key words move the pointer)."""
    wanted = [
        (q["id"], keywords(q["text_fa"] + " " + q.get("text_en", ""))) for q in doc["questions"]
    ]
    current: str | None = None
    out: list[dict[str, Any]] = []
    for s in segments:
        if s["speaker"] == "interviewer":
            have = keywords(s["text"], minimum=2)
            best, best_id = 0.0, None
            for qid, words in wanted:
                if words:
                    ratio = len(words & have) / len(words)
                    if ratio > best:
                        best, best_id = ratio, qid
            if best >= 0.35 and best_id:
                current = best_id
        elif s["speaker"] == "candidate" and s["kind"] != "note":
            out.append({**s, "question_id": s["question_id"] or current, "kind": "answer"})
    return out


async def build_scorecard(
    session: AsyncSession, platform: Platform, ai: CoreAi | None, settings: Settings, sess: Session
) -> ScorecardDraft | None:
    live = await session.scalar(select(LiveSession).where(LiveSession.session_id == sess.id))
    version = await session.get(KitVersion, sess.kit_version_id)
    if live is None or version is None:
        return None
    doc = {"questions": version.questions_json, "rubric": version.rubric_json}
    segments = await sessions_service.load_segments(session, sess)
    mapped = assign_questions(doc, segments)
    from sohbat_evaluator.report import lines_by_competency

    lines, questions = lines_by_competency(doc, mapped)
    failed = [False]
    items: list[dict[str, Any]] = []
    used_model = False
    for comp in doc["rubric"]:
        inp = competency_input(
            comp, questions.get(comp["id"], []), lines.get(comp["id"], []), sess.language
        )
        r = await score_competency(
            ai,
            inp,
            language=sess.language,
            org_id=sess.tenant_id,
            names=[],
            allow_rules=True,
            ai_failed=failed,
        )
        used_model = used_model or r.by == "model"
        items.append(
            {
                "competency_id": comp["id"],
                "name_fa": comp["name_fa"],
                "name_en": comp.get("name_en", ""),
                "score": "insufficient_evidence" if r.insufficient else r.score,
                "rationale": r.rationale,
                "evidence": [
                    {
                        "segment_id": q.line_id,
                        "quote": q.quote,
                        "start_ms": q.start_ms,
                        "end_ms": q.end_ms,
                        "verified": q.verified,
                    }
                    for q in r.quotes
                ],
                "edited": False,
            }
        )
    summary = await _summary(ai, segments, mapped, doc, sess.language)
    # A review can be saved while the model is running. Lock only for the
    # final write and preserve any work that the interviewer already saved.
    await session.refresh(live, with_for_update=True)
    card = await session.scalar(
        select(ScorecardDraft).where(ScorecardDraft.live_session_id == live.id)
    )
    if card is None:
        card = ScorecardDraft(id=new_id("sc"), tenant_id=sess.tenant_id, live_session_id=live.id)
        session.add(card)
    if card.status == "submitted" or card.edited_by is not None:
        return card  # the interviewer already recorded theirs; never overwrite it
    card.items, card.summary, card.source = items, summary, "model" if used_model else "rules"
    live.summary = summary
    if live.interviewer_id:
        try:
            await platform.notify(
                Notification(
                    recipient=Recipient(user_id=live.interviewer_id),
                    template="sohbat.scorecard_ready",
                    data={
                        "title": "پیش‌نویس scorecard آماده است",
                        "message": "پیش‌نویس را ببینید، ویرایش و ثبت کنید.",
                        "link": f"{str(settings.web_url).rstrip('/')}/org/live/{live.id}",
                    },
                    channels=["in_app", "email"],
                    org_id=sess.tenant_id,
                    idempotency_key=f"sohbat:scorecard:{live.id}",
                )
            )
        except Exception as exc:
            log.warning("scorecard_notification_failed", error=type(exc).__name__)
    sess.status = "evaluated"
    return card


async def _summary(
    ai: CoreAi | None,
    segments: list[dict[str, Any]],
    mapped: list[dict[str, Any]],
    doc: dict[str, Any],
    language: str,
) -> str:
    if ai is not None:
        try:
            result = await ai.run(
                load("copilot.summary.v1"),
                {
                    "lines": [
                        {"id": s["id"], "speaker": s["speaker"], "text": mask_pii(s["text"])}
                        for s in segments
                        if s["kind"] != "note"
                    ][:400]
                },
                locale=language,
            )
            sections = result.output.get("sections", [])
            if sections:
                return "\n".join(f"{s['title']}: {s['summary']}" for s in sections)
        except AiUnavailable:
            pass
    # without a model: for each question that came up, the candidate's first sentences, word for word
    by_q: dict[str, list[str]] = {}
    for s in mapped:
        if s["question_id"]:
            by_q.setdefault(s["question_id"], []).append(s["text"])
    parts = []
    for q in doc["questions"]:
        said = by_q.get(q["id"])
        if said:
            excerpt = " ".join(sentences(" ".join(said))[:2])
            parts.append(
                f"• {q['text_en'] or q['text_fa'] if language == 'en' else q['text_fa']}\n  {excerpt}"
            )
    head = "Excerpts, not a model's summary:" if language == "en" else "گزیده‌ها (خلاصه‌ی مدل نیست):"
    return head + "\n" + "\n".join(parts) if parts else head


_ = QuestionIn, Line
