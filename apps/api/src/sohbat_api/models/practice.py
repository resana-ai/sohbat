"""Practice: plans, per-answer feedback, progress and user settings."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sohbat_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class PracticePlan(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "practice_plans"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # plan_…
    user_id: Mapped[str] = mapped_column(String(40), index=True)
    template_id: Mapped[str | None] = mapped_column(String(40), default=None)
    interview_date: Mapped[datetime] = mapped_column()  # UTC; shown in the Jalali calendar
    daily_minutes: Mapped[int] = mapped_column(Integer, default=15)
    free_weekdays: Mapped[list[int]] = mapped_column(
        JSONB, default=list
    )  # 0 = Saturday … 6 = Friday
    focus_competencies: Mapped[list[str]] = mapped_column(JSONB, default=list)
    days: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # the schedule
    channel: Mapped[str] = mapped_column(String(10), default="email")
    reminder_time: Mapped[str] = mapped_column(String(5), default="18:00")
    status: Mapped[str] = mapped_column(String(10), default="active")  # active|paused|closed
    unanswered_reminders: Mapped[int] = mapped_column(Integer, default=0)
    last_reminded_on: Mapped[date | None] = mapped_column(Date, default=None)
    followup_sent: Mapped[bool] = mapped_column(Boolean, default=False)


class PracticeFeedback(Base, TenantMixin, TimestampMixin):
    """Feedback on one answer of a practice session (self-only, spec §7)."""

    __tablename__ = "practice_feedback"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # pf_…
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    question_id: Mapped[str] = mapped_column(String(40))
    competency_key: Mapped[str] = mapped_column(String(60))  # stable across templates (name_en)
    competency_name_fa: Mapped[str] = mapped_column(String(120), default="")
    competency_name_en: Mapped[str] = mapped_column(String(120), default="")
    score: Mapped[int | None] = mapped_column(Integer, default=None)  # practice score, 1..4
    quotes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    strengths: Mapped[list[str]] = mapped_column(JSONB, default=list)
    improvements: Mapped[list[str]] = mapped_column(JSONB, default=list)
    better_answer: Mapped[str | None] = mapped_column(Text, default=None)
    ask_for_detail: Mapped[bool] = mapped_column(Boolean, default=False)
    star_coverage: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)  # pace, fillers: self only
    source: Mapped[str] = mapped_column(String(10), default="rules")  # model | rules
    session_at: Mapped[datetime | None] = mapped_column(default=None)


class PracticeRating(Base, TenantMixin, TimestampMixin):
    __tablename__ = "practice_ratings"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # prt_…
    session_id: Mapped[str] = mapped_column(String(40))
    user_id: Mapped[str] = mapped_column(String(40))
    rating: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(String(400), default=None)

    __table_args__ = (UniqueConstraint("session_id", "user_id", name="uq_rating_once"),)


class UserSettings(Base, TenantMixin, TimestampMixin):
    __tablename__ = "user_settings"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # = user id
    practice_audio_keep_days: Mapped[int] = mapped_column(Integer, default=1)  # 1 or 30
    plan_reminder_channel: Mapped[str | None] = mapped_column(String(10), default=None)
    model_improvement_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    locale: Mapped[str] = mapped_column(String(2), default="fa")
    practice_quota_used: Mapped[float] = mapped_column(Float, default=0.0)
    quota_month: Mapped[str] = mapped_column(String(7), default="")  # YYYY-MM (UTC)
