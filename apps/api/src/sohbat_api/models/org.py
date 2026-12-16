"""Organisation settings and background-work tables (evaluation queue, metering, Eval runs)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, Float, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sohbat_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class OrgSettings(Base, TimestampMixin, VersionMixin):
    __tablename__ = "org_settings"

    tenant_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    recording_retention_days: Mapped[int] = mapped_column(Integer, default=90)
    report_retention_days: Mapped[int] = mapped_column(Integer, default=365)
    default_language: Mapped[str] = mapped_column(String(2), default="fa")
    allowed_modes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    default_deadline_days: Mapped[int] = mapped_column(Integer, default=5)
    disclosure_text: Mapped[str] = mapped_column(Text, default="")  # an addition, never a removal
    alt_path_contact: Mapped[str] = mapped_column(String(200), default="")
    quiet_hours: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=lambda: {"start": "22:00", "end": "08:00"}
    )
    review_reminder_hours: Mapped[int] = mapped_column(Integer, default=72)
    monthly_spend_cap: Mapped[int | None] = mapped_column(
        BigInteger, default=None
    )  # rials; None = off
    company_name: Mapped[str] = mapped_column(String(200), default="")
    new_report_notice: Mapped[bool] = mapped_column(Boolean, default=True)


class EvaluationJob(Base, TenantMixin, TimestampMixin):
    """Work for the evaluator: a transactional queue (the event is published for others)."""

    __tablename__ = "evaluation_jobs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # job_…
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # report|practice_feedback|reeval|scorecard
    competency_id: Mapped[str | None] = mapped_column(
        String(40), default=None
    )  # reeval: just this one
    status: Mapped[str] = mapped_column(
        String(10), default="queued"
    )  # queued|running|done|failed|dead
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(default=None)
    locked_at: Mapped[datetime | None] = mapped_column(default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    finished_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (
        Index("ix_eval_jobs_queue", "status", "next_attempt_at"),
        Index(
            "uq_eval_job_pending",
            "session_id",
            "kind",
            "competency_id",
            unique=True,
            postgresql_where="status IN ('queued', 'running')",
        ),
    )


class UsageLedger(Base, TenantMixin, TimestampMixin):
    """One row per completed AI interview: reported to billing exactly once (idempotency key =
    the session id)."""

    __tablename__ = "usage_ledger"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # usg_…
    session_id: Mapped[str] = mapped_column(String(40), unique=True)
    metric: Mapped[str] = mapped_column(String(40), default="ai_interviews")
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    reported_at: Mapped[datetime | None] = mapped_column(default=None)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    period: Mapped[str] = mapped_column(String(7), default="")  # YYYY-MM (UTC)


class EvalRun(Base, TimestampMixin):
    """Result of running a prompt's golden set (ops: ``GET /v1/ops/eval-runs``)."""

    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # evr_…
    prompt: Mapped[str] = mapped_column(String(120), index=True)
    prompt_version: Mapped[str] = mapped_column(String(120))
    mode: Mapped[str] = mapped_column(String(10))  # model | rules
    cases: Mapped[int] = mapped_column(Integer)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    thresholds: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    passed: Mapped[bool] = mapped_column(Boolean, default=False)


class FairnessSnapshot(Base, TenantMixin, TimestampMixin):
    """Weekly aggregate of "moved on" ratios by mode, language and network profile (≥ 20 people)."""

    __tablename__ = "fairness_snapshots"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # fsn_…
    interview_id: Mapped[str] = mapped_column(String(40), index=True)
    week: Mapped[str] = mapped_column(String(10))
    groups: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    alert: Mapped[bool] = mapped_column(Boolean, default=False)
    min_ratio: Mapped[float | None] = mapped_column(Float, default=None)

    __table_args__ = (UniqueConstraint("interview_id", "week", name="uq_fairness_week"),)
