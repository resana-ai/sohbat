"""Organisation settings, usage and spend, the fairness monitor, and Resana's own operations."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from sohbat_api.access import Access, access
from sohbat_api.concurrency import check_if_match, set_etag
from sohbat_api.deps import BusDep, PlatformDep, SystemDB, TenantDB
from sohbat_api.domain.quiet_hours import validate_quiet_hours
from sohbat_api.errors import STANDARD_ERRORS, Problem, problem_responses
from sohbat_api.idempotency import IdempotentRoute
from sohbat_api.models.kits import PracticeTemplate
from sohbat_api.models.org import EvalRun, OrgSettings
from sohbat_api.models.sessions import Session
from sohbat_api.pagination import Cursor, Limit, paginate
from sohbat_api.problems import not_found
from sohbat_api.security import Principal, require_scope
from sohbat_api.services import fairness, metering
from sohbat_api.services import sessions as sessions_service
from sohbat_api.services.events import audit
from sohbat_api.services.invites import get_interview, org_settings

router = APIRouter(
    tags=["org"], route_class=IdempotentRoute, responses=problem_responses(*STANDARD_ERRORS)
)
Admin = Annotated[Access, Depends(access("sohbat.org:admin", "admin"))]
Ops = Annotated[Principal, Depends(require_scope("sohbat.ops"))]


class SettingsIn(BaseModel):
    recording_retention_days: int = Field(default=90, ge=30, le=180)
    report_retention_days: int = Field(default=365, ge=90, le=730)
    default_language: Literal["fa", "en"] = "fa"
    allowed_modes: list[Literal["voice", "audio_low", "text", "async"]] = Field(
        default_factory=lambda: ["voice", "audio_low", "text", "async"]  # type: ignore[arg-type]
    )
    default_deadline_days: int = Field(default=5, ge=1, le=14)
    disclosure_text: str = Field(
        default="", max_length=1500, description="added after the standard text; never replaces it"
    )
    alt_path_contact: str = Field(default="", max_length=200)
    quiet_hours: dict[str, str] = Field(default_factory=lambda: {"start": "22:00", "end": "08:00"})
    review_reminder_hours: int = Field(default=72, ge=12, le=336)
    monthly_spend_cap: int | None = Field(default=None, ge=0, description="rials; empty = off")
    company_name: str = Field(default="", max_length=200)
    new_report_notice: bool = True

    _validate_quiet_hours = field_validator("quiet_hours")(validate_quiet_hours)


def _settings_view(row: OrgSettings) -> dict[str, Any]:
    return {c: getattr(row, c) for c in SettingsIn.model_fields} | {
        "tenant_id": row.tenant_id,
        "version": row.version,
    }


@router.get("/org/settings", operation_id="get_org_settings")
async def get_org_settings(who: Admin, session: TenantDB, response: Response) -> dict[str, Any]:
    row = await org_settings(session, who.tenant_id)
    set_etag(response, row.version)
    return _settings_view(row)


@router.put("/org/settings", operation_id="put_org_settings")
async def put_org_settings(
    body: SettingsIn,
    who: Admin,
    session: TenantDB,
    response: Response,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    row = await org_settings(session, who.tenant_id)
    check_if_match(if_match, row.version)
    data = body.model_dump()
    if "text" not in data["allowed_modes"]:
        data["allowed_modes"] = [*data["allowed_modes"], "text"]  # the text mode is always open
    changed = [k for k, v in data.items() if getattr(row, k) != v]
    for key, value in data.items():
        setattr(row, key, value)
    row.version += 1
    audit(
        session,
        who.principal,
        tenant_id=who.tenant_id,
        action="org.settings_changed",
        target=who.tenant_id,
        details={
            "fields": changed,
            "retention_changed": "recording_retention_days" in changed
            or "report_retention_days" in changed,
        },
    )
    set_etag(response, row.version)
    return _settings_view(row)


@router.get("/org/usage", operation_id="get_org_usage")
async def usage(
    who: Admin, session: TenantDB, platform: PlatformDep, period: str | None = None
) -> dict[str, Any]:
    return await metering.usage(session, platform, who.tenant_id, period)


@router.get("/org/fairness", operation_id="get_org_fairness")
async def fairness_monitor(interview_id: str, who: Admin, session: TenantDB) -> dict[str, Any]:
    await get_interview(session, interview_id)
    return await fairness.round_analysis(session, interview_id)


# --- Resana's own operations (staff scope) -----------------------------------------------------
class TemplatePatch(BaseModel):
    title_fa: str | None = None
    title_en: str | None = None
    summary_fa: str | None = None
    summary_en: str | None = None
    status: Literal["published", "hidden"] | None = None


@router.get("/ops/practice-templates", operation_id="ops_list_templates")
async def ops_templates(
    _p: Ops, session: SystemDB, limit: Limit = 50, cursor: Cursor = None
) -> dict[str, Any]:
    rows, nxt = await paginate(
        session,
        select(PracticeTemplate),
        created_at=PracticeTemplate.created_at,
        id_=PracticeTemplate.id,
        limit=limit,
        cursor=cursor,
    )
    return {
        "items": [
            {
                "id": t.id,
                "role": t.role,
                "title_fa": t.title_fa,
                "title_en": t.title_en,
                "status": t.status,
                "kit_version_id": t.kit_version_id,
            }
            for t in rows
        ],
        "next_cursor": nxt,
    }


@router.patch("/ops/practice-templates/{template_id}", operation_id="ops_patch_template")
async def ops_patch_template(
    template_id: str, body: TemplatePatch, _p: Ops, session: SystemDB
) -> dict[str, Any]:
    template = await session.get(PracticeTemplate, template_id)
    if template is None:
        raise not_found("Template not found")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(template, key, value)
    return {"id": template.id, "status": template.status}


@router.get("/ops/eval-runs", operation_id="ops_eval_runs")
async def ops_eval_runs(
    _p: Ops, session: SystemDB, prompt: str | None = None, limit: Limit = 50, cursor: Cursor = None
) -> dict[str, Any]:
    stmt = select(EvalRun)
    if prompt:
        stmt = stmt.where(EvalRun.prompt == prompt)
    rows, nxt = await paginate(
        session, stmt, created_at=EvalRun.created_at, id_=EvalRun.id, limit=limit, cursor=cursor
    )
    return {
        "items": [
            {
                "id": r.id,
                "prompt": r.prompt,
                "prompt_version": r.prompt_version,
                "mode": r.mode,
                "cases": r.cases,
                "metrics": r.metrics,
                "thresholds": r.thresholds,
                "passed": r.passed,
                "at": r.created_at.isoformat(),
            }
            for r in rows
        ],
        "next_cursor": nxt,
    }


@router.post("/ops/sessions/{session_id}/void", operation_id="ops_void_session")
async def ops_void(session_id: str, _p: Ops, session: SystemDB, bus: BusDep) -> dict[str, Any]:
    """A technical failure on our side: the session is voided and the candidate may try again free."""
    sess = await session.get(Session, session_id)
    if sess is None:
        raise not_found("Session not found")
    await sessions_service.void(session, sess, reason="ops", bus=bus)
    audit(session, _p, tenant_id=sess.tenant_id, action="session.voided", target=sess.id)
    return {"session_id": sess.id, "status": sess.status}


_ = (get_interview, Problem)
