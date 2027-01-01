"""Practice for a person: templates, a session from a pasted job ad, quotas, feedback views,
plans and progress. A person's practice lives in their own tenant (their user id)."""

import math
from datetime import date, datetime, timedelta
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.domain import plan as plans
from sohbat_api.domain.kitdoc import KitDoc, snapshot, trim_to_duration
from sohbat_api.domain.kitdraft import draft_from_job_text
from sohbat_api.errors import Problem
from sohbat_api.models.kits import KitVersion, PracticeTemplate
from sohbat_api.models.practice import PracticeFeedback, PracticePlan, UserSettings
from sohbat_api.models.sessions import Session
from sohbat_api.platform import Platform
from sohbat_api.problems import not_found
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services import tokens
from sohbat_api.services.common import month_key, now
from sohbat_api.services.invites import room_link
from sohbat_api.settings import Settings
from sohbat_common.ai import AiUnavailable
from sohbat_common.bus import Bus
from sohbat_common.ids import new_id
from sohbat_common.jalali import TEHRAN
from sohbat_common.pii import mask_pii

log = structlog.get_logger()
FREE_PRACTICES = 3
RETRY_COST = 0.2


def free_duration_cap(limit: int) -> int:
    return 20 if limit <= FREE_PRACTICES else 30


async def user_settings(session: AsyncSession, user_id: str) -> UserSettings:
    # Starts, retries and the UTC month rollover share one per-applicant counter.
    # The first two tabs can both see an absent row, so creation must also be atomic.
    row = await session.get(UserSettings, user_id, with_for_update=True)
    if row is None:
        await session.execute(
            insert(UserSettings)
            .values(id=user_id, tenant_id=user_id, quota_month=month_key())
            .on_conflict_do_nothing(index_elements=[UserSettings.id])
        )
        row = await session.get_one(UserSettings, user_id, with_for_update=True)
    if row.quota_month != month_key():
        row.quota_month = month_key()
        row.practice_quota_used = 0.0
    return row


async def quota_limit(platform: Platform, org_id: str | None) -> int:
    if not org_id:
        return FREE_PRACTICES
    try:
        return (await platform.entitlements(org_id)).limit(
            "practice_sessions", FREE_PRACTICES
        ) or FREE_PRACTICES
    except Problem:
        return FREE_PRACTICES


def remaining(used: float, limit: int) -> int:
    return max(0, limit if limit < 0 else limit - math.ceil(used - 1e-9))


def _charge(row: UserSettings, limit: int, cost: float) -> dict[str, Any]:
    if limit >= 0 and row.practice_quota_used + cost > limit + 1e-9:
        raise Problem(402, "quota-exceeded", "Quota reached", practice_remaining=0)
    row.practice_quota_used = round(row.practice_quota_used + cost, 2)
    return {"practice_remaining": remaining(row.practice_quota_used, limit), "limit": limit}


async def list_templates(
    session: AsyncSession,
    *,
    role: str | None,
    language: str | None,
    type_: str | None,
    duration: int | None,
) -> list[dict[str, Any]]:
    stmt = (
        select(PracticeTemplate)
        .where(PracticeTemplate.status == "published")
        .order_by(PracticeTemplate.role)
    )
    if role:
        stmt = stmt.where(PracticeTemplate.role == role)
    if type_:
        stmt = stmt.where(
            PracticeTemplate.type.in_((type_, "mixed"))
            if type_ != "mixed"
            else PracticeTemplate.type == "mixed"
        )
    rows = (await session.scalars(stmt)).all()
    return [template_view(r) for r in rows if language in (None, "fa", "en")] if True else []


def template_view(t: PracticeTemplate, version: KitVersion | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": t.id,
        "role": t.role,
        "title_fa": t.title_fa,
        "title_en": t.title_en,
        "languages": ["fa", "en"],
        "type": t.type,
        "duration_options": [10, 15, 20, 30],
        "default_duration_min": t.duration_min,
        "summary_fa": t.summary_fa,
        "summary_en": t.summary_en,
        "modes": ["voice", "audio_low", "text", "async"],
    }
    if version is not None:
        out["competencies"] = [
            {"id": c["id"], "name_fa": c["name_fa"], "name_en": c["name_en"]}
            for c in version.rubric_json
        ]
        out["questions"] = len(version.questions_json)
    return out


async def get_template(
    session: AsyncSession, template_id: str
) -> tuple[PracticeTemplate, KitVersion]:
    template = await session.get(PracticeTemplate, template_id)
    if template is None or template.status != "published":
        raise not_found("Template not found")
    version = await session.get(KitVersion, template.kit_version_id)
    if version is None:
        raise not_found("Template not found")
    return template, version


def doc_from_version(version: KitVersion, *, duration_min: int) -> dict[str, Any]:
    """The questions of a session: the locked template, trimmed to the length asked for."""
    questions = list(version.questions_json)
    target = max(4, min(len(questions), duration_min // 3))
    chosen: list[dict[str, Any]] = []
    seen: set[str] = set()
    for q in questions:
        if q["competency_id"] not in seen and len(chosen) < target:
            chosen.append(q)
            seen.add(q["competency_id"])
    for q in questions:
        if q not in chosen and len(chosen) < target:
            chosen.append(q)
    chosen.sort(key=lambda q: questions.index(q))
    used = {q["competency_id"] for q in chosen}
    return {
        "questions": [{**q, "order": i + 1} for i, q in enumerate(chosen)],
        "rubric": [c for c in version.rubric_json if c["id"] in used],
    }


def doc_from_kitdoc(doc: KitDoc) -> dict[str, Any]:
    questions, rubric = snapshot(doc)
    return {"questions": questions, "rubric": rubric}


async def job_import(
    session: AsyncSession,
    platform: Platform,
    bus: Bus,
    *,
    text: str | None,
    file_id: str | None,
    language: str,
    duration_min: int,
    user_id: str,
) -> dict[str, Any]:
    """Questions for a pasted ad, shown (and removable) before the session starts. The ad itself
    is kept only for this preview, under an hour, and never in the database."""
    if file_id:
        parsed = await platform.parse_document(file_id=file_id, kind="job", retain=False)
        text = str(parsed.get("text") or "")
        await platform.delete_file(file_id)
    text = (text or "").strip()
    if len(text) < 40:
        raise Problem(422, "validation-error", "The job text is too short to build questions from")
    masked = mask_pii(text[:8000])
    doc: KitDoc
    source = "rules"
    try:
        result = await platform.ai_run(
            "practice.job_template.v1",
            {"job_text": masked, "count": max(4, duration_min // 3), "type": "mixed"},
            locale=language,
        )
        doc = _doc_from_ai(result.output, language, duration_min)
        source = "model"
    except AiUnavailable, KeyError, ValueError, TypeError:
        doc, _meta = draft_from_job_text(masked, language=language, duration_min=duration_min)
    doc = trim_to_duration(doc, duration_min)
    import_id = new_id("jimp")
    await bus.set_state(
        import_id,
        {
            "user": user_id,
            "doc": doc_from_kitdoc(doc),
            "language": language,
            "duration_min": duration_min,
            "source": source,
        },
    )
    return {
        "id": import_id,
        "source": source,
        "notice": "rules" if source == "rules" else None,
        "language": language,
        "duration_min": duration_min,
        **_preview(doc_from_kitdoc(doc)),
    }


def _preview(doc: dict[str, Any]) -> dict[str, Any]:
    names = {c["id"]: c for c in doc["rubric"]}
    return {
        "competencies": [
            {"id": c["id"], "name_fa": c["name_fa"], "name_en": c["name_en"]} for c in doc["rubric"]
        ],
        "questions": [
            {
                "id": q["id"],
                "text_fa": q["text_fa"],
                "text_en": q["text_en"],
                "type": q["type"],
                "competency": names[q["competency_id"]]["name_en"]
                or names[q["competency_id"]]["name_fa"],
            }
            for q in doc["questions"]
        ],
    }


def _doc_from_ai(output: dict[str, Any], language: str, duration_min: int) -> KitDoc:
    from sohbat_api.domain.kitdoc import (
        Anchor,
        CompetencyDoc,
        ProbeDoc,
        QuestionDoc,
        anchors_for,
        generic_probes,
    )
    from sohbat_api.domain.role_templates import CompDef

    comps: dict[str, CompetencyDoc] = {}
    for c in output["competencies"][:8]:
        cid = new_id("cmp")
        focus = CompDef(c["key"], c["name_fa"], c["name_en"], c["name_fa"], c["name_en"])
        comps[c["key"]] = CompetencyDoc(
            id=cid,
            name_fa=c["name_fa"],
            name_en=c["name_en"],
            anchors=anchors_for(focus, technical=False),
        )
    questions = []
    for q in output["questions"][:12]:
        if q["competency_key"] not in comps:
            continue
        qid = new_id("q")
        probes = [
            ProbeDoc(
                id=new_id("p"),
                text_fa=p.get("text_fa") or p.get("text_en", ""),
                text_en=p.get("text_en", ""),
            )
            for p in (q.get("probes") or [])[:2]
            if p
        ]
        questions.append(
            QuestionDoc(
                id=qid,
                competency_id=comps[q["competency_key"]].id,
                text_fa=q["text_fa"],
                text_en=q["text_en"],
                type=q.get("type", "behavioral")
                if q.get("type") in {"behavioral", "technical", "situational"}
                else "behavioral",
                probes=[*probes, *generic_probes()][:4],
            )
        )
    _ = Anchor
    if len(questions) < 4:
        raise ValueError("model gave too few questions")
    return KitDoc(
        language="en" if language == "en" else "fa",
        duration_min=duration_min,
        competencies=list(comps.values()),
        questions=questions,
    )


async def start_session(
    session: AsyncSession,
    platform: Platform,
    bus: Bus,
    settings: Settings,
    *,
    user_id: str,
    org_id: str | None,
    template_id: str | None,
    job_import_id: str | None,
    removed: list[str],
    language: str,
    mode: str,
    duration_min: int,
) -> dict[str, Any]:
    if bool(template_id) == bool(job_import_id):
        raise Problem(422, "validation-error", "Give a template_id or a job_import_id")
    limit = await quota_limit(platform, org_id)
    if duration_min > free_duration_cap(limit):
        raise Problem(
            402,
            "quota-exceeded",
            "This length needs a Plus plan",
            max_duration_min=free_duration_cap(limit),
        )
    # Read the preview only after acquiring the same lock as other starts.
    # A second tab must see the first tab's consumption of that preview.
    account = await user_settings(session, user_id)
    if template_id:
        _template, version = await get_template(session, template_id)
        doc = doc_from_version(version, duration_min=duration_min)
        kit_version_id = version.id
    else:
        state = await bus.get_state(job_import_id or "")
        if state is None or state.get("user") != user_id:
            raise Problem(404, "not-found", "The job import expired; paste the ad again")
        doc = state["doc"]
        doc = {**doc, "questions": [q for q in doc["questions"] if q["id"] not in set(removed)]}
        if len(doc["questions"]) < 1:
            raise Problem(422, "validation-error", "Keep at least one question")
        used = {q["competency_id"] for q in doc["questions"]}
        doc["rubric"] = [c for c in doc["rubric"] if c["id"] in used]
        language = state.get("language", language)
        general = await session.get(PracticeTemplate, "tpl_general")
        kit_version_id = general.kit_version_id if general else ""
        template_id = None
    quota = _charge(account, limit, 1.0)
    token = tokens.new_link_token("pr")
    sess = Session(
        id=new_id("ses"),
        tenant_id=user_id,
        type="practice",
        kit_version_id=kit_version_id,
        user_id=user_id,
        template_id=template_id,
        language=language,
        mode=mode,
        status="waiting",
        custom_kit=doc,
        room_token_hash=tokens.hash_link(token),
        expires_at=now() + timedelta(days=7),
    )
    session.add(sess)
    await session.flush()
    if job_import_id:
        await bus.drop(job_import_id)
    return {
        "session_id": sess.id,
        "room_url": room_link(settings, token, sess.language),
        "mode": mode,
        "questions": len(doc["questions"]),
        "expires_at": sess.expires_at.isoformat() if sess.expires_at else None,
        "quota": quota,
    }


async def retry_question(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    *,
    orig: Session,
    question_id: str,
    org_id: str | None,
    mode: str | None,
) -> dict[str, Any]:
    """Another try at one question: a short session with only that question; costs a fifth."""
    version = await session.get(KitVersion, orig.kit_version_id)
    source = orig.custom_kit or (
        {"questions": version.questions_json, "rubric": version.rubric_json} if version else None
    )
    question = next(
        (q for q in (source or {}).get("questions", []) if q["id"] == question_id), None
    )
    if source is None or question is None:
        raise not_found("Question not found")
    limit = await quota_limit(platform, org_id)
    quota = _charge(await user_settings(session, orig.tenant_id), limit, RETRY_COST)
    token = tokens.new_link_token("pr")
    doc = {
        "questions": [{**question, "order": 1}],
        "rubric": [c for c in source["rubric"] if c["id"] == question["competency_id"]],
    }
    sess = Session(
        id=new_id("ses"),
        tenant_id=orig.tenant_id,
        type="practice",
        kit_version_id=orig.kit_version_id,
        user_id=orig.user_id,
        template_id=orig.template_id,
        language=orig.language,
        mode=mode or orig.mode,
        status="waiting",
        custom_kit=doc,
        retry_of=orig.id,
        retry_question_id=question_id,
        room_token_hash=tokens.hash_link(token),
        expires_at=now() + timedelta(days=7),
    )
    session.add(sess)
    await session.flush()
    return {
        "session_id": sess.id,
        "room_url": room_link(settings, token, sess.language),
        "mode": sess.mode,
        "questions": 1,
        "quota": quota,
    }


async def feedback_view(session: AsyncSession, sess: Session) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(PracticeFeedback)
            .where(PracticeFeedback.session_id == sess.id)
            .order_by(PracticeFeedback.created_at)
        )
    ).all()
    previous: dict[str, PracticeFeedback] = {}
    if sess.retry_of:
        for r in (
            await session.scalars(
                select(PracticeFeedback).where(PracticeFeedback.session_id == sess.retry_of)
            )
        ).all():
            previous[r.question_id] = r
    kit = await session.get(KitVersion, sess.kit_version_id)
    doc = sessions_service.kit_doc_for(sess, kit) if kit else {"questions": []}
    texts = {q["id"]: q for q in doc.get("questions", [])}
    items = []
    for r in rows:
        q = texts.get(r.question_id, {})
        item = {
            "question_id": r.question_id,
            "question_fa": q.get("text_fa"),
            "question_en": q.get("text_en"),
            "competency": {
                "key": r.competency_key,
                "name_fa": r.competency_name_fa,
                "name_en": r.competency_name_en,
            },
            "score": r.score,
            "quotes": r.quotes,
            "strengths": r.strengths,
            "improvements": r.improvements,
            "better_answer": r.better_answer,
            "ask_for_detail": r.ask_for_detail,
            "star": r.star_coverage,
            "metrics": r.metrics,
            "source": r.source,
        }
        if r.question_id in previous:
            p = previous[r.question_id]
            item["previous"] = {"score": p.score, "quotes": p.quotes, "star": p.star_coverage}
        items.append(item)
    ready = sess.feedback_ready_at is not None
    return {
        "session_id": sess.id,
        "status": "ready"
        if ready
        else ("pending" if sess.status in {"completed", "partial"} else sess.status),
        "ready_at": sess.feedback_ready_at.isoformat() if sess.feedback_ready_at else None,
        "source": rows[0].source if rows else None,
        "items": items,
        "notice": "rules" if rows and all(r.source == "rules" for r in rows) else None,
    }


async def recent_scores(
    session: AsyncSession, user_id: str, *, sessions_back: int = 3
) -> dict[str, list[int]]:
    ids = (
        await session.scalars(
            select(Session.id)
            .where(
                Session.user_id == user_id,
                Session.type == "practice",
                Session.feedback_ready_at.is_not(None),
            )
            .order_by(Session.feedback_ready_at.desc())
            .limit(sessions_back)
        )
    ).all()
    out: dict[str, list[int]] = {}
    if not ids:
        return out
    for r in (
        await session.scalars(select(PracticeFeedback).where(PracticeFeedback.session_id.in_(ids)))
    ).all():
        if r.score is not None:
            out.setdefault(r.competency_key, []).append(r.score)
    return out


async def progress(session: AsyncSession, user_id: str) -> dict[str, Any]:
    practiced_at = func.coalesce(PracticeFeedback.session_at, PracticeFeedback.created_at)
    rows = (
        await session.execute(
            select(
                PracticeFeedback.competency_key,
                PracticeFeedback.competency_name_fa,
                PracticeFeedback.competency_name_en,
                practiced_at,
                PracticeFeedback.score,
            )
            .where(PracticeFeedback.user_id == user_id, PracticeFeedback.score.is_not(None))
            .order_by(practiced_at, PracticeFeedback.id)
        )
    ).all()
    names = {r[0]: (r[1], r[2]) for r in rows}
    data = plans.series(
        [(r[0], r[3].astimezone(TEHRAN).date().isoformat(), int(r[4] or 0)) for r in rows]
    )
    sessions_done = int(
        await session.scalar(
            select(func.count())
            .select_from(Session)
            .where(
                Session.user_id == user_id,
                Session.type == "practice",
                Session.feedback_ready_at.is_not(None),
            )
        )
        or 0
    )
    return {
        "sessions": sessions_done,
        "competencies": [
            {
                "key": k,
                "name_fa": names[k][0],
                "name_en": names[k][1],
                "points": pts,
                "latest": pts[-1]["score"] if pts else None,
                "first": pts[0]["score"] if pts else None,
            }
            for k, pts in sorted(data.items())
        ],
    }


# --- plans ------------------------------------------------------------------------------------
def plan_today() -> date:
    """Use the same calendar day as the reminder job, even after Tehran midnight."""
    return now().astimezone(TEHRAN).date()


def validate_plan_schedule(reminder_time: str | None, weekdays: list[int] | None) -> None:
    if reminder_time is not None and plans.reminder_clock(reminder_time) is None:
        raise Problem(422, "validation-error", "Choose a valid reminder time in HH:MM format")
    if weekdays and not all(0 <= day <= 6 for day in weekdays):
        raise Problem(422, "validation-error", "Choose weekdays from Saturday (0) to Friday (6)")


async def create_plan(
    session: AsyncSession,
    platform: Platform,
    *,
    user_id: str,
    interview_day: date,
    daily_minutes: int,
    free_weekdays: list[int],
    template_id: str | None,
    channel: str | None,
    reminder_time: str,
) -> PracticePlan:
    if not 10 <= daily_minutes <= 60:
        raise Problem(422, "validation-error", "Daily minutes must be between 10 and 60")
    validate_plan_schedule(reminder_time, free_weekdays)
    today = plan_today()
    if interview_day <= today:
        raise Problem(422, "validation-error", "The interview date must be in the future")
    fallback: list[str] = []
    if template_id:
        _, version = await get_template(session, template_id)
        fallback = [c["name_en"] or c["name_fa"] for c in version.rubric_json]
    focus = plans.weakest(
        await recent_scores(session, user_id), fallback or ["communication", "ownership"]
    )
    settings_row = await user_settings(session, user_id)
    plan = PracticePlan(
        id=new_id("plan"),
        tenant_id=user_id,
        user_id=user_id,
        template_id=template_id,
        interview_date=datetime.combine(interview_day, datetime.min.time(), tzinfo=now().tzinfo),
        daily_minutes=daily_minutes,
        free_weekdays=free_weekdays,
        focus_competencies=focus,
        channel=channel or settings_row.plan_reminder_channel or "email",
        reminder_time=reminder_time,
        days=plans.build_schedule(
            today=today,
            interview_day=interview_day,
            daily_minutes=daily_minutes,
            free_weekdays=free_weekdays,
            focus=focus,
        ),
    )
    session.add(plan)
    await session.flush()
    return plan


def plan_view(plan: PracticePlan) -> dict[str, Any]:
    return {
        "id": plan.id,
        "template_id": plan.template_id,
        "interview_date": plan.interview_date.date().isoformat(),
        "daily_minutes": plan.daily_minutes,
        "free_weekdays": plan.free_weekdays,
        "focus_competencies": plan.focus_competencies,
        "channel": plan.channel,
        "reminder_time": plan.reminder_time,
        "status": plan.status,
        "days": plan.days,
        "version": plan.version,
    }
