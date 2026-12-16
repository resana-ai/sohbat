"""Kits (interview templates), their immutable versions, the question bank and practice templates."""

from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sohbat_api.db import Base, TenantMixin, TimestampMixin, VersionMixin

PLATFORM_TENANT = "sohbat"  # rows owned by Resana itself (practice templates and their kits)


class Kit(Base, TenantMixin, TimestampMixin, VersionMixin):
    """A role's interview. Editable only while ``draft``; publishing makes a KitVersion."""

    __tablename__ = "kits"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # kit_…
    title: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2), default="fa")  # fa | en
    modes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(
        String(16), default="draft"
    )  # draft|publishing|published|archived
    current_version_id: Mapped[str | None] = mapped_column(String(40), default=None)
    duration_min: Mapped[int] = mapped_column(Integer, default=15)
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual|template|bank|jd
    role: Mapped[str | None] = mapped_column(String(80), default=None)
    created_by: Mapped[str | None] = mapped_column(String(40), default=None)
    archived_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (Index("ix_kits_tenant_status", "tenant_id", "status"),)


class Competency(Base, TenantMixin):
    __tablename__ = "competencies"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # cmp_…
    kit_id: Mapped[str] = mapped_column(ForeignKey("kits.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    name_fa: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[str] = mapped_column(String(120))
    # {"1": {"fa": "...", "en": "..."}, ... "4": {...}}: the behavioural criterion of each level
    anchors: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    weight: Mapped[int] = mapped_column(Integer, default=1)


class Question(Base, TenantMixin):
    __tablename__ = "questions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # q_…
    kit_id: Mapped[str] = mapped_column(ForeignKey("kits.id", ondelete="CASCADE"), index=True)
    competency_id: Mapped[str] = mapped_column(String(40))
    position: Mapped[int] = mapped_column(Integer, default=0)
    text_fa: Mapped[str] = mapped_column(Text)
    text_en: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(16), default="behavioral")
    time_limit_sec: Mapped[int] = mapped_column(Integer, default=120)
    max_probes: Mapped[int] = mapped_column(Integer, default=2)
    # approved follow-ups: [{"id": "p_…", "text_fa": "...", "text_en": "..."}] (at most four)
    probes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    lint_status: Mapped[str] = mapped_column(String(10), default="clear")


class KitVersion(Base, TenantMixin):
    """Immutable snapshot every session points to (spec §10.3)."""

    __tablename__ = "kit_versions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # kv_…
    kit_id: Mapped[str] = mapped_column(String(40), index=True)
    version: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(80))  # sha256:…
    title: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2))
    duration_min: Mapped[int] = mapped_column(Integer, default=15)
    modes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    questions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    rubric_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    probe_audio_keys: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    audio_status: Mapped[str] = mapped_column(String(16), default="not_required")
    published_at: Mapped[datetime] = mapped_column()
    published_by: Mapped[str | None] = mapped_column(String(40), default=None)

    __table_args__ = (
        UniqueConstraint("kit_id", "version", name="uq_kit_version"),
        UniqueConstraint("kit_id", "content_hash", name="uq_kit_hash"),
    )


class QuestionBankItem(Base, TenantMixin, TimestampMixin):
    __tablename__ = "question_bank_items"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # qb_…
    competency_name: Mapped[str] = mapped_column(String(120))
    text_fa: Mapped[str] = mapped_column(Text)
    text_en: Mapped[str] = mapped_column(Text, default="")
    type: Mapped[str] = mapped_column(String(16), default="behavioral")
    probes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    lint_status: Mapped[str] = mapped_column(String(10), default="clear")  # clear|warning|blocked
    lint_findings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class PracticeTemplate(Base, TenantMixin, TimestampMixin):
    """A role template owned by Resana; its kit version is Resana's too (tenant ``sohbat``)."""

    __tablename__ = "practice_templates"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # tpl_…
    role: Mapped[str] = mapped_column(String(40))
    title_fa: Mapped[str] = mapped_column(String(160))
    title_en: Mapped[str] = mapped_column(String(160))
    language: Mapped[str] = mapped_column(String(8), default="both")  # fa | en | both
    type: Mapped[str] = mapped_column(String(16))  # behavioral | technical | mixed
    duration_min: Mapped[int] = mapped_column(Integer, default=15)
    kit_version_id: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(12), default="published")
    summary_fa: Mapped[str] = mapped_column(Text, default="")
    summary_en: Mapped[str] = mapped_column(Text, default="")
