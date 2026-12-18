"""Sohbat's tools (spec §6 "ابزارهای MCP"). Each mirrors REST with the same scope, role and rules,
and returns ids, statuses and short evidence summaries: never a transcript, audio, a contact
detail or a hiring decision.

- ``invite_to_ai_interview`` is ``outward``: an agent outside its autonomy limits gets
  ``pending_approval`` and nothing is sent; the card shows the organisation and role, the
  candidate's name and channel, the deadline, the message and that the interviewer is an AI.
- ``get_interview_report`` always says ``needs_human_review: true``.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from itertools import zip_longest
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.access import Access
from sohbat_api.db import tenant_session
from sohbat_api.domain import messages
from sohbat_api.domain.kitdoc import lint_doc
from sohbat_api.errors import Problem
from sohbat_api.mcp import (
    Authority,
    ToolDeps,
    ToolError,
    arguments_of,
    authorize,
    count_call,
    gate,
)
from sohbat_api.mcp.actions import ACTIONS, HIDDEN, PERSON, WAITING
from sohbat_api.mcp.registry import add_actions
from sohbat_api.models.interviews import Interview, Invitation
from sohbat_api.models.kits import Kit
from sohbat_api.models.sessions import Session
from sohbat_api.security import Principal
from sohbat_api.services import invites, practice, reports
from sohbat_api.services import kits as kit_service
from sohbat_api.services.common import now
from sohbat_api.services.events import audit

# name → (authority, scope); the README "API, MCP and events" table is generated from this.
CATALOG: dict[str, tuple[Authority, str]] = {
    "start_practice": (Authority.WRITE, "sohbat.practice:write"),
    "invite_to_ai_interview": (Authority.OUTWARD, "sohbat.interviews:write"),
    "get_interview_report": (Authority.READ, "sohbat.reports:read"),
    "create_interview_kit": (Authority.WRITE, "sohbat.kits:write"),
    "list_interview_sessions": (Authority.READ, "sohbat.reports:read"),
    "list_interviews": (Authority.READ, "sohbat.interviews:read"),
    "search_records": (Authority.READ, "sohbat.interviews:read"),
}
FIRST = tuple(CATALOG)  # the tools written in this file; the others call a page's route
CATALOG |= {action.name: (action.authority, action.scope) for action in ACTIONS}
# What an agent may hold: never a scope that still waits for the user's yes.
AGENT_SCOPES = {scope for _, scope in CATALOG.values()} - WAITING
LEVEL = {
    "invite_to_ai_interview": "recruiter",
    "get_interview_report": "hiring_manager",
    "create_interview_kit": "recruiter",
    "list_interview_sessions": "hiring_manager",
    "list_interviews": "recruiter",
    "search_records": "recruiter",
}


@asynccontextmanager
async def acting(
    ctx: Context, deps: ToolDeps, tool: str, *, personal: bool = False
) -> AsyncIterator[tuple[Principal, Access | None, AsyncSession]]:
    """Authenticate like REST, rate limit per agent run, open the caller's tenant session; problems
    become tool errors with the RFC 9457 slug."""
    principal, who = await authorize(
        ctx, deps, scope=CATALOG[tool][1], label=LEVEL.get(tool), personal=personal
    )
    try:
        await count_call(deps, principal)
        tenant = principal.sub if personal else (principal.org_id or "")
        async with tenant_session(deps.sessionmaker, tenant) as session:
            yield principal, who, session
            audit(
                session,
                principal,
                tenant_id=tenant,
                action=f"mcp.{tool}",
                target=tool,
                details={"agent": principal.agent, "act": principal.act},
            )
    except Problem as exc:
        raise ToolError(exc.slug, exc.detail or exc.title) from exc


def register(server: MCPServer[Any], tool_deps: ToolDeps) -> None:
    add_actions(server, tool_deps, ACTIONS, HIDDEN, PERSON)
    settings = tool_deps.settings

    @server.tool(
        name="start_practice",
        description=(
            "Create a practice interview for the signed-in person and return the link to its room. "
            "Give a template_id (from the practice templates) or the text of a job ad. The person "
            "does the practice themselves; this only prepares it. Persian or English, in text, "
            "audio or asynchronous mode."
        ),
    )
    async def start_practice(
        ctx: Context,
        template_id: str | None = None,
        job_text: str | None = None,
        language: Literal["fa", "en"] = "fa",
        mode: Literal["voice", "audio_low", "text", "async"] = "text",
        duration_min: int = 15,
    ) -> dict[str, Any]:
        if bool(template_id) == bool(job_text):
            raise ToolError("validation-error", "Give exactly one of template_id and job_text")
        async with acting(ctx, tool_deps, "start_practice", personal=True) as (
            principal,
            _,
            session,
        ):
            job_import_id = None
            if job_text:
                imported = await practice.job_import(
                    session,
                    tool_deps.platform,
                    tool_deps.bus,
                    text=job_text,
                    file_id=None,
                    language=language,
                    duration_min=duration_min,
                    user_id=principal.sub,
                )
                job_import_id = imported["id"]
            result = await practice.start_session(
                session,
                tool_deps.platform,
                tool_deps.bus,
                settings,
                user_id=principal.sub,
                org_id=principal.org_id,
                template_id=template_id,
                job_import_id=job_import_id,
                removed=[],
                language=language,
                mode=mode,
                duration_min=duration_min,
            )
            return {k: result[k] for k in ("session_id", "room_url", "expires_at", "questions")} | {
                "quota": result["quota"]
            }

    @server.tool(
        name="invite_to_ai_interview",
        description=(
            "Invite one candidate to an open AI interview round by SMS, e-mail, Telegram, Bale or a "
            "link. The interviewer is an AI, which the message says; a person reviews every report and "
            "decides. Pass external_ref (for example the ATS application id): every event about this "
            "invitation, its session and its report carries it back unchanged."
        ),
    )
    async def invite_to_ai_interview(
        ctx: Context,
        interview_id: str,
        candidate: dict[str, str],
        channel: Literal["sms", "email", "telegram", "bale", "link"],
        deadline_days: int | None = None,
    ) -> dict[str, Any]:
        principal, who = await authorize(
            ctx, tool_deps, scope="sohbat.interviews:write", label="recruiter"
        )
        assert who is not None  # noqa: S101
        name = (candidate.get("name") or "").strip()
        external_ref = candidate.get("external_ref")
        if not name or not (candidate.get("phone") or candidate.get("email")):
            raise ToolError("validation-error", "candidate needs a name and a phone or an email")
        async with tenant_session(tool_deps.sessionmaker, who.tenant_id) as session:
            interview = await session.get(Interview, interview_id)
            if interview is None:
                raise ToolError("not-found", "Interview not found")
            if interview.status != "open":
                raise ToolError("interview-closed", "This interview round is closed")
            _subject, body = messages.invitation(
                language=interview.language,
                company=interview.company_name,
                title=interview.title,
                minutes=interview.duration_min,
                deadline=now()
                + __import__("datetime").timedelta(days=deadline_days or interview.deadline_days),
                link="<link>",
            )
            pending = await gate(
                tool_deps,
                principal,
                authority=Authority.OUTWARD,
                action="invite_to_ai_interview",
                arguments=arguments_of(ctx),
                summary=(
                    f'Invite {name} to the AI interview "{interview.title}" by {channel}: {body}'
                    if interview.language == "en"
                    else f"دعوت {name} به مصاحبه با هوش مصنوعی «{interview.title}» از راه {channel}: {body}"
                ),
            )
            if pending is not None:
                return {**pending, "external_ref": external_ref}
            try:
                items, skipped = await invites.create_invitations(
                    session,
                    tool_deps.platform,
                    settings,
                    interview,
                    [{**candidate, "name": name}],
                    channel=channel,
                    deadline_days=deadline_days,
                    created_by=principal.sub,
                    row_limit=1,
                )
            except Problem as exc:
                raise ToolError(exc.slug, exc.detail or exc.title) from exc
            if skipped:
                reason = skipped[0]["reason"]
                raise ToolError(
                    "duplicate-invitation" if reason == "duplicate" else "validation-error", reason
                )
            item = items[0]
            audit(
                session,
                principal,
                tenant_id=who.tenant_id,
                action="mcp.invite_to_ai_interview",
                target=item["id"],
                details={"agent": principal.agent, "act": principal.act, "channel": channel},
            )
            return {
                "invitation_id": item["id"],
                "status": item["status"],
                "expires_at": item["expires_at"],
                "external_ref": external_ref,
            }

    @server.tool(
        name="get_interview_report",
        description=(
            "The evidence-based report of one interview session: each competency's score (or "
            "insufficient_evidence) and how many quotes support it, and the human review if one was "
            "recorded. Never returns a hiring decision, the transcript or the audio; needs_human_review "
            "is always true. Give session_id, or interview_id with the external_ref you invited with."
        ),
    )
    async def get_interview_report(
        ctx: Context,
        session_id: str | None = None,
        interview_id: str | None = None,
        external_ref: str | None = None,
    ) -> dict[str, Any]:
        async with acting(ctx, tool_deps, "get_interview_report") as (_principal, who, session):
            assert who is not None  # noqa: S101
            if session_id is None:
                if not (interview_id and external_ref):
                    raise ToolError(
                        "validation-error", "Give session_id, or interview_id and external_ref"
                    )
                found = await session.scalar(
                    select(Session)
                    .where(
                        Session.interview_id == interview_id,
                        Session.external_ref == external_ref,
                        Session.deleted_at.is_(None),
                    )
                    .order_by(Session.created_at.desc())
                    .limit(1)
                )
                if found is None:
                    raise ToolError("not-found", "No session for that external_ref")
                session_id = found.id
            try:
                sess = await reports.get_session_for(session, session_id, who)
            except Problem as exc:
                raise ToolError(exc.slug, exc.detail or exc.title) from exc
            report = await reports.latest_report(session, sess.id)
            view = await reports.report_view(session, sess, report)
            return {
                "session_id": sess.id,
                "external_ref": sess.external_ref,
                "status": view["status"],
                "needs_human_review": True,
                "scoring_mode": view.get("scoring_mode"),
                "competencies": [
                    {
                        "name": c["name_en"] or c["name_fa"],
                        "score": c["score"],
                        "evidence_count": len(c["evidence"]),
                    }
                    for c in view["competencies"]
                ],
                "review": (
                    {
                        "decision": view["review"]["decision"],
                        "decided_at": view["review"]["decided_at"],
                    }
                    if view["review"]
                    else None
                ),
                "report_url": f"{str(settings.web_url).rstrip('/')}/org/sessions/{sess.id}",
            }

    @server.tool(
        name="create_interview_kit",
        description=(
            "Draft an interview kit from a role template or from the text of a job ad, with the fairness "
            "linter's findings. It only creates a draft: a person edits and publishes it in Sohbat. "
            "Without a language model the draft is rule-based and says so."
        ),
    )
    async def create_interview_kit(
        ctx: Context,
        title: str,
        job_text: str | None = None,
        kit_template_id: str | None = None,
        language: Literal["fa", "en"] = "fa",
        duration_min: int = 15,
        competencies: list[str] | None = None,
    ) -> dict[str, Any]:
        if bool(job_text) == bool(kit_template_id):
            raise ToolError("validation-error", "Give exactly one of job_text and kit_template_id")
        async with acting(ctx, tool_deps, "create_interview_kit") as (principal, who, session):
            assert who is not None  # noqa: S101
            from sohbat_api.api.v1.kits import _draft

            source = "template"
            meta: dict[str, Any] = {"source": "template"}
            if kit_template_id:
                doc = kit_service.role_doc(
                    kit_template_id, duration_min=duration_min, language=language
                )
            else:
                doc, meta = await _draft(
                    tool_deps.platform,
                    job_text or "",
                    language,
                    duration_min,
                    competencies or [],
                    who.tenant_id,
                )
                doc = kit_service.fresh_ids(doc)
                source = "jd"
            kit = await kit_service.create_kit(
                session,
                tenant_id=who.tenant_id,
                title=title,
                doc=doc,
                source=source,
                created_by=principal.sub,
                role=kit_template_id,
            )
            findings = lint_doc(doc)
            return {
                "kit_id": kit.id,
                "status": "draft",
                "competencies": [{"name": c.name_en or c.name_fa} for c in doc.competencies],
                "questions_count": len(doc.questions),
                "lint": {
                    "blocking": len([f for f in findings if f.severity == "blocking"]),
                    "warnings": len([f for f in findings if f.severity == "warning"]),
                },
                "source": meta["source"],
                "edit_url": f"{str(settings.web_url).rstrip('/')}/org/kits/{kit.id}",
                "published": False,
            }

    @server.tool(
        name="list_interview_sessions",
        description=(
            "The sessions of an interview round with their status, the external_ref they were invited "
            "with, whether the report is ready and the human review decision, newest first."
        ),
    )
    async def list_interview_sessions(
        ctx: Context,
        interview_id: str,
        status: Literal["invited", "completed", "reviewed"] | None = None,
        external_ref: str | None = None,
        cursor: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        async with acting(ctx, tool_deps, "list_interview_sessions") as (_, _who, session):
            items, nxt = await reports.list_sessions(
                session,
                interview_id,
                status=status,
                external_ref=external_ref,
                limit=max(1, min(limit, 100)),
                cursor=cursor,
            )
            return {
                "items": [
                    {
                        "session_id": i["session_id"],
                        "invitation_id": i["invitation_id"],
                        "external_ref": i["external_ref"],
                        "status": i["status"],
                        "completed_at": i["completed_at"],
                        "report_status": i["report_status"],
                        **(
                            {"review_decision": i["review_decision"]}
                            if i["review_decision"]
                            else {}
                        ),
                    }
                    for i in items
                ],
                "next_cursor": nxt,
            }

    # Both manifests must opt in. A local deployment can omit the read tool
    # even if its Core already knows about it.
    from sohbat_api.core_registration import manifest, manifest_tools

    if manifest_tools(manifest(settings)).get("search_records") == "read":

        @server.tool(
            name="search_records",
            description=(
                "Find interview rounds by title, and kits by title or role when allowed. "
                "Returns links and a total for the active organization. No candidate data."
            ),
        )
        async def search_records(
            ctx: Context,
            q: Annotated[str, Field(min_length=1, max_length=100)],
            limit: Annotated[int, Field(ge=1, le=50)] = 10,
        ) -> dict[str, Any]:
            from sohbat_api.api.v1.interviews import interview_page
            from sohbat_api.api.v1.kits import list_kits
            from sohbat_api.listing import fold

            async with acting(ctx, tool_deps, "search_records") as (principal, who, session):
                assert who is not None  # noqa: S101
                if not fold(q):
                    return {"items": [], "total": 0}
                base = str(tool_deps.settings.web_url).rstrip("/")
                page = await interview_page(session, who.tenant_id, q=q, limit=limit)
                rounds = [
                    {
                        "id": row.id,
                        "kind": "interview",
                        "title": row.title,
                        "note": row.status,
                        "url": f"{base}/org/interviews/{row.id}",
                    }
                    for row in page.rows
                ]
                total = page.total
                kits = []
                # Kits have the same recruiter role but a separate scope. Use the
                # list route for the caller's tenant without loading kit contents.
                if "sohbat.kits:read" in principal.scopes:
                    results = await list_kits(who, session, q=q, limit=limit)
                    total += results["total"]
                    kits = [
                        {
                            "id": row["id"],
                            "kind": "kit",
                            "title": row["title"],
                            "note": row["status"],
                            "url": f"{base}/org/kits/{row['id']}",
                        }
                        for row in results["items"]
                    ]
                turns = zip_longest(rounds, kits)
                items = [item for pair in turns for item in pair if item is not None]
                return {"total": total, "items": items[:limit]}

    @server.tool(
        name="list_interviews",
        description="The organisation's AI interview rounds: interview_id, title, language, duration_min and status (open or closed). q searches the titles over all rounds; total is the number of hits.",
    )
    async def list_interviews(
        ctx: Context,
        status: Literal["open", "closed"] | None = None,
        q: Annotated[str | None, Field(max_length=100)] = None,
        cursor: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        from sohbat_api.api.v1.interviews import interview_page

        async with acting(ctx, tool_deps, "list_interviews") as (_, who, session):
            assert who is not None  # noqa: S101
            page = await interview_page(
                session,
                who.tenant_id,
                status=status,
                q=q,
                limit=max(1, min(limit, 100)),
                cursor=cursor,
            )
            return {
                "items": [
                    {
                        "interview_id": r.id,
                        "title": r.title,
                        "language": r.language,
                        "duration_min": r.duration_min,
                        "status": r.status,
                    }
                    for r in page.rows
                ],
                "next_cursor": page.next_cursor,
                "total": page.total,
            }


_ = (Invitation, Kit)
