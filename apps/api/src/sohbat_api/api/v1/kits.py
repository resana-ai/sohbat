"""Kits (interview templates), their versions, the AI draft and the question bank (spec §6)."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import and_, func, or_, select

from sohbat_api import ratelimit
from sohbat_api.access import Access, access
from sohbat_api.concurrency import check_if_match, set_etag
from sohbat_api.deps import PlatformDep, SettingsDep, TenantDB
from sohbat_api.domain.kitdoc import KitDoc, lint_doc, validate_for_publish
from sohbat_api.domain.kitdraft import draft_from_job_text
from sohbat_api.domain.role_templates import ROLES
from sohbat_api.errors import STANDARD_ERRORS, Problem, problem_responses
from sohbat_api.idempotency import IdempotentRoute
from sohbat_api.listing import contains, fold, folded, listing
from sohbat_api.models.kits import Kit, KitVersion, QuestionBankItem
from sohbat_api.models.sessions import Session
from sohbat_api.pagination import Cursor, Limit, paginate
from sohbat_api.problems import not_found
from sohbat_api.services import kits as svc
from sohbat_api.services import tokens
from sohbat_api.services.common import now
from sohbat_api.services.events import audit
from sohbat_api.services.invites import room_link
from sohbat_common.ai import AiUnavailable
from sohbat_common.ids import new_id
from sohbat_common.pii import mask_pii

router = APIRouter(
    tags=["kits"], route_class=IdempotentRoute, responses=problem_responses(*STANDARD_ERRORS)
)
Read = Annotated[Access, Depends(access("sohbat.kits:read", "recruiter", service=True))]
Write = Annotated[Access, Depends(access("sohbat.kits:write", "recruiter"))]


class KitCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    language: Literal["fa", "en"] = "fa"
    duration_min: int = Field(default=15, ge=10, le=45)
    template_id: str | None = Field(
        default=None, description="A role template key from /v1/kit-templates"
    )
    bank_item_ids: list[str] = Field(default_factory=list)
    job_text: str | None = Field(default=None, max_length=20000)
    doc: KitDoc | None = None


class KitPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    doc: KitDoc | None = None


class DraftIn(BaseModel):
    job_text: str = Field(min_length=40, max_length=20000)
    duration_min: int = Field(default=15, ge=10, le=45)
    competencies: list[str] = Field(default_factory=list, max_length=8)
    apply: bool = False


class BankIn(BaseModel):
    competency_name: str = Field(min_length=2, max_length=120)
    text_fa: str = Field(min_length=3, max_length=800)
    text_en: str = Field(default="", max_length=800)
    type: Literal["behavioral", "technical", "situational"] = "behavioral"
    probes: list[dict[str, str]] = Field(default_factory=list, max_length=4)

    @field_validator("text_fa", "competency_name")
    @classmethod
    def require_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field needs text")
        return value

    @field_validator("probes")
    @classmethod
    def require_copyable_probes(cls, probes: list[dict[str, str]]) -> list[dict[str, str]]:
        for probe in probes:
            if not probe.get("text_fa", "").strip() or any(
                len(probe.get(key, "")) > 400 for key in ("text_fa", "text_en")
            ):
                raise ValueError(
                    "Provide Persian follow-up text and at most 400 characters per language"
                )
        return probes


class BankPatch(BaseModel):
    competency_name: str | None = None
    text_fa: str | None = None
    text_en: str | None = None
    type: Literal["behavioral", "technical", "situational"] | None = None
    probes: list[dict[str, str]] | None = None


async def kit_view(session: Any, kit: Kit, *, detail: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": kit.id,
        "title": kit.title,
        "language": kit.language,
        "status": kit.status,
        "duration_min": kit.duration_min,
        "modes": kit.modes,
        "source": kit.source,
        "role": kit.role,
        "current_version_id": kit.current_version_id,
        "version": kit.version,
        "created_at": kit.created_at.isoformat(),
        "updated_at": kit.updated_at.isoformat(),
        "edit_url": None,
    }
    if detail:
        doc = await svc.load_doc(session, kit)
        out["doc"] = doc.model_dump()
        out["lint"] = svc.lint_view(lint_doc(doc))
        out["publish_problems"] = validate_for_publish(doc)
        if kit.current_version_id:
            version = await session.get(KitVersion, kit.current_version_id)
            if version:
                out["current_version"] = _version_view(version, with_content=False)
    return out


def _version_view(v: KitVersion, *, with_content: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": v.id,
        "kit_id": v.kit_id,
        "version": v.version,
        "hash": v.content_hash,
        "title": v.title,
        "language": v.language,
        "duration_min": v.duration_min,
        "published_at": v.published_at.isoformat(),
        "published_by": v.published_by,
        "audio_status": v.audio_status,
        "questions": len(v.questions_json),
        "competencies": len(v.rubric_json),
    }
    if with_content:
        out["questions_json"], out["rubric_json"] = v.questions_json, v.rubric_json
    return out


async def _editable(session: Any, kit_id: str, *, lock: bool = True) -> Kit:
    kit = await svc.get_kit(session, kit_id, lock=lock)
    if kit.status in {"published", "publishing"}:
        raise Problem(
            409, "kit-locked", "A published kit cannot be edited; reopen it for a new version"
        )
    if kit.status == "archived":
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    return kit


@router.get("/kit-templates", operation_id="list_kit_templates")
async def kit_templates(_who: Read) -> dict[str, Any]:
    return {
        "items": [
            {
                "id": r.key,
                "title_fa": r.title_fa,
                "title_en": r.title_en,
                "type": r.type,
                "summary_fa": r.summary_fa,
                "summary_en": r.summary_en,
                "competencies": [{"name_fa": c.fa, "name_en": c.en} for c in r.comps],
                "questions": len(r.questions),
            }
            for r in ROLES
        ],
        "next_cursor": None,
    }


@router.get("/kit-versions", operation_id="find_kit_versions")
async def find_versions(
    who: Read,
    session: TenantDB,
    q: Annotated[str | None, Query(max_length=100)] = None,
    role: Annotated[str | None, Query(max_length=80)] = None,
    version: Annotated[int | None, Query(ge=1, le=2147483647)] = None,
    status: Literal["published", "retired"] = "published",
    limit: Limit = 20,
    cursor: Cursor = None,
) -> dict[str, Any]:
    """Search immutable scorecard labels. Retired versions are for historical review only."""
    roles = {r.key: r for r in ROLES}
    current = and_(Kit.status == "published", KitVersion.id == Kit.current_version_id)
    stmt = (
        select(
            func.jsonb_build_object(
                "id",
                KitVersion.id,
                "kit_id",
                Kit.id,
                "version",
                KitVersion.version,
                "role",
                Kit.role,
                "title",
                KitVersion.title,
                "language",
                KitVersion.language,
                "duration_min",
                KitVersion.duration_min,
                "published_at",
                KitVersion.published_at,
            )
        )
        .select_from(KitVersion)
        .join(Kit, Kit.id == KitVersion.kit_id)
        .where(
            KitVersion.tenant_id == who.tenant_id,
            Kit.tenant_id == who.tenant_id,
            current if status == "published" else or_(~current, Kit.current_version_id.is_(None)),
        )
    )
    if version is not None:
        stmt = stmt.where(KitVersion.version == version)
    if role:
        stmt = stmt.where(Kit.role == role)
    for word in (q or "").split():
        key = fold(word)
        if key:
            matching = [r.key for r in ROLES if key in fold(r.title_en + " " + r.title_fa)]
            stmt = stmt.where(
                or_(*contains(word, KitVersion.title, Kit.role), Kit.role.in_(matching))
            )
    page = await listing(
        session,
        stmt,
        sorts={"published": KitVersion.published_at},
        sort="-published",
        id_=KitVersion.id,
        limit=limit,
        cursor=cursor,
    )
    items = []
    for item in page.rows:
        template = roles.get(item["role"])
        items.append(
            {
                **item,
                "status": status,
                "role_fa": template.title_fa if template else item["role"],
                "role_en": template.title_en if template else item["role"],
            }
        )
    return {"items": items, "next_cursor": page.next_cursor, "total": page.total}


@router.get("/kits", operation_id="list_kits")
async def list_kits(
    who: Read,
    session: TenantDB,
    status: Literal["draft", "publishing", "published", "archived"] | None = None,
    q: Annotated[
        str | None, Query(max_length=100, description="Words of the title or the role")
    ] = None,
    language: Literal["fa", "en"] | None = None,
    role: Annotated[str | None, Query(max_length=80)] = None,
    max_minutes: Annotated[int | None, Query(ge=1, le=600)] = None,
    sort: Literal["-created", "created", "title", "duration", "-duration"] = "-created",
    limit: Limit = 20,
    cursor: Cursor = None,
) -> dict[str, Any]:
    stmt = select(Kit).where(Kit.tenant_id == who.tenant_id, *contains(q, Kit.title, Kit.role))
    if status:
        stmt = stmt.where(Kit.status == status)
    if language:
        stmt = stmt.where(Kit.language == language)
    if role:
        stmt = stmt.where(Kit.role == role)
    if max_minutes:
        stmt = stmt.where(Kit.duration_min <= max_minutes)
    sorts = {"created": Kit.created_at, "title": folded(Kit.title), "duration": Kit.duration_min}
    page = await listing(
        session, stmt, sorts=sorts, sort=sort, id_=Kit.id, limit=limit, cursor=cursor
    )
    return {
        "items": [await kit_view(session, k) for k in page.rows],
        "next_cursor": page.next_cursor,
        "total": page.total,
    }


@router.post("/kits", status_code=201, operation_id="create_kit")
async def create_kit(
    body: KitCreate,
    who: Write,
    session: TenantDB,
    platform: PlatformDep,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    """From a role template, the question bank, an ad (AI draft, or rules without a model) or a
    document you wrote. Always a draft."""
    source = "manual"
    if body.doc is not None:
        doc = body.doc
    elif body.template_id:
        doc = svc.role_doc(body.template_id, duration_min=body.duration_min, language=body.language)
        source = "template"
    elif body.bank_item_ids:
        if len(body.bank_item_ids) > 20:
            raise Problem(422, "validation-error", "Select up to 20 questions")
        try:
            doc = await _doc_from_bank(
                session, body.bank_item_ids, body.language, body.duration_min
            )
        except ValidationError:
            raise Problem(
                422, "validation-error", "The selected questions cannot form a kit"
            ) from None
        source = "bank"
    elif body.job_text:
        doc, _ = await _draft(
            platform, body.job_text, body.language, body.duration_min, [], who.tenant_id
        )
        source = "jd"
    else:
        doc = KitDoc(language=body.language, duration_min=body.duration_min)
    doc = doc.model_copy(update={"language": body.language, "duration_min": body.duration_min})
    kit = await svc.create_kit(
        session,
        tenant_id=who.tenant_id,
        title=body.title,
        doc=doc,
        source=source,
        created_by=who.user_id,
        role=body.template_id,
    )
    audit(session, who.principal, tenant_id=who.tenant_id, action="kit.created", target=kit.id)
    set_etag(response, kit.version)
    return await kit_view(session, kit, detail=True)


async def _doc_from_bank(
    session: Any, item_ids: list[str], language: str, duration_min: int
) -> KitDoc:
    from sohbat_api.domain.kitdoc import Anchor, CompetencyDoc, ProbeDoc, QuestionDoc, anchors_for
    from sohbat_api.domain.role_templates import CompDef

    items = (
        await session.scalars(select(QuestionBankItem).where(QuestionBankItem.id.in_(item_ids)))
    ).all()
    by_id = {i.id: i for i in items}
    comps: dict[str, CompetencyDoc] = {}
    questions: list[QuestionDoc] = []
    for item_id in item_ids:
        item = by_id.get(item_id)
        if item is None:
            raise not_found("Question bank item not found")
        # A saved question can predate a change to the follow-up rules.
        BankIn.model_validate(item, from_attributes=True)
        await svc.bank_lint(item)
        if item.lint_status == "blocked":
            raise Problem(
                422,
                "lint-blocking-issues",
                "A bank question has a blocking fairness issue",
                question_id=item.id,
            )
        key = item.competency_name.strip().casefold()
        if key not in comps:
            focus = CompDef(
                key,
                item.competency_name,
                item.competency_name,
                item.competency_name,
                item.competency_name,
            )
            comps[key] = CompetencyDoc(
                id=new_id("cmp"),
                name_fa=item.competency_name,
                name_en=item.competency_name,
                anchors=anchors_for(focus, technical=item.type == "technical"),
            )
        questions.append(
            QuestionDoc(
                id=new_id("q"),
                competency_id=comps[key].id,
                text_fa=item.text_fa,
                text_en=item.text_en,
                type=item.type,
                probes=[
                    ProbeDoc(
                        id=new_id("p"), text_fa=p.get("text_fa", ""), text_en=p.get("text_en", "")
                    )
                    for p in item.probes
                    if p.get("text_fa")
                ][:4],
                bank_item_id=item.id,
            )
        )
    _ = Anchor
    return KitDoc(
        language=language,
        duration_min=duration_min,
        competencies=list(comps.values()),
        questions=questions,
    )


async def _draft(
    platform: Any,
    job_text: str,
    language: str,
    duration_min: int,
    restrict: list[str],
    tenant_id: str,
) -> tuple[KitDoc, dict[str, Any]]:
    """The AI draft of a kit from an ad; the rule-based draft when no model answers. Either way a
    draft: a person edits it, the linter checks it, and publishing is theirs."""
    masked = mask_pii(job_text[:12000])
    try:
        result = await platform.ai_run(
            "kit.draft_from_jd.v1",
            {"job_text": masked, "duration_min": duration_min, "competencies": restrict},
            locale=language,
            org_id=tenant_id,
        )
        from sohbat_api.services.practice import _doc_from_ai

        doc = _doc_from_ai(result.output, language, duration_min)
    except AiUnavailable, KeyError, ValueError, TypeError:
        doc, meta = draft_from_job_text(
            masked, language=language, duration_min=duration_min, restrict=restrict
        )
        return doc, {**meta, "source": "rules"}
    else:
        return doc, {"source": "model", "model_route": result.model_route}


@router.get("/kits/{kit_id}", operation_id="get_kit")
async def get_kit(kit_id: str, _who: Read, session: TenantDB, response: Response) -> dict[str, Any]:
    kit = await svc.get_kit(session, kit_id)
    set_etag(response, kit.version)
    return await kit_view(session, kit, detail=True)


@router.patch("/kits/{kit_id}", operation_id="update_kit")
async def patch_kit(
    kit_id: str,
    body: KitPatch,
    _who: Write,
    session: TenantDB,
    response: Response,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    kit = await _editable(session, kit_id)
    check_if_match(if_match, kit.version)
    if body.title:
        kit.title = body.title
    if body.doc is not None:
        await svc.save_doc(session, kit, body.doc)
    else:
        kit.version += 1
    set_etag(response, kit.version)
    return await kit_view(session, kit, detail=True)


@router.post("/kits/{kit_id}/draft-questions", operation_id="draft_kit_questions")
async def draft_questions(
    kit_id: str,
    body: DraftIn,
    who: Write,
    session: TenantDB,
    platform: PlatformDep,
    request: Request,
    response: Response,
) -> dict[str, Any]:
    await ratelimit.check(request, response, "ai_draft", who.tenant_id)
    # Do not keep a row lock while waiting for a provider.
    kit = await _editable(session, kit_id, lock=False)
    before = kit.version
    doc, meta = await _draft(
        platform, body.job_text, kit.language, body.duration_min, body.competencies, who.tenant_id
    )
    doc = svc.fresh_ids(doc)
    findings = lint_doc(doc)
    if body.apply:
        kit = await _editable(session, kit_id)
        check_if_match(f'"{before}"', kit.version)
        await svc.save_doc(session, kit, doc.model_copy(update={"language": kit.language}))
        kit.source = "jd"
    audit(
        session,
        who.principal,
        tenant_id=who.tenant_id,
        action="kit.draft_generated",
        target=kit.id,
        details={"source": meta["source"]},
    )
    return {
        "draft": doc.model_dump(),
        "meta": meta,
        "lint": svc.lint_view(findings),
        "applied": body.apply,
        "notice": "rules" if meta["source"] == "rules" else None,
        "draft_only": True,
    }


@router.post("/kits/{kit_id}/lint", operation_id="lint_kit")
async def lint_kit(
    kit_id: str, _who: Read, session: TenantDB, platform: PlatformDep
) -> dict[str, Any]:
    kit = await svc.get_kit(session, kit_id)
    doc = await svc.load_doc(session, kit)
    return svc.lint_view(lint_doc(doc))


@router.post("/kits/{kit_id}/publish", operation_id="publish_kit")
async def publish_kit(
    kit_id: str,
    who: Write,
    session: TenantDB,
    response: Response,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Publish the reviewed draft. Send its ETag to refuse intervening changes."""
    kit = await svc.get_kit(session, kit_id, lock=True)
    if if_match is not None:
        check_if_match(if_match, kit.version)
    if kit.status == "archived":
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    version = await svc.publish(session, kit, who.principal)
    set_etag(response, kit.version)
    return {
        "kit": await kit_view(session, kit),
        "version": _version_view(version, with_content=False),
    }


@router.post("/kits/{kit_id}/reopen", operation_id="reopen_kit")
async def reopen_kit(kit_id: str, _who: Write, session: TenantDB) -> dict[str, Any]:
    kit = await svc.get_kit(session, kit_id, lock=True)
    await svc.reopen(session, kit)
    return await kit_view(session, kit, detail=True)


@router.post("/kits/{kit_id}/preview-sessions", status_code=201, operation_id="create_kit_preview")
async def preview(
    kit_id: str, who: Write, session: TenantDB, settings: SettingsDep
) -> dict[str, Any]:
    """The recruiter takes the interview themselves: not counted, not in the results."""
    kit = await svc.get_kit(session, kit_id)
    version = await svc.current_version(session, kit)
    token = tokens.new_link_token("pr")
    sess = Session(
        id=new_id("ses"),
        tenant_id=who.tenant_id,
        type="ai_interview",
        kit_version_id=version.id,
        user_id=who.user_id,
        language=kit.language,
        mode="text",
        status="waiting",
        preview=True,
        room_token_hash=tokens.hash_link(token),
        expires_at=now().replace(microsecond=0) + __import__("datetime").timedelta(days=3),
    )
    session.add(sess)
    await session.flush()
    return {
        "session_id": sess.id,
        "room_url": room_link(settings, token, kit.language),
        "preview": True,
    }


@router.post("/kits/{kit_id}/duplicate", status_code=201, operation_id="duplicate_kit")
async def duplicate(kit_id: str, who: Write, session: TenantDB) -> dict[str, Any]:
    kit = await svc.get_kit(session, kit_id)
    if kit.status in {"published", "publishing", "archived"} and kit.current_version_id:
        version = await session.get(KitVersion, kit.current_version_id)
        assert version is not None  # noqa: S101
        doc = await svc.load_doc(session, kit)
        _ = version
    else:
        doc = await svc.load_doc(session, kit)
    copy = await svc.create_kit(
        session,
        tenant_id=who.tenant_id,
        title=f"{kit.title} (copy)",
        doc=svc.fresh_ids(doc),
        source=kit.source,
        created_by=who.user_id,
        role=kit.role,
    )
    return await kit_view(session, copy, detail=True)


@router.post("/kits/{kit_id}/archive", operation_id="archive_kit")
async def archive(kit_id: str, _who: Write, session: TenantDB) -> dict[str, Any]:
    kit = await svc.get_kit(session, kit_id, lock=True)
    kit.status = "archived"
    kit.archived_at = now()
    return await kit_view(session, kit)


@router.get("/kits/{kit_id}/versions", operation_id="list_kit_versions")
async def versions(
    kit_id: str, _who: Read, session: TenantDB, limit: Limit = 20, cursor: Cursor = None
) -> dict[str, Any]:
    await svc.get_kit(session, kit_id)
    stmt = select(KitVersion).where(KitVersion.kit_id == kit_id)
    rows, nxt = await paginate(
        session,
        stmt,
        created_at=KitVersion.published_at,
        id_=KitVersion.id,
        limit=limit,
        cursor=cursor,
    )
    return {"items": [_version_view(v, with_content=False) for v in rows], "next_cursor": nxt}


@router.get("/kit-versions/{version_id}", operation_id="get_kit_version")
async def get_version(version_id: str, _who: Read, session: TenantDB) -> dict[str, Any]:
    version = await session.get(KitVersion, version_id)
    if version is None:
        raise not_found("Kit version not found")
    return _version_view(version)


@router.get("/question-bank", operation_id="list_question_bank")
async def list_bank(
    who: Read, session: TenantDB, limit: Limit = 50, cursor: Cursor = None
) -> dict[str, Any]:
    stmt = select(QuestionBankItem).where(QuestionBankItem.tenant_id == who.tenant_id)
    rows, nxt = await paginate(
        session,
        stmt,
        created_at=QuestionBankItem.created_at,
        id_=QuestionBankItem.id,
        limit=limit,
        cursor=cursor,
    )
    return {"items": [_bank_view(r) for r in rows], "next_cursor": nxt}


def _bank_view(item: QuestionBankItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "competency_name": item.competency_name,
        "text_fa": item.text_fa,
        "text_en": item.text_en,
        "type": item.type,
        "probes": item.probes,
        "lint_status": item.lint_status,
        "lint_findings": item.lint_findings,
    }


@router.post("/question-bank", status_code=201, operation_id="create_bank_item")
async def create_bank(body: BankIn, who: Write, session: TenantDB) -> dict[str, Any]:
    item = QuestionBankItem(id=new_id("qb"), tenant_id=who.tenant_id, **body.model_dump())
    await svc.bank_lint(item)
    session.add(item)
    return _bank_view(item)


async def _bank_item(session: Any, item_id: str) -> QuestionBankItem:
    item: QuestionBankItem | None = await session.get(QuestionBankItem, item_id)
    if item is None:
        raise not_found("Question bank item not found")
    return item


@router.patch("/question-bank/{item_id}", operation_id="update_bank_item")
async def patch_bank(
    item_id: str, body: BankPatch, _who: Write, session: TenantDB
) -> dict[str, Any]:
    item = await _bank_item(session, item_id)
    changes = body.model_dump(exclude_unset=True)
    try:
        BankIn.model_validate({**_bank_view(item), **changes})
    except ValidationError:
        raise Problem(422, "validation-error", "Check the question and its follow-ups") from None
    for key, value in changes.items():
        setattr(item, key, value)
    await svc.bank_lint(item)
    return _bank_view(item)


@router.delete("/question-bank/{item_id}", status_code=204, operation_id="delete_bank_item")
async def delete_bank(item_id: str, _who: Write, session: TenantDB) -> Response:
    await session.delete(await _bank_item(session, item_id))
    return Response(status_code=204)
