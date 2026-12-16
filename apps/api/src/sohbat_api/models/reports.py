"""Evidence-based reports, human reviews and their scores."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sohbat_api.db import Base, TenantMixin, TimestampMixin


class Report(Base, TenantMixin, TimestampMixin):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # rep_…
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    interview_id: Mapped[str | None] = mapped_column(String(40), default=None)
    rubric_version: Mapped[str] = mapped_column(String(100))  # kit hash + ".r<n>" after corrections
    status: Mapped[str] = mapped_column(
        String(12), default="draft"
    )  # draft|ready|reviewed|superseded
    needs_human_review: Mapped[bool] = mapped_column(Boolean, default=True)  # always true
    prompt_version: Mapped[str | None] = mapped_column(String(120), default=None)
    model_route: Mapped[str] = mapped_column(String(80), default="rules")  # "rules" or Core's route
    scoring_mode: Mapped[str] = mapped_column(String(10), default="rules")  # model | rules
    summary: Mapped[str] = mapped_column(Text, default="")
    flags: Mapped[list[str]] = mapped_column(
        JSONB, default=list
    )  # injection_attempt|asr_low_quality
    asr_quality: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    revision: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (UniqueConstraint("session_id", "rubric_version", name="uq_report_rubric"),)


class CompetencyScore(Base, TenantMixin):
    __tablename__ = "competency_scores"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # cs_…
    report_id: Mapped[str] = mapped_column(String(40), index=True)
    competency_id: Mapped[str] = mapped_column(String(40))
    score: Mapped[int | None] = mapped_column(Integer, default=None)  # 1..4; None = insufficient
    insufficient_evidence: Mapped[bool] = mapped_column(Boolean, default=False)
    rationale: Mapped[str] = mapped_column(Text, default="")


class Evidence(Base, TenantMixin):
    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # evd_…
    report_id: Mapped[str] = mapped_column(String(40), index=True)
    competency_id: Mapped[str] = mapped_column(String(40))
    segment_id: Mapped[str | None] = mapped_column(String(40), default=None)
    quote: Mapped[str] = mapped_column(Text)
    start_ms: Mapped[int] = mapped_column(BigInteger)
    end_ms: Mapped[int] = mapped_column(BigInteger)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)


class Review(Base, TenantMixin):
    """A human's review and decision; append-only history (the newest row is current)."""

    __tablename__ = "reviews"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # rev_…
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    report_id: Mapped[str] = mapped_column(String(40))
    reviewer_id: Mapped[str] = mapped_column(String(40))
    final_scores: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # score + reason
    notes: Mapped[str | None] = mapped_column(Text, default=None)
    decision: Mapped[str] = mapped_column(String(8))  # advance | hold | decline
    decided_at: Mapped[datetime] = mapped_column()
    for_candidate_request: Mapped[str | None] = mapped_column(String(40), default=None)
