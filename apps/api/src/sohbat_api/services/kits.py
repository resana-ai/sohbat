"""Kits: load and save the editable document, publish an immutable version, templates, bank."""

from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sohbat_api.domain.kitdoc import (
    Anchor,
    CompetencyDoc,
    KitDoc,
    ProbeDoc,
    QuestionDoc,
    content_hash,
    doc_from_role,
    lint_doc,
    snapshot,
    trim_to_duration,
    validate_for_publish,
)
from sohbat_api.domain.lint import lint_status, lint_text
from sohbat_api.domain.role_templates import ROLES
from sohbat_api.errors import Problem
from sohbat_api.models.kits import (
    PLATFORM_TENANT,
    Competency,
    Kit,
    KitVersion,
    PracticeTemplate,
    Question,
    QuestionBankItem,
)
from sohbat_api.problems import not_found
from sohbat_api.security import Principal
from sohbat_api.services.common import now
from sohbat_api.services.events import audit
from sohbat_api.settings import get_settings
from sohbat_common.ids import new_id


async def scheduling_version(
    session: AsyncSession, tenant_id: str, kit_id: str | None, expected: str | None
) -> KitVersion:
    """Hold the selected kit stable through creation. Existing schedules keep their snapshot."""
    if not kit_id and expected:
        kit_id = await session.scalar(
            select(KitVersion.kit_id).where(
                KitVersion.id == expected, KitVersion.tenant_id == tenant_id
            )
        )
        if not kit_id:
            raise not_found("Kit version not found")
    if not kit_id:
        raise Problem(422, "validation-error", "A kit_id or kit_version_id is required")
    kit = await session.scalar(
        select(Kit).where(Kit.id == kit_id, Kit.tenant_id == tenant_id).with_for_update(read=True)
    )
    if not kit:
        raise not_found("Kit not found")
    if kit.status != "published" or not kit.current_version_id:
        raise Problem(409, "kit-not-published", "This kit is not published yet")
    if expected is not None and expected != kit.current_version_id:
        raise Problem(
            409,
            "kit-version-changed",
            "This scorecard changed. Select the published version again.",
        )
    version = await session.get(KitVersion, kit.current_version_id)
    if not version or version.tenant_id != tenant_id or version.kit_id != kit.id:
        raise not_found("Kit version not found")
    return version


async def get_kit(session: AsyncSession, kit_id: str, *, lock: bool = False) -> Kit:
    # Writers read the current version *after* acquiring the row. A simultaneous
    # save or publication must not validate against an earlier cached draft.
    kit = await session.get(Kit, kit_id, with_for_update=lock, populate_existing=lock)
    if kit is None:
        raise not_found("Kit not found")
    return kit


async def load_doc(session: AsyncSession, kit: Kit) -> KitDoc:
    comps = (
        await session.scalars(
            select(Competency).where(Competency.kit_id == kit.id).order_by(Competency.position)
        )
    ).all()
    questions = (
        await session.scalars(
            select(Question).where(Question.kit_id == kit.id).order_by(Question.position)
        )
    ).all()
    return KitDoc(
        language=kit.language,
        duration_min=kit.duration_min,
        modes=kit.modes or ["voice", "audio_low", "text", "async"],
        competencies=[
            CompetencyDoc(
                id=c.id,
                name_fa=c.name_fa,
                name_en=c.name_en,
                anchors={k: Anchor(**v) for k, v in c.anchors.items()},
                weight=c.weight,
            )
            for c in comps
        ],
        questions=[
            QuestionDoc(
                id=q.id,
                competency_id=q.competency_id,
                text_fa=q.text_fa,
                text_en=q.text_en,
                type=q.type,
                time_limit_sec=q.time_limit_sec,
                max_probes=q.max_probes,
                probes=[ProbeDoc(**p) for p in q.probes],
            )
            for q in questions
        ],
    )


async def save_doc(session: AsyncSession, kit: Kit, doc: KitDoc) -> list[Any]:
    """Replace the kit's competencies and questions with ``doc`` and lint every question."""
    await session.execute(delete(Question).where(Question.kit_id == kit.id))
    await session.execute(delete(Competency).where(Competency.kit_id == kit.id))
    for index, c in enumerate(doc.competencies):
        session.add(
            Competency(
                id=c.id,
                tenant_id=kit.tenant_id,
                kit_id=kit.id,
                position=index,
                name_fa=c.name_fa,
                name_en=c.name_en,
                anchors={k: v.model_dump() for k, v in c.anchors.items()},
                weight=c.weight,
            )
        )
    findings = lint_doc(doc)
    per_question = {
        q.id: lint_status([f for f in findings if f.question_id == q.id]) for q in doc.questions
    }
    for index, q in enumerate(doc.questions):
        session.add(
            Question(
                id=q.id,
                tenant_id=kit.tenant_id,
                kit_id=kit.id,
                competency_id=q.competency_id,
                position=index,
                text_fa=q.text_fa,
                text_en=q.text_en,
                type=q.type,
                time_limit_sec=q.time_limit_sec,
                max_probes=q.max_probes,
                probes=[p.model_dump() for p in q.probes],
                lint_status=per_question[q.id],
            )
        )
    kit.language = doc.language
    kit.duration_min = doc.duration_min
    kit.modes = list(doc.modes)
    kit.version += 1
    await session.flush()
    return findings


async def create_kit(
    session: AsyncSession,
    *,
    tenant_id: str,
    title: str,
    doc: KitDoc,
    source: str,
    created_by: str | None,
    role: str | None = None,
) -> Kit:
    kit = Kit(
        id=new_id("kit"),
        tenant_id=tenant_id,
        title=title,
        language=doc.language,
        modes=list(doc.modes),
        status="draft",
        duration_min=doc.duration_min,
        source=source,
        role=role,
        created_by=created_by,
    )
    session.add(kit)
    await session.flush()
    await save_doc(session, kit, doc)
    return kit


def fresh_ids(doc: KitDoc) -> KitDoc:
    """Copy a document with new competency, question and probe ids (a template or a duplicate)."""
    cmap = {c.id: new_id("cmp") for c in doc.competencies}
    return doc.model_copy(
        update={
            "competencies": [c.model_copy(update={"id": cmap[c.id]}) for c in doc.competencies],
            "questions": [
                q.model_copy(
                    update={
                        "id": new_id("q"),
                        "competency_id": cmap[q.competency_id],
                        "probes": [p.model_copy(update={"id": new_id("p")}) for p in q.probes],
                    }
                )
                for q in doc.questions
            ],
        }
    )


def role_doc(role_key: str, *, duration_min: int = 15, language: str = "fa") -> KitDoc:
    role = next((r for r in ROLES if r.key == role_key), None)
    if role is None:
        raise not_found("Kit template not found")
    doc = fresh_ids(doc_from_role(role, id_prefix=role.key))
    doc = trim_to_duration(doc, duration_min)
    return doc.model_copy(update={"language": "en" if language == "en" else "fa"})


def lint_view(findings: list[Any]) -> dict[str, Any]:
    return {
        "status": lint_status(findings),
        "blocking": [f.as_dict() for f in findings if f.severity == "blocking"],
        "warnings": [f.as_dict() for f in findings if f.severity == "warning"],
    }


async def publish(session: AsyncSession, kit: Kit, principal: Principal | None) -> KitVersion:
    """Freeze the draft into a KitVersion: lint (blocking stops it), validate, hash, number."""
    doc = await load_doc(session, kit)
    findings = lint_doc(doc)
    if any(f.severity == "blocking" for f in findings):
        raise Problem(
            422,
            "lint-blocking-issues",
            "Blocking fairness issues",
            findings=[f.as_dict() for f in findings if f.severity == "blocking"],
        )
    problems = validate_for_publish(doc)
    if problems:
        raise Problem(422, "kit-incomplete", "The kit is not complete", problems=problems)
    questions, rubric = snapshot(doc)
    digest = content_hash(doc.language, doc.duration_min, questions, rubric)
    existing = await session.scalar(
        select(KitVersion).where(KitVersion.kit_id == kit.id, KitVersion.content_hash == digest)
    )
    if existing is not None:  # nothing changed since the last version: the same version stands
        kit.current_version_id = existing.id
        kit.status = "published"
        return existing
    number = (
        await session.scalar(
            select(func.max(KitVersion.version)).where(KitVersion.kit_id == kit.id)
        )
    ) or 0
    speech = get_settings().speech_enabled
    version = KitVersion(
        id=new_id("kv"),
        tenant_id=kit.tenant_id,
        kit_id=kit.id,
        version=number + 1,
        content_hash=digest,
        title=kit.title,
        language=doc.language,
        duration_min=doc.duration_min,
        modes=list(doc.modes),
        questions_json=questions,
        rubric_json=rubric,
        probe_audio_keys={},
        audio_status="pending" if speech else "not_required",
        published_at=now(),
        published_by=principal.sub if principal else None,
    )
    session.add(version)
    await session.flush()
    kit.current_version_id = version.id
    kit.status = "publishing" if speech else "published"
    audit(
        session,
        principal,
        tenant_id=kit.tenant_id,
        action="kit.published",
        target=kit.id,
        details={"version": version.version, "hash": digest},
    )
    return version


async def reopen(session: AsyncSession, kit: Kit) -> Kit:
    """Edit a published kit: it becomes a draft again; the next publish is a new version while
    rounds on the old version keep it."""
    if kit.status == "archived":
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    kit.status = "draft"
    kit.version += 1
    return kit


async def current_version(session: AsyncSession, kit: Kit) -> KitVersion:
    if kit.current_version_id is None or kit.status not in {"published", "publishing"}:
        raise Problem(409, "kit-not-published", "This kit is not published yet")
    version = await session.get(KitVersion, kit.current_version_id)
    if version is None:
        raise Problem(409, "kit-not-published", "This kit is not published yet")
    return version


async def ensure_templates(session: AsyncSession) -> int:
    """Create or refresh the twelve practice templates (and their locked kit versions) owned by
    Resana. Idempotent: an unchanged template keeps its version."""
    changed = 0
    for role in ROLES:
        doc = doc_from_role(role, id_prefix=role.key)
        questions, rubric = snapshot(doc)
        digest = content_hash("fa", 15, questions, rubric)
        kit_id = f"kit_tpl_{role.key}"
        kit = await session.get(Kit, kit_id)
        if kit is None:
            kit = Kit(
                id=kit_id,
                tenant_id=PLATFORM_TENANT,
                title=role.title_en,
                language="fa",
                modes=["voice", "audio_low", "text", "async"],
                status="published",
                duration_min=15,
                source="template",
                role=role.key,
            )
            session.add(kit)
        version = await session.scalar(
            select(KitVersion).where(KitVersion.kit_id == kit_id, KitVersion.content_hash == digest)
        )
        if version is None:
            number = (
                await session.scalar(
                    select(func.max(KitVersion.version)).where(KitVersion.kit_id == kit_id)
                )
            ) or 0
            version = KitVersion(
                id=f"kv_tpl_{role.key}_{number + 1}",
                tenant_id=PLATFORM_TENANT,
                kit_id=kit_id,
                version=number + 1,
                content_hash=digest,
                title=role.title_en,
                language="fa",
                duration_min=15,
                modes=["voice", "audio_low", "text", "async"],
                questions_json=questions,
                rubric_json=rubric,
                probe_audio_keys={},
                audio_status="not_required",
                published_at=now(),
                published_by="sohbat",
            )
            session.add(version)
            changed += 1
        kit.current_version_id = version.id
        template_id = f"tpl_{role.key}"
        template = await session.get(PracticeTemplate, template_id)
        if template is None:
            template = PracticeTemplate(
                id=template_id,
                tenant_id=PLATFORM_TENANT,
                role=role.key,
                title_fa=role.title_fa,
                title_en=role.title_en,
                language="both",
                type=role.type,
                duration_min=15,
                kit_version_id=version.id,
                status="published",
                summary_fa=role.summary_fa,
                summary_en=role.summary_en,
            )
            session.add(template)
        else:
            template.kit_version_id = version.id
            template.title_fa, template.title_en = role.title_fa, role.title_en
            template.summary_fa, template.summary_en = role.summary_fa, role.summary_en
    await session.flush()
    return changed


async def bank_lint(item: QuestionBankItem) -> None:
    findings = []
    followups = [p.get(field, "") for p in item.probes for field in ("text_fa", "text_en")]
    for text in (item.text_fa, item.text_en, *followups):
        findings.extend(lint_text(text or "", question_id=item.id))
    item.lint_status = lint_status(findings)
    item.lint_findings = [f.as_dict() for f in findings]
