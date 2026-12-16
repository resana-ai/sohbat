"""Sessions (practice, AI interview, live), their transcript, recordings and consents."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, Float, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from sohbat_api.db import Base, TenantMixin, TimestampMixin

OPEN_STATUSES = ("live", "reconnecting", "interrupted")


class Session(Base, TenantMixin, TimestampMixin):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ses_…
    type: Mapped[str] = mapped_column(String(14))  # practice | ai_interview | live
    kit_version_id: Mapped[str] = mapped_column(String(40))
    interview_id: Mapped[str | None] = mapped_column(String(40), default=None)
    invitation_id: Mapped[str | None] = mapped_column(String(40), default=None)
    user_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    external_ref: Mapped[str | None] = mapped_column(String(120), default=None, index=True)
    language: Mapped[str] = mapped_column(String(2), default="fa")
    mode: Mapped[str] = mapped_column(String(10), default="text")  # voice|audio_low|text|async
    # waiting|live|reconnecting|interrupted|completed|partial|evaluated|voided|withdrawn
    status: Mapped[str] = mapped_column(String(14), default="waiting")
    preview: Mapped[bool] = mapped_column(
        Boolean, default=False
    )  # a recruiter's trial: not counted
    started_at: Mapped[datetime | None] = mapped_column(default=None)
    ended_at: Mapped[datetime | None] = mapped_column(default=None)
    completion: Mapped[str | None] = mapped_column(String(8), default=None)  # full | partial
    net_profile: Mapped[str | None] = mapped_column(String(16), default=None)
    voice_source: Mapped[str] = mapped_column(String(14), default="text")  # text|browser|livekit
    egress_id: Mapped[str | None] = mapped_column(String(80), default=None)  # the audio recorder
    consent_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    room_token_hash: Mapped[str | None] = mapped_column(String(64), default=None, unique=True)
    device_id: Mapped[str | None] = mapped_column(String(40), default=None)
    disclosure_confirmed_at: Mapped[datetime | None] = mapped_column(default=None)
    recording_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    training_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    resume_count: Mapped[int] = mapped_column(Integer, default=0)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(default=None)
    question_index: Mapped[int] = mapped_column(Integer, default=0)  # where a resume continues
    # Practice from a pasted ad: the questions of this one session, deleted with it.
    custom_kit: Mapped[dict[str, Any] | None] = mapped_column(JSONB, default=None)
    job_text_enc: Mapped[str | None] = mapped_column(Text, default=None)
    accommodations: Mapped[list[str]] = mapped_column(JSONB, default=list)
    retry_of: Mapped[str | None] = mapped_column(String(40), default=None)
    retry_question_id: Mapped[str | None] = mapped_column(String(40), default=None)
    retention_until: Mapped[datetime | None] = mapped_column(default=None)
    keep_audio_until: Mapped[datetime | None] = mapped_column(default=None)
    feedback_ready_at: Mapped[datetime | None] = mapped_column(default=None)
    expires_at: Mapped[datetime | None] = mapped_column(default=None)
    voided_reason: Mapped[str | None] = mapped_column(String(80), default=None)
    deleted_at: Mapped[datetime | None] = mapped_column(default=None)
    template_id: Mapped[str | None] = mapped_column(String(40), default=None)  # practice
    deletion_due_at: Mapped[datetime | None] = mapped_column(
        default=None
    )  # candidate asked: ≤ 7 days

    def job_ref_template(self) -> str | None:
        return self.template_id

    __table_args__ = (
        Index(
            "uq_session_open_invitation",
            "invitation_id",
            unique=True,
            postgresql_where=text("status IN ('live', 'reconnecting', 'interrupted')"),
        ),
        Index("ix_session_results", "tenant_id", "interview_id", "status"),
    )


class TranscriptSegment(Base, TenantMixin):
    __tablename__ = "transcript_segments"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # seg_…
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    speaker: Mapped[str] = mapped_column(String(12))  # ai | candidate | interviewer
    kind: Mapped[str] = mapped_column(
        String(12), default="answer"
    )  # question|probe|answer|system|note
    question_id: Mapped[str | None] = mapped_column(String(40), default=None)
    probe_id: Mapped[str | None] = mapped_column(String(40), default=None)
    start_ms: Mapped[int] = mapped_column(BigInteger, default=0)
    end_ms: Mapped[int] = mapped_column(BigInteger, default=0)
    text: Mapped[str] = mapped_column(Text)  # encrypted per tenant (spec §5)
    asr_confidence: Mapped[float | None] = mapped_column(Float, default=None)
    source: Mapped[str] = mapped_column(String(12), default="text")  # text|browser_asr|asr|manual
    flags: Mapped[list[str]] = mapped_column(
        JSONB, default=list
    )  # low_confidence|injection_suspect
    corrected: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (Index("uq_segment_seq", "session_id", "seq", unique=True),)


class TranscriptCorrection(Base, TenantMixin):
    __tablename__ = "transcript_corrections"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # tc_…
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    segment_id: Mapped[str] = mapped_column(String(40))
    previous_text_hash: Mapped[str] = mapped_column(String(64))
    previous_text_enc: Mapped[str] = mapped_column(Text)
    new_text_enc: Mapped[str] = mapped_column(Text)
    corrected_by: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str | None] = mapped_column(String(300), default=None)
    created_at: Mapped[datetime] = mapped_column()


class Recording(Base, TenantMixin, TimestampMixin):
    __tablename__ = "recordings"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # rec_…
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(12), default="interview")  # practice|interview|live
    question_id: Mapped[str | None] = mapped_column(String(40), default=None)
    s3_key: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(80), default="audio/ogg")
    bytes_total: Mapped[int] = mapped_column(BigInteger, default=0)
    duration_sec: Mapped[int] = mapped_column(Integer, default=0)
    start_offset_ms: Mapped[int] = mapped_column(
        BigInteger, default=0
    )  # of the answer in the session
    retention_until: Mapped[datetime] = mapped_column(index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(default=None)


class AsyncUpload(Base, TenantMixin, TimestampMixin):
    """A resumable (tus-style) upload of one asynchronous answer."""

    __tablename__ = "async_uploads"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # up_… (also the tus id)
    session_id: Mapped[str] = mapped_column(String(40), index=True)
    question_id: Mapped[str] = mapped_column(String(40))
    bytes_total: Mapped[int] = mapped_column(BigInteger)
    bytes_received: Mapped[int] = mapped_column(BigInteger, default=0)
    content_type: Mapped[str] = mapped_column(String(80), default="audio/ogg")
    chunks: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(
        String(10), default="uploading"
    )  # uploading|complete|failed
    transcript_text_enc: Mapped[str | None] = mapped_column(Text, default=None)  # browser ASR text


class Accommodation(Base, TenantMixin, TimestampMixin):
    __tablename__ = "accommodations"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # acc_…
    session_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    invitation_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    type: Mapped[str] = mapped_column(
        String(14)
    )  # extra_time|text_mode|slow_tts|captions|breaks|human_alt
    status: Mapped[str] = mapped_column(String(10), default="applied")


class Consent(Base, TenantMixin):
    """Local record of each consent (Core's ``consent`` keeps the Grant when the person has an
    account); one row per purpose per session, immutable."""

    __tablename__ = "consents"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # con_…
    session_id: Mapped[str | None] = mapped_column(String(40), default=None, index=True)
    invitation_id: Mapped[str | None] = mapped_column(String(40), default=None)
    live_participant_id: Mapped[str | None] = mapped_column(String(40), default=None)
    purpose: Mapped[str] = mapped_column(
        String(32)
    )  # ai_disclosure|ai_processing|recording|model_improvement
    granted: Mapped[bool] = mapped_column(Boolean)
    text_version: Mapped[str] = mapped_column(String(40))
    core_grant_id: Mapped[str | None] = mapped_column(String(60), default=None)
    recorded_at: Mapped[datetime] = mapped_column()
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
