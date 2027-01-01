"""Practice for a job seeker: templates, a session from a template or a pasted ad, feedback,
retry, plans and progress (spec §6 "API تمرین")."""

from datetime import date, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from sohbat_api import ratelimit
from sohbat_api.concurrency import check_if_match, set_etag
from sohbat_api.deps import BlobDep, BusDep, PlatformDep, PublicDB, SettingsDep, UserDB
from sohbat_api.errors import STANDARD_ERRORS, Problem, problem_responses
from sohbat_api.idempotency import IdempotentRoute
from sohbat_api.models.practice import PracticePlan, PracticeRating
from sohbat_api.models.sessions import Session
from sohbat_api.pagination import Cursor, Limit, paginate
from sohbat_api.problems import not_found
from sohbat_api.security import Principal, require_scope
from sohbat_api.services import practice as svc
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services.common import now
from sohbat_api.services.events import audit

router = APIRouter(
    prefix="/practice",
    tags=["practice"],
    route_class=IdempotentRoute,
    responses=problem_responses(*STANDARD_ERRORS),
)
PracticeUser = Annotated[Principal, Depends(require_scope("sohbat.practice:write"))]
Mode = Literal["voice", "audio_low", "text", "async"]


class JobImportIn(BaseModel):
    text: str | None = Field(default=None, max_length=20000)
    file_id: str | None = None
    language: Literal["fa", "en"] = "fa"
    duration_min: int = Field(default=15, ge=10, le=30)


class StartIn(BaseModel):
    template_id: str | None = None
    job_import_id: str | None = None
    removed_question_ids: list[str] = Field(default_factory=list)
    language: Literal["fa", "en"] = "fa"
    mode: Mode = "text"
    duration_min: int = Field(default=15, ge=10, le=30)


class RetryIn(BaseModel):
    question_id: str
    mode: Mode | None = None


class RatingIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    reason: str | None = Field(default=None, max_length=400)


class PlanIn(BaseModel):
    interview_date: date
    daily_minutes: int = Field(default=15, ge=10, le=60)
    free_weekdays: list[int] = Field(default_factory=list)
    template_id: str | None = None
    channel: Literal["telegram", "bale", "sms", "email", "push"] | None = None
    reminder_time: str = Field(default="18:00", pattern=r"^\d{2}:\d{2}$")


class PlanPatch(BaseModel):
    interview_date: date | None = None
    daily_minutes: int | None = Field(default=None, ge=10, le=60)
    free_weekdays: list[int] | None = None
    channel: Literal["telegram", "bale", "sms", "email", "push"] | None = None
    reminder_time: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    status: Literal["active", "paused"] | None = None


@router.get("/templates", operation_id="list_practice_templates")
async def list_templates(
    session: PublicDB,
    role: str | None = None,
    language: Literal["fa", "en"] | None = None,
    type: Literal["behavioral", "technical", "mixed"] | None = None,
    duration_min: Annotated[int | None, Query(ge=10, le=30)] = None,
) -> dict[str, Any]:
    items = await svc.list_templates(
        session, role=role, language=language, type_=type, duration=duration_min
    )
    return {"items": items, "next_cursor": None}


@router.get("/templates/{template_id}", operation_id="get_practice_template")
async def get_template(template_id: str, session: PublicDB) -> dict[str, Any]:
    template, version = await svc.get_template(session, template_id)
    return svc.template_view(template, version)


@router.post("/job-imports", status_code=201, operation_id="import_job_ad")
async def job_import(
    body: JobImportIn,
    principal: PracticeUser,
    session: UserDB,
    platform: PlatformDep,
    bus: BusDep,
    request: Request,
) -> dict[str, Any]:
    await ratelimit.check(request, None, "user_write", principal.sub)
    return await svc.job_import(
        session,
        platform,
        bus,
        text=body.text,
        file_id=body.file_id,
        language=body.language,
        duration_min=body.duration_min,
        user_id=principal.sub,
    )


@router.get("/job-imports/{import_id}", operation_id="get_job_import")
async def get_job_import(import_id: str, principal: PracticeUser, bus: BusDep) -> dict[str, Any]:
    """The questions built from a pasted ad, until the practice starts (kept at most two hours)."""
    state = await bus.get_state(import_id)
    if state is None or state.get("user") != principal.sub:
        raise not_found("The job import expired; paste the ad again")
    from sohbat_api.services.practice import _preview

    return {
        "id": import_id,
        "source": state["source"],
        "notice": "rules" if state["source"] == "rules" else None,
        "language": state["language"],
        "duration_min": state["duration_min"],
        **_preview(state["doc"]),
    }


@router.post("/sessions", status_code=201, operation_id="start_practice_session")
async def start(
    body: StartIn,
    principal: PracticeUser,
    session: UserDB,
    platform: PlatformDep,
    bus: BusDep,
    settings: SettingsDep,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    await ratelimit.check(request, response, "practice_start", principal.sub, quota=(10, 3600))
    result = await svc.start_session(
        session,
        platform,
        bus,
        settings,
        user_id=principal.sub,
        org_id=principal.org_id,
        template_id=body.template_id,
        job_import_id=body.job_import_id,
        removed=body.removed_question_ids,
        language=body.language,
        mode=body.mode,
        duration_min=body.duration_min,
    )
    audit(
        session,
        principal,
        tenant_id=principal.sub,
        action="practice.started",
        target=result["session_id"],
    )
    return result


def _session_view(sess: Session) -> dict[str, Any]:
    return {
        "id": sess.id,
        "status": sess.status,
        "language": sess.language,
        "mode": sess.mode,
        "template_id": sess.template_id,
        "created_at": sess.created_at.isoformat(),
        "ended_at": sess.ended_at.isoformat() if sess.ended_at else None,
        "feedback_ready": sess.feedback_ready_at is not None,
        "questions": len((sess.custom_kit or {}).get("questions", [])),
        "retry_of": sess.retry_of,
        "expires_at": sess.expires_at.isoformat() if sess.expires_at else None,
        "keep_audio_until": sess.keep_audio_until.isoformat() if sess.keep_audio_until else None,
    }


async def _own(session: UserDB, session_id: str, principal: Principal) -> Session:
    sess = await session.get(Session, session_id)
    if (
        sess is None
        or sess.user_id != principal.sub
        or sess.type != "practice"
        or sess.deleted_at is not None
    ):
        raise not_found("Practice session not found")
    return sess


@router.get("/sessions", operation_id="list_practice_sessions")
async def list_sessions(
    principal: PracticeUser, session: UserDB, limit: Limit = 20, cursor: Cursor = None
) -> dict[str, Any]:
    stmt = select(Session).where(
        Session.user_id == principal.sub, Session.type == "practice", Session.deleted_at.is_(None)
    )
    rows, nxt = await paginate(
        session, stmt, created_at=Session.created_at, id_=Session.id, limit=limit, cursor=cursor
    )
    return {"items": [_session_view(r) for r in rows], "next_cursor": nxt}


@router.get("/sessions/{session_id}", operation_id="get_practice_session")
async def get_session(session_id: str, principal: PracticeUser, session: UserDB) -> dict[str, Any]:
    return _session_view(await _own(session, session_id, principal))


@router.get("/sessions/{session_id}/feedback", operation_id="get_practice_feedback")
async def get_feedback(session_id: str, principal: PracticeUser, session: UserDB) -> dict[str, Any]:
    return await svc.feedback_view(session, await _own(session, session_id, principal))


@router.post(
    "/sessions/{session_id}/retry", status_code=201, operation_id="retry_practice_question"
)
async def retry(
    session_id: str,
    body: RetryIn,
    principal: PracticeUser,
    session: UserDB,
    platform: PlatformDep,
    settings: SettingsDep,
) -> dict[str, Any]:
    orig = await _own(session, session_id, principal)
    return await svc.retry_question(
        session,
        platform,
        settings,
        orig=orig,
        question_id=body.question_id,
        org_id=principal.org_id,
        mode=body.mode,
    )


@router.post(
    "/sessions/{session_id}/feedback-rating", status_code=204, operation_id="rate_practice_feedback"
)
async def rate(
    session_id: str, body: RatingIn, principal: PracticeUser, session: UserDB
) -> Response:
    sess = await _own(session, session_id, principal)
    row = await session.scalar(
        select(PracticeRating).where(
            PracticeRating.session_id == sess.id, PracticeRating.user_id == principal.sub
        )
    )
    if row is None:
        from sohbat_common.ids import new_id

        session.add(
            PracticeRating(
                id=new_id("prt"),
                tenant_id=principal.sub,
                session_id=sess.id,
                user_id=principal.sub,
                rating=body.rating,
                reason=body.reason,
            )
        )
    else:
        row.rating, row.reason = body.rating, body.reason
    return Response(status_code=204)


@router.post("/sessions/{session_id}/keep-audio", operation_id="keep_practice_audio")
async def keep_audio(
    session_id: str, principal: PracticeUser, session: UserDB, settings: SettingsDep
) -> dict[str, Any]:
    sess = await _own(session, session_id, principal)
    sess.keep_audio_until = now() + timedelta(days=settings.practice_audio_keep_days)
    return {"session_id": sess.id, "keep_audio_until": sess.keep_audio_until.isoformat()}


@router.delete("/sessions/{session_id}", status_code=204, operation_id="delete_practice_session")
async def delete_session(
    session_id: str, principal: PracticeUser, session: UserDB, bus: BusDep, blob: BlobDep
) -> Response:
    sess = await _own(session, session_id, principal)
    await sessions_service.erase(session, sess, bus, blob)
    audit(session, principal, tenant_id=principal.sub, action="practice.deleted", target=sess.id)
    return Response(status_code=204)


@router.post("/plans", status_code=201, operation_id="create_practice_plan")
async def create_plan(
    body: PlanIn,
    principal: PracticeUser,
    session: UserDB,
    platform: PlatformDep,
    response: Response,
) -> dict[str, Any]:
    plan = await svc.create_plan(
        session,
        platform,
        user_id=principal.sub,
        interview_day=body.interview_date,
        daily_minutes=body.daily_minutes,
        free_weekdays=body.free_weekdays,
        template_id=body.template_id,
        channel=body.channel,
        reminder_time=body.reminder_time,
    )
    set_etag(response, plan.version)
    return svc.plan_view(plan)


async def _plan(session: UserDB, plan_id: str, principal: Principal) -> PracticePlan:
    plan = await session.get(PracticePlan, plan_id)
    if plan is None or plan.user_id != principal.sub:
        raise not_found("Plan not found")
    return plan


@router.get("/plans/{plan_id}", operation_id="get_practice_plan")
async def get_plan(
    plan_id: str, principal: PracticeUser, session: UserDB, response: Response
) -> dict[str, Any]:
    plan = await _plan(session, plan_id, principal)
    set_etag(response, plan.version)
    return svc.plan_view(plan)


@router.get("/plans", operation_id="list_practice_plans")
async def list_plans(principal: PracticeUser, session: UserDB) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(PracticePlan)
            .where(PracticePlan.user_id == principal.sub)
            .order_by(PracticePlan.created_at.desc())
        )
    ).all()
    return {"items": [svc.plan_view(p) for p in rows], "next_cursor": None}


@router.patch("/plans/{plan_id}", operation_id="update_practice_plan")
async def patch_plan(
    plan_id: str,
    body: PlanPatch,
    principal: PracticeUser,
    session: UserDB,
    response: Response,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Move the interview date or the reminder hour: the remaining days are laid out again."""
    from sohbat_api.domain import plan as plans

    plan = await _plan(session, plan_id, principal)
    await session.refresh(plan, with_for_update=True)
    check_if_match(if_match, plan.version)
    svc.validate_plan_schedule(body.reminder_time, body.free_weekdays)
    today = svc.plan_today()
    data = body.model_dump(exclude_unset=True)
    if "interview_date" in data:
        if data["interview_date"] is None or data["interview_date"] <= today:
            raise Problem(422, "validation-error", "The interview date must be in the future")
        plan.interview_date = plan.interview_date.replace(
            year=data["interview_date"].year,
            month=data["interview_date"].month,
            day=data["interview_date"].day,
        )
    for key in ("daily_minutes", "free_weekdays", "channel", "reminder_time", "status"):
        if key in data and data[key] is not None:
            setattr(plan, key, data[key])
    if plan.status != "closed":
        plan.days = plans.reflow(
            plan.days,
            today=today,
            interview_day=plan.interview_date.date(),
            daily_minutes=plan.daily_minutes,
            free_weekdays=plan.free_weekdays,
            focus=plan.focus_competencies,
        )
        plan.unanswered_reminders = 0
    plan.version += 1
    set_etag(response, plan.version)
    return svc.plan_view(plan)


@router.delete("/plans/{plan_id}", status_code=204, operation_id="delete_practice_plan")
async def delete_plan(plan_id: str, principal: PracticeUser, session: UserDB) -> Response:
    await session.delete(await _plan(session, plan_id, principal))
    return Response(status_code=204)


@router.get("/progress", operation_id="get_practice_progress")
async def progress(principal: PracticeUser, session: UserDB) -> dict[str, Any]:
    return await svc.progress(session, principal.sub)
