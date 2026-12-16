"""Interview rounds, invitations, public links, alternative-path and human-review requests."""

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sohbat_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class Interview(Base, TenantMixin, TimestampMixin, VersionMixin):
    """A round of AI interviews for one role, on one locked KitVersion."""

    __tablename__ = "interviews"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # int_…
    kit_version_id: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(2), default="fa")
    duration_min: Mapped[int] = mapped_column(Integer, default=15)
    status: Mapped[str] = mapped_column(String(12), default="open")  # open | closed
    deadline_days: Mapped[int] = mapped_column(Integer, default=5)
    allowed_modes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    public_link_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=90)
    alt_path_contact: Mapped[str] = mapped_column(String(200))
    about_text: Mapped[str] = mapped_column(Text, default="")  # "about us" the AI may quote
    notice_text: Mapped[str] = mapped_column(
        Text, default=""
    )  # the org's addition to the disclosure
    company_name: Mapped[str] = mapped_column(String(200), default="")
    external_ref: Mapped[str | None] = mapped_column(String(120), default=None)
    created_by: Mapped[str | None] = mapped_column(String(40), default=None)
    closed_at: Mapped[datetime | None] = mapped_column(default=None)


class PublicLink(Base, TenantMixin, TimestampMixin):
    __tablename__ = "public_links"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # pln_…
    interview_id: Mapped[str] = mapped_column(
        ForeignKey("interviews.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    token_enc: Mapped[str] = mapped_column(Text)  # recruiters can copy the link again
    max_sessions: Mapped[int] = mapped_column(Integer, default=500)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    rotated_at: Mapped[datetime | None] = mapped_column(default=None)
    status: Mapped[str] = mapped_column(String(10), default="active")  # active | rotated | closed


class Invitation(Base, TenantMixin, TimestampMixin):
    __tablename__ = "invitations"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # sinv_…
    interview_id: Mapped[str] = mapped_column(
        ForeignKey("interviews.id", ondelete="CASCADE"), index=True
    )
    candidate_name_enc: Mapped[str] = mapped_column(Text)
    phone_enc: Mapped[str | None] = mapped_column(Text, default=None)
    email_enc: Mapped[str | None] = mapped_column(Text, default=None)
    resana_user_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    contact_hmac: Mapped[str] = mapped_column(String(64))
    external_ref: Mapped[str | None] = mapped_column(String(120), default=None, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    token_enc: Mapped[str | None] = mapped_column(Text, default=None)  # reminders and resume links
    channel: Mapped[str] = mapped_column(String(10), default="link")
    source: Mapped[str] = mapped_column(String(12), default="invite")  # invite|public_link|preview
    expires_at: Mapped[datetime] = mapped_column()
    # created|sent|opened|in_progress|interrupted|completed|expired|revoked|withdrawn|paused_alt
    status: Mapped[str] = mapped_column(String(14), default="created")
    reminders_sent: Mapped[int] = mapped_column(Integer, default=0)
    resume_count: Mapped[int] = mapped_column(Integer, default=0)
    last_sent_at: Mapped[datetime | None] = mapped_column(default=None)
    delivery: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # send history
    paused_at: Mapped[datetime | None] = mapped_column(default=None)
    created_by: Mapped[str | None] = mapped_column(String(40), default=None)

    __table_args__ = (
        # one active invitation per person per round (spec §5 "constraints")
        Index(
            "uq_invitation_contact",
            "interview_id",
            "contact_hmac",
            unique=True,
            postgresql_where=text("status NOT IN ('revoked', 'expired', 'withdrawn')"),
        ),
        Index("ix_invitation_status", "tenant_id", "interview_id", "status"),
    )


class AlternativeRequest(Base, TenantMixin, TimestampMixin):
    __tablename__ = "alternative_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # alt_…
    invitation_id: Mapped[str] = mapped_column(
        ForeignKey("invitations.id", ondelete="CASCADE"), index=True
    )
    interview_id: Mapped[str] = mapped_column(String(40))
    preferred_contact_enc: Mapped[str | None] = mapped_column(Text, default=None)
    note_enc: Mapped[str | None] = mapped_column(Text, default=None)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open|offered|closed
    resolution: Mapped[str | None] = mapped_column(
        String(20), default=None
    )  # human|ai_path_kept|other
    resolved_by: Mapped[str | None] = mapped_column(String(40), default=None)
    resolved_at: Mapped[datetime | None] = mapped_column(default=None)


class HumanReviewRequest(Base, TenantMixin, TimestampMixin):
    __tablename__ = "human_review_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # hrr_…
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    requested_by: Mapped[str | None] = mapped_column(String(40), default=None)
    status: Mapped[str] = mapped_column(String(8), default="open")  # open | done
    reviewer_id: Mapped[str | None] = mapped_column(String(40), default=None)
    outcome: Mapped[str | None] = mapped_column(Text, default=None)
    due_at: Mapped[datetime | None] = mapped_column(default=None)

    __table_args__ = (UniqueConstraint("session_id", "requested_by", name="uq_hrr_once"),)
