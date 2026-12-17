"""Reports, transcripts, playback, reviews, corrections, comparisons and exports (spec §6)."""

import contextlib
import re
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from sohbat_api import ratelimit
from sohbat_api.access import Access, access
from sohbat_api.deps import BlobDep, PlatformDep, SettingsDep, TenantDB
from sohbat_api.errors import STANDARD_ERRORS, Problem, problem_responses
from sohbat_api.idempotency import IdempotentRoute
from sohbat_api.models.interviews import Invitation
from sohbat_api.models.sessions import Consent, Session
from sohbat_api.pagination import Cursor, Limit
from sohbat_api.problems import not_found
from sohbat_api.services import invites
from sohbat_api.services import reports as svc
from sohbat_api.services.common import now
from sohbat_api.services.events import audit

router = APIRouter(
    tags=["reports"], route_class=IdempotentRoute, responses=problem_responses(*STANDARD_ERRORS)
)
Reader = Annotated[Access, Depends(access("sohbat.reports:read", "hiring_manager", service=True))]
RecruiterRead = Annotated[Access, Depends(access("sohbat.reports:read", "recruiter", service=True))]
Reviewer = Annotated[Access, Depends(access("sohbat.reviews:write", "hiring_manager", human=True))]
Corrector = Annotated[Access, Depends(access("sohbat.reviews:write", "recruiter", human=True))]


class ReviewIn(BaseModel):
    decision: Literal["advance", "hold", "decline"]
    scores: dict[str, int | Literal["insufficient_evidence"]] | None = Field(
        default=None, description="competency id → the score you set"
    )
    reasons: dict[str, str] | None = Field(
        default=None, description="why each changed score changed"
    )
    notes: str | None = Field(default=None, max_length=4000)
    candidate_request_id: str | None = None


class CorrectionIn(BaseModel):
    segment_id: str
    text: str = Field(min_length=1, max_length=6000)
    reason: str | None = Field(default=None, max_length=300)


class CompareIn(BaseModel):
    session_ids: list[str] = Field(min_length=1, max_length=5)


@router.get("/interviews/{interview_id}/sessions", operation_id="list_interview_sessions")
async def list_sessions(
    interview_id: str,
    who: Reader,
    session: TenantDB,
    status: Literal["invited", "completed", "reviewed"] | None = None,
    external_ref: str | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> dict[str, Any]:
    await invites.get_interview(session, interview_id)
    items, nxt = await svc.list_sessions(
        session, interview_id, status=status, limit=limit, cursor=cursor
    )
    if external_ref:
        items = [i for i in items if i["external_ref"] == external_ref]
    return {"items": items, "next_cursor": nxt}


@router.get("/sessions/by-ref", operation_id="find_session_by_ref")
async def by_ref(
    external_ref: str, who: RecruiterRead, session: TenantDB, interview_id: str | None = None
) -> dict[str, Any]:
    stmt = select(Session).where(
        Session.external_ref == external_ref,
        Session.deleted_at.is_(None),
        Session.type != "practice",
    )
    if interview_id:
        stmt = stmt.where(Session.interview_id == interview_id)
    sess = await session.scalar(stmt.order_by(Session.created_at.desc()).limit(1))
    if sess is None:
        raise not_found("Session not found")
    return {
        "session_id": sess.id,
        "external_ref": sess.external_ref,
        "status": sess.status,
        "interview_id": sess.interview_id,
    }


@router.get("/sessions/{session_id}/report", operation_id="get_session_report")
async def get_report(
    session_id: str,
    who: Reader,
    session: TenantDB,
    request: Request,
    response: Response,
    kadr_application: str | None = None,
) -> dict[str, Any]:
    sess = await svc.get_session_for(session, session_id, who)
    response.headers["Cache-Control"] = "private, no-store"
    if kadr_application is not None:
        # A Kadr reference is a selector only. The viewer must be an authorized person here.
        if (
            not who.principal.is_human
            or not re.fullmatch(r"app_[0-9A-HJKMNP-TV-Z]{26}", kadr_application)
            or sess.external_ref != f"kadr:{kadr_application}"
            or sess.tenant_id != who.tenant_id
            or sess.type != "ai_interview"
            or not sess.invitation_id
            or sess.status not in {"completed", "evaluated", "partial"}
        ):
            raise not_found("Session not found")
        invitation = await session.get(Invitation, sess.invitation_id)
        if (
            not invitation
            or invitation.external_ref != sess.external_ref
            or invitation.tenant_id != who.tenant_id
        ):
            raise not_found("Session not found")
        # Only the source interview is displayed. Recording/model-training consent has
        # separate purposes and never authorizes access to an interview report.
        consents = (
            await session.scalars(
                select(Consent)
                .where(
                    Consent.tenant_id == who.tenant_id,
                    Consent.session_id == sess.id,
                    Consent.invitation_id == invitation.id,
                    Consent.purpose.in_(("ai_processing", "ai_disclosure")),
                )
                .order_by(Consent.recorded_at.desc(), Consent.id.desc())
            )
        ).all()
        latest: dict[str, bool] = {}
        for consent in consents:
            latest.setdefault(consent.purpose, consent.granted and not consent.revoked_at)
        if (
            not sess.disclosure_confirmed_at
            or invitation.status != "completed"
            or not latest.get("ai_processing")
            or not latest.get("ai_disclosure")
        ):
            raise Problem(403, "consent-required", "Interview report unavailable")
    report = await svc.latest_report(session, sess.id)
    audit(session, who.principal, tenant_id=who.tenant_id, action="report.viewed", target=sess.id)
    out = await svc.report_view(session, sess, report)
    out["playback_available"] = await svc.playback_available(session, sess)
    if report is not None:
        response.headers["ETag"] = f'"{report.revision}"'
    return out


@router.get("/sessions/{session_id}/transcript", operation_id="get_session_transcript")
async def get_transcript(session_id: str, who: Reader, session: TenantDB) -> dict[str, Any]:
    sess = await svc.get_session_for(session, session_id, who)
    audit(
        session, who.principal, tenant_id=who.tenant_id, action="transcript.viewed", target=sess.id
    )
    return await svc.transcript_view(session, sess)


@router.get("/sessions/{session_id}/media-url", operation_id="get_media_url")
async def media_url(
    session_id: str,
    who: Reader,
    session: TenantDB,
    blob: BlobDep,
    settings: SettingsDep,
    request: Request,
    response: Response,
    start_ms: int = 0,
    question_id: str | None = None,
) -> dict[str, Any]:
    """A signed link that lives five minutes and starts where the quote does; never a download."""
    await ratelimit.check(request, response, "playback", who.user_id)
    sess = await svc.get_session_for(session, session_id, who)
    response.headers["Cache-Control"] = "private, no-store"
    return await svc.media_url(
        session, sess, blob, settings, who, start_ms=max(0, start_ms), question_id=question_id
    )


@router.post("/sessions/{session_id}/reviews", status_code=201, operation_id="create_review")
async def create_review(
    session_id: str, body: ReviewIn, who: Reviewer, session: TenantDB
) -> dict[str, Any]:
    sess = await svc.get_session_for(session, session_id, who)
    report = await svc.latest_report(session, sess.id)
    review = await svc.create_review(
        session,
        sess,
        report,
        who,
        decision=body.decision,
        scores=body.scores,
        notes=body.notes,
        reasons=body.reasons,
        for_candidate_request=body.candidate_request_id,
    )
    if body.candidate_request_id:
        from sohbat_api.models.interviews import HumanReviewRequest

        req = await session.get(HumanReviewRequest, body.candidate_request_id)
        if req is not None and req.session_id == sess.id:
            if req.requested_by == who.user_id:
                raise Problem(
                    403, "review-not-allowed", "Another reviewer must answer a candidate's request"
                )
            req.status, req.reviewer_id, req.outcome = "done", who.user_id, body.decision
    return svc.review_view(review) or {}


@router.get("/sessions/{session_id}/reviews", operation_id="list_reviews")
async def list_reviews(session_id: str, who: RecruiterRead, session: TenantDB) -> dict[str, Any]:
    from sohbat_api.models.reports import Review

    sess = await svc.get_session_for(session, session_id, who)
    rows = (
        await session.scalars(
            select(Review).where(Review.session_id == sess.id).order_by(Review.decided_at.desc())
        )
    ).all()
    return {"items": [svc.review_view(r) for r in rows], "next_cursor": None}


@router.post(
    "/sessions/{session_id}/transcript-corrections",
    status_code=202,
    operation_id="correct_transcript",
)
async def correct(
    session_id: str, body: CorrectionIn, who: Corrector, session: TenantDB
) -> dict[str, Any]:
    sess = await svc.get_session_for(session, session_id, who)
    return await svc.apply_correction(
        session, sess, who, segment_id=body.segment_id, new_text=body.text, reason=body.reason
    )


@router.get("/human-review-requests", operation_id="list_human_review_requests")
async def list_human_review_requests(
    who: RecruiterRead,
    session: TenantDB,
    status: Literal["open", "done"] | None = None,
    limit: Limit = 50,
    cursor: Cursor = None,
) -> dict[str, Any]:
    """Candidates who asked for a person to look at their interview again (answer within 14 days)."""
    from sohbat_api.models.interviews import HumanReviewRequest
    from sohbat_api.pagination import paginate

    stmt = select(HumanReviewRequest)
    if status:
        stmt = stmt.where(HumanReviewRequest.status == status)
    rows, nxt = await paginate(
        session,
        stmt,
        created_at=HumanReviewRequest.created_at,
        id_=HumanReviewRequest.id,
        limit=limit,
        cursor=cursor,
    )
    return {
        "items": [
            {
                "id": r.id,
                "session_id": r.session_id,
                "status": r.status,
                "created_at": r.created_at.isoformat(),
                "due_at": r.due_at.isoformat() if r.due_at else None,
                "outcome": r.outcome,
            }
            for r in rows
        ],
        "next_cursor": nxt,
    }


@router.post("/interviews/{interview_id}/comparisons", operation_id="compare_sessions")
async def compare(
    interview_id: str, body: CompareIn, who: RecruiterRead, session: TenantDB
) -> dict[str, Any]:
    interview = await invites.get_interview(session, interview_id)
    return await svc.compare(session, interview, body.session_ids)


@router.post(
    "/interviews/{interview_id}/exports", status_code=201, operation_id="export_interview_csv"
)
async def export(
    interview_id: str,
    who: RecruiterRead,
    session: TenantDB,
    platform: PlatformDep,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    """The round as CSV: status, competency scores and the human decision, without transcripts."""
    interview = await invites.get_interview(session, interview_id)
    data = await svc.export_csv(session, interview)
    file_id = await platform.store_file(
        filename=f"sohbat-{interview.id}.csv",
        content_type="text/csv",
        data=data,
        purpose="export",
        org_id=who.tenant_id,
    )
    audit(
        session,
        who.principal,
        tenant_id=who.tenant_id,
        action="export.created",
        target=interview.id,
    )
    url = None
    with contextlib.suppress(Problem):
        url = await platform.file_url(file_id, ttl_seconds=300)
    return {
        "status": "ready",
        "file_id": file_id,
        "url": url,
        "rows": data.count(b"\n") - 1,
        "created_at": now().isoformat(),
        "contains_transcripts": False,
    }
