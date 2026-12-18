"""Building an evidence-based report for an interview session (spec §7).

For every competency of the locked kit version: the candidate's answers to its questions go to the
scorer (text only, personal data masked); what comes back is verified against the transcript;
what cannot be verified is dropped; a competency without verified evidence is
``insufficient_evidence``. The report never has an overall score or a recommendation, always says
``needs_human_review`` and says whether a model or simple rules produced it.
"""

from typing import Any

import structlog
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api import clock
from sohbat_api.models.interviews import Interview, Invitation
from sohbat_api.models.kits import KitVersion
from sohbat_api.models.reports import CompetencyScore, Evidence, Report
from sohbat_api.models.sessions import Session
from sohbat_api.platform import Platform
from sohbat_api.platform.models import Notification, Recipient
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services.common import dec
from sohbat_api.services.events import publish
from sohbat_api.settings import Settings
from sohbat_common.ai import AiUnavailable, CoreAi
from sohbat_common.ids import new_id
from sohbat_evaluator.inputs import Anchors, CompetencyIn, Line, QuestionIn, ScoreInput
from sohbat_evaluator.scoring import Result, score_competency

log = structlog.get_logger()
EXCLUDED_FLAGS = {"offtopic", "skipped"}


def lines_by_competency(
    doc: dict[str, Any], segments: list[dict[str, Any]]
) -> tuple[dict[str, list[Line]], dict[str, list[QuestionIn]]]:
    """The candidate's answer lines grouped by the competency of the question they answer."""
    q_comp = {q["id"]: q["competency_id"] for q in doc["questions"]}
    questions: dict[str, list[QuestionIn]] = {}
    for q in doc["questions"]:
        questions.setdefault(q["competency_id"], []).append(
            QuestionIn(id=q["id"], text=q["text_en"] or q["text_fa"])
        )
    lines: dict[str, list[Line]] = {}
    for s in segments:
        if s["speaker"] != "candidate" or s["kind"] != "answer" or s["question_id"] not in q_comp:
            continue
        if EXCLUDED_FLAGS & set(s["flags"]):
            continue
        lines.setdefault(q_comp[s["question_id"]], []).append(
            Line(
                id=s["id"],
                question_id=s["question_id"],
                start_ms=s["start_ms"],
                end_ms=max(s["end_ms"], s["start_ms"]),
                text=s["text"],
            )
        )
    return lines, questions


def competency_input(
    comp: dict[str, Any], questions: list[QuestionIn], lines: list[Line], language: str
) -> ScoreInput:
    a = comp["anchors"]

    def pick(level: str) -> str:
        return str((a[level]["en"] if language == "en" else None) or a[level]["fa"])

    return ScoreInput(
        competency=CompetencyIn(
            id=comp["id"],
            name=comp.get("name_en") or comp["name_fa"] if language == "en" else comp["name_fa"],
            anchors=Anchors(level1=pick("1"), level2=pick("2"), level3=pick("3"), level4=pick("4")),
        ),
        questions=questions,
        lines=lines,
    )


def asr_quality(segments: list[dict[str, Any]]) -> dict[str, Any]:
    spoken = [s for s in segments if s["speaker"] == "candidate" and s["kind"] == "answer"]
    low = [s for s in spoken if "low_confidence" in s["flags"]]
    confident = [s["asr_confidence"] for s in spoken if s["asr_confidence"] is not None]
    return {
        "segments": len(spoken),
        "low_confidence": len(low),
        "low_confidence_ids": [s["id"] for s in low][:50],
        "mean_confidence": round(sum(confident) / len(confident), 3) if confident else None,
        "sources": sorted({s["source"] for s in spoken}),
    }


async def build_report(
    session: AsyncSession,
    platform: Platform,
    ai: CoreAi | None,
    settings: Settings,
    sess: Session,
    *,
    only_competency: str | None = None,
) -> Report:
    """Create (or re-create) the report of a finished session. With ``only_competency`` the other
    competencies keep their verified evidence and only that one is scored again (a transcript
    correction); the previous report is superseded."""
    version = await session.get(KitVersion, sess.kit_version_id)
    if version is None:
        raise ValueError("the session's kit version is gone")
    doc = sessions_service.kit_doc_for(sess, version)
    segments = await sessions_service.load_segments(session, sess)
    lines, questions = lines_by_competency(doc, segments)
    names = await _candidate_names(session, sess)
    previous = await session.scalar(
        select(Report)
        .where(Report.session_id == sess.id, Report.status != "superseded")
        .order_by(Report.revision.desc())
        .limit(1)
    )
    revision = (previous.revision + 1) if previous else 0
    carried: dict[str, tuple[CompetencyScore, list[Evidence]]] = {}
    if previous is not None and only_competency:
        for s in (
            await session.scalars(
                select(CompetencyScore).where(CompetencyScore.report_id == previous.id)
            )
        ).all():
            ev = list(
                (
                    await session.scalars(
                        select(Evidence).where(
                            Evidence.report_id == previous.id,
                            Evidence.competency_id == s.competency_id,
                        )
                    )
                ).all()
            )
            carried[s.competency_id] = (s, ev)
    ai_failed: list[bool] = [False]
    results: dict[str, Result] = {}
    org_id = sess.tenant_id
    for comp in doc["rubric"]:
        cid = comp["id"]
        if cid in carried and cid != only_competency:
            continue
        inp = competency_input(comp, questions.get(cid, []), lines.get(cid, []), sess.language)
        results[cid] = await score_competency(
            ai,
            inp,
            language=sess.language,
            org_id=org_id,
            names=names,
            allow_rules=settings.evaluator_fallback == "rules",
            ai_failed=ai_failed,
        )
    used_model = any(r.by == "model" for r in results.values())
    flags = sorted(
        {"injection_attempt"}
        if any(r.injection_attempt for r in results.values())
        or any("injection_suspect" in s["flags"] for s in segments)
        else set()
    )
    quality = asr_quality(segments)
    if quality["segments"] and quality["low_confidence"] / quality["segments"] > 0.2:
        flags.append("asr_low_quality")
    route = next((r.model_route for r in results.values() if r.model_route), None)
    prompt_version = next((r.prompt_version for r in results.values() if r.prompt_version), None)
    if previous is not None:
        previous.status = "superseded"
    report = Report(
        id=new_id("rep"),
        tenant_id=sess.tenant_id,
        session_id=sess.id,
        interview_id=sess.interview_id,
        rubric_version=f"{version.content_hash[:19]}.r{revision}",
        status="draft",
        needs_human_review=True,
        prompt_version=prompt_version,
        model_route=route or "rules",
        scoring_mode="model" if used_model else "rules",
        flags=flags,
        asr_quality=quality,
        revision=revision,
        summary="",
    )
    session.add(report)
    await session.flush()
    scored = insufficient = 0
    for comp in doc["rubric"]:
        cid = comp["id"]
        if cid in results:
            r = results[cid]
            session.add(
                CompetencyScore(
                    id=new_id("cs"),
                    tenant_id=sess.tenant_id,
                    report_id=report.id,
                    competency_id=cid,
                    score=r.score,
                    insufficient_evidence=r.insufficient,
                    rationale=r.rationale,
                )
            )
            for q in r.quotes:
                session.add(
                    Evidence(
                        id=new_id("evd"),
                        tenant_id=sess.tenant_id,
                        report_id=report.id,
                        competency_id=cid,
                        segment_id=q.line_id,
                        quote=q.quote,
                        start_ms=q.start_ms,
                        end_ms=q.end_ms,
                        verified=q.verified,
                    )
                )
            insufficient += r.insufficient
            scored += not r.insufficient
        elif cid in carried:
            old, evidence = carried[cid]
            session.add(
                CompetencyScore(
                    id=new_id("cs"),
                    tenant_id=sess.tenant_id,
                    report_id=report.id,
                    competency_id=cid,
                    score=old.score,
                    insufficient_evidence=old.insufficient_evidence,
                    rationale=old.rationale,
                )
            )
            for e in evidence:
                session.add(
                    Evidence(
                        id=new_id("evd"),
                        tenant_id=sess.tenant_id,
                        report_id=report.id,
                        competency_id=cid,
                        segment_id=e.segment_id,
                        quote=e.quote,
                        start_ms=e.start_ms,
                        end_ms=e.end_ms,
                        verified=e.verified,
                    )
                )
            insufficient += old.insufficient_evidence
            scored += not old.insufficient_evidence
    report.summary = _summary(sess.language, scored, insufficient, report.scoring_mode, flags)
    report.status = "ready"  # every quote was verified above; the rest were dropped
    sess.status = "evaluated" if sess.status in {"completed", "partial"} else sess.status
    publish(
        session,
        "sohbat.report.ready",
        {
            "report_id": report.id,
            "session_id": sess.id,
            "tenant_id": sess.tenant_id,
            "external_ref": sess.external_ref,
            "rubric_version": report.rubric_version,
            "needs_human_review": True,
            "report_url": f"{str(settings.web_url).rstrip('/')}/org/sessions/{sess.id}",
        },
        tenant_id=sess.tenant_id,
    )
    await _notify_recruiter(session, platform, settings, sess, report)
    await session.execute(
        delete(Evidence).where(Evidence.report_id == report.id, Evidence.verified.is_(False))
    )
    return report


async def _candidate_names(session: AsyncSession, sess: Session) -> list[str]:
    inv = await session.get(Invitation, sess.invitation_id) if sess.invitation_id else None
    if inv is None:
        return []
    name = dec(inv.tenant_id, inv.candidate_name_enc)
    return [part for part in [name, *name.split()] if len(part) >= 2]


def _summary(language: str, scored: int, insufficient: int, mode: str, flags: list[str]) -> str:
    if language == "en":
        text = f"{scored} competencies have evidence; {insufficient} do not have enough. "
        text += (
            "Scores come from a language model and were checked against the transcript."
            if mode == "model"
            else "Scores are preliminary, from simple rules without a language model."
        )
        if "injection_attempt" in flags:
            text += " The candidate tried to influence the scoring; it had no effect, please look at the transcript."
        return text + " A person must review this report; it contains no hiring decision."
    text = f"برای {scored} شایستگی شاهد وجود دارد و {insufficient} شایستگی شاهد کافی ندارد. "
    text += (
        "امتیازها را هوش مصنوعی داده و هر کدام با متن گفت‌وگو مقایسه شده است."
        if mode == "model"
        else "امتیازها اولیه‌اند و با قواعد ساده و بدون مدل زبانی ساخته شده‌اند."
    )
    if "injection_attempt" in flags:
        text += " متقاضی خواسته روی امتیاز اثر بگذارد؛ اثری نداشت، لطفاً متن گفت‌وگو را ببینید."
    return text + " یک انسان باید این گزارش را بررسی کند و هیچ تصمیم استخدامی در آن نیست."


async def _notify_recruiter(
    session: AsyncSession, platform: Platform, settings: Settings, sess: Session, report: Report
) -> None:
    interview = await session.get(Interview, sess.interview_id) if sess.interview_id else None
    if interview is None or not interview.created_by:
        return
    try:
        await platform.notify(
            Notification(
                recipient=Recipient(user_id=interview.created_by),
                template="sohbat.report_ready",
                data={
                    "title": "گزارش مصاحبه آماده شد",
                    "message": f"گزارش یک جلسه‌ی «{interview.title}» آماده‌ی بررسی است.",
                    "link": f"{str(settings.web_url).rstrip('/')}/org/sessions/{sess.id}",
                },
                channels=["in_app"],
                org_id=sess.tenant_id,
                idempotency_key=f"sohbat:report:{report.id}",
            )
        )
    except Exception as exc:  # a notification never fails a report
        log.warning("report_notification_failed", error=type(exc).__name__)


_ = (clock, AiUnavailable)
