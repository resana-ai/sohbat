"""The content of a kit as one validated document, its immutable snapshot and its hash.

``KitDoc`` is what the kit builder edits, what a role template or an AI draft produces, and what
``publish`` freezes into a ``KitVersion``. The rubric of a competency has a behavioural criterion
for each of the levels 1 to 4 (spec §3 "Kit مصاحبه").
"""

import hashlib
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from sohbat_api.domain.lint import Finding, lint_question
from sohbat_api.domain.role_templates import (
    GENERIC_PROBES,
    LEVELS_BEHAVIORAL,
    LEVELS_TECHNICAL,
    CompDef,
    RoleDef,
)

QuestionType = Literal["behavioral", "technical", "situational"]
Mode = Literal["voice", "audio_low", "text", "async"]


def _all_modes() -> list[Mode]:
    return ["voice", "audio_low", "text", "async"]


MAX_PROBES_PER_QUESTION = 4
MAX_PROBES_IN_SESSION = 2


class Anchor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fa: str = Field(min_length=1, max_length=600)
    en: str = Field(min_length=1, max_length=600)


class ProbeDoc(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=40)
    text_fa: str = Field(min_length=1, max_length=400)
    text_en: str = Field(default="", max_length=400)


class CompetencyDoc(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=40)
    name_fa: str = Field(min_length=1, max_length=120)
    name_en: str = Field(default="", max_length=120)
    anchors: dict[str, Anchor]
    weight: int = Field(default=1, ge=1, le=5)

    @field_validator("anchors")
    @classmethod
    def _four_levels(cls, value: dict[str, Anchor]) -> dict[str, Anchor]:
        if sorted(value) != ["1", "2", "3", "4"]:
            raise ValueError("a rubric needs a behavioural criterion for each level 1, 2, 3 and 4")
        return value


class QuestionDoc(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=40)
    competency_id: str
    text_fa: str = Field(min_length=3, max_length=800)
    text_en: str = Field(default="", max_length=800)
    type: QuestionType = "behavioral"
    time_limit_sec: int = Field(default=120, ge=30, le=600)
    max_probes: int = Field(default=2, ge=0, le=MAX_PROBES_IN_SESSION)
    probes: list[ProbeDoc] = Field(default_factory=list, max_length=MAX_PROBES_PER_QUESTION)
    bank_item_id: str | None = None


class KitDoc(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["fa", "en"] = "fa"
    duration_min: int = Field(default=15, ge=5, le=60)
    modes: list[Mode] = Field(default_factory=_all_modes)
    competencies: list[CompetencyDoc] = Field(default_factory=list, max_length=12)
    questions: list[QuestionDoc] = Field(default_factory=list, max_length=20)

    def text_of(self, question: QuestionDoc, language: str | None = None) -> str:
        language = language or self.language
        return (question.text_en or question.text_fa) if language == "en" else question.text_fa


def validate_for_publish(doc: KitDoc) -> list[str]:
    """Reasons a kit cannot be published yet (empty list = it can), spec §3 limits."""
    problems: list[str] = []
    if not 3 <= len(doc.competencies) <= 8:
        problems.append("a kit needs between 3 and 8 competencies")
    if not 4 <= len(doc.questions) <= 12:
        problems.append("a kit needs between 4 and 12 questions")
    known = {c.id for c in doc.competencies}
    problems.extend(
        f"question {q.id} points at an unknown competency"
        for q in doc.questions
        if q.competency_id not in known
    )
    covered = {q.competency_id for q in doc.questions}
    problems.extend(
        f"competency {c.id} has no question" for c in doc.competencies if c.id not in covered
    )
    if len({q.id for q in doc.questions}) != len(doc.questions):
        problems.append("question ids must be unique")
    return problems


def lint_doc(doc: KitDoc) -> list[Finding]:
    out: list[Finding] = []
    for question in doc.questions:
        out.extend(
            lint_question(
                question.id,
                question.text_fa,
                question.text_en,
                probes=[t for p in question.probes for t in (p.text_fa, p.text_en)],
            )
        )
    return out


def snapshot(doc: KitDoc) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(questions_json, rubric_json) as frozen into a KitVersion: ordered, self-contained."""
    questions = [
        {
            "id": q.id,
            "order": index + 1,
            "competency_id": q.competency_id,
            "text_fa": q.text_fa,
            "text_en": q.text_en,
            "type": q.type,
            "time_limit_sec": q.time_limit_sec,
            "max_probes": min(q.max_probes, MAX_PROBES_IN_SESSION),
            "probes": [p.model_dump() for p in q.probes],
        }
        for index, q in enumerate(doc.questions)
    ]
    rubric = [
        {
            "id": c.id,
            "name_fa": c.name_fa,
            "name_en": c.name_en,
            "weight": c.weight,
            "anchors": {k: v.model_dump() for k, v in sorted(c.anchors.items())},
        }
        for c in doc.competencies
    ]
    return questions, rubric


def content_hash(
    language: str, duration_min: int, questions: list[dict[str, Any]], rubric: list[dict[str, Any]]
) -> str:
    body = json.dumps(
        {
            "language": language,
            "duration_min": duration_min,
            "questions": questions,
            "rubric": rubric,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return "sha256:" + hashlib.sha256(body.encode()).hexdigest()


def anchors_for(comp: CompDef, *, technical: bool) -> dict[str, Anchor]:
    levels = LEVELS_TECHNICAL if technical else LEVELS_BEHAVIORAL
    out: dict[str, Anchor] = {}
    for level, (fa, en) in levels.items():
        if level >= 3:
            out[str(level)] = Anchor(
                fa=f"{fa}؛ نشانه‌ی این شایستگی: {comp.focus_fa}.",
                en=f"{en}. Marks of this competency: {comp.focus_en}.",
            )
        else:
            out[str(level)] = Anchor(fa=fa, en=en)
    return out


def generic_probes() -> list[ProbeDoc]:
    return [ProbeDoc(id=i, text_fa=fa, text_en=en) for i, fa, en in GENERIC_PROBES]


def doc_from_role(role: RoleDef, *, id_prefix: str, duration_min: int = 15) -> KitDoc:
    """A role template as a KitDoc with deterministic ids (``<prefix>_<competency key>``)."""
    technical_keys = {q.comp for q in role.questions if q.type == "technical"}
    competencies = [
        CompetencyDoc(
            id=f"cmp_{id_prefix}_{c.key}",
            name_fa=c.fa,
            name_en=c.en,
            anchors=anchors_for(c, technical=c.key in technical_keys and role.type != "behavioral"),
        )
        for c in role.comps
    ]
    questions: list[QuestionDoc] = []
    for index, q in enumerate(role.questions, start=1):
        qid = f"q_{id_prefix}_{index}"
        probes = [
            ProbeDoc(id=f"p_{id_prefix}_{index}a", text_fa=q.probe_fa, text_en=q.probe_en),
            *generic_probes(),
        ]
        questions.append(
            QuestionDoc(
                id=qid,
                competency_id=f"cmp_{id_prefix}_{q.comp}",
                text_fa=q.fa,
                text_en=q.en,
                type=q.type,
                time_limit_sec=150 if q.type != "technical" else 180,
                probes=probes,
            )
        )
    return KitDoc(
        language="fa", duration_min=duration_min, competencies=competencies, questions=questions
    )


def trim_to_duration(doc: KitDoc, duration_min: int) -> KitDoc:
    """The first N questions that fit the length, keeping every competency covered."""
    target = max(4, min(len(doc.questions), duration_min // 3))
    chosen: list[QuestionDoc] = []
    seen: set[str] = set()
    for q in doc.questions:  # first pass: one question per competency
        if q.competency_id not in seen and len(chosen) < target:
            chosen.append(q)
            seen.add(q.competency_id)
    for q in doc.questions:
        if q not in chosen and len(chosen) < target:
            chosen.append(q)
    chosen.sort(key=lambda q: doc.questions.index(q))
    used = {q.competency_id for q in chosen}
    return doc.model_copy(
        update={
            "duration_min": duration_min,
            "questions": chosen,
            "competencies": [c for c in doc.competencies if c.id in used],
        }
    )
