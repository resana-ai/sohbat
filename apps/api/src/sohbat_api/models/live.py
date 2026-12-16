"""The human interview assistant: live sessions, participants' consents and scorecards."""

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sohbat_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class LiveSession(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "live_sessions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # lv_…
    session_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    kit_version_id: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200), default="")
    interviewer_id: Mapped[str | None] = mapped_column(String(40), default=None)
    candidate_name_enc: Mapped[str | None] = mapped_column(Text, default=None)
    scheduled_at: Mapped[datetime | None] = mapped_column(default=None)
    room_url: Mapped[str] = mapped_column(String(300), default="")
    source: Mapped[str] = mapped_column(String(10), default="room")  # room|in_person|upload
    external_ref: Mapped[str | None] = mapped_column(String(120), default=None, index=True)
    status: Mapped[str] = mapped_column(
        String(10), default="scheduled"
    )  # scheduled|live|ended|cancelled
    language: Mapped[str] = mapped_column(String(2), default="fa")
    started_at: Mapped[datetime | None] = mapped_column(default=None)
    ended_at: Mapped[datetime | None] = mapped_column(default=None)
    covered: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)  # question id → covered
    summary: Mapped[str | None] = mapped_column(Text, default=None)
    upload_file_id: Mapped[str | None] = mapped_column(String(80), default=None)
    notes_enc: Mapped[str | None] = mapped_column(Text, default=None)


class LiveParticipant(Base, TenantMixin, TimestampMixin):
    """Everyone present consents on their own device before transcription starts."""

    __tablename__ = "live_participants"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # lpt_…
    live_session_id: Mapped[str] = mapped_column(String(40), index=True)
    role: Mapped[str] = mapped_column(String(12))  # candidate | interviewer | observer
    user_id: Mapped[str | None] = mapped_column(String(40), default=None)
    name_enc: Mapped[str | None] = mapped_column(Text, default=None)
    phone_enc: Mapped[str | None] = mapped_column(Text, default=None)
    consent_token_hash: Mapped[str | None] = mapped_column(String(64), default=None, unique=True)
    consent_status: Mapped[str] = mapped_column(
        String(10), default="pending"
    )  # pending|granted|declined
    consent_at: Mapped[datetime | None] = mapped_column(default=None)
    otp_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    sent_count: Mapped[int] = mapped_column(Integer, default=0)


class ScorecardDraft(Base, TenantMixin, TimestampMixin):
    __tablename__ = "scorecard_drafts"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # sc_…
    live_session_id: Mapped[str] = mapped_column(String(40), unique=True)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="draft")  # draft | submitted
    source: Mapped[str] = mapped_column(String(10), default="rules")
    edited_by: Mapped[str | None] = mapped_column(String(40), default=None)
    submitted_by: Mapped[str | None] = mapped_column(String(40), default=None)
    submitted_at: Mapped[datetime | None] = mapped_column(default=None)
    decision: Mapped[str | None] = mapped_column(String(8), default=None)
