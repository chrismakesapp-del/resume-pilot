import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import GUID, Base, JSONType
from app.core.security import utcnow
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

APPLICATION_STATUSES = (
    "saved",
    "resume_generated",
    "resume_uploaded",
    "applied",
    "interview_scheduled",
    "interviewing",
    "offer_received",
    "rejected",
    "withdrawn",
    "archived",
)


class Application(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (
        Index("ix_applications_account_status", "account_id", "status"),
        Index("ix_applications_account_profile", "account_id", "profile_id"),
        Index("ix_applications_account_job", "account_id", "job_posting_id"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    job_posting_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("job_postings.id", ondelete="RESTRICT"), nullable=False
    )
    job_description_version_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("job_description_versions.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(40), default="saved", nullable=False)
    application_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    active_tailored_resume_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    uploaded_resume_version_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    submitted_resume_version_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    interview_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recruiter_info_json: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), default=dict, nullable=False
    )


class UploadEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "upload_events"
    __table_args__ = (Index("ix_upload_events_application", "application_id"),)

    account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    application_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
    )
    tailored_resume_version_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tailored_resume_versions.id", ondelete="RESTRICT"), nullable=False
    )
    target_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    platform: Mapped[str] = mapped_column(String(80), default="generic", nullable=False)
    adapter_name: Mapped[str] = mapped_column(String(120), default="generic", nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    verification_method: Mapped[str | None] = mapped_column(String(120), nullable=True)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSONType(), default=dict, nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class ApplicationStatusHistory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "application_status_history"
    __table_args__ = (Index("ix_app_status_history_app", "application_id", "changed_at"),)

    application_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
    )
    from_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    to_status: Mapped[str] = mapped_column(String(40), nullable=False)
    changed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class InterviewRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "interview_records"
    __table_args__ = (Index("ix_interview_records_account_app", "account_id", "application_id"),)

    account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    application_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
    )
    round_name: Mapped[str] = mapped_column(String(160), nullable=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    interviewer_info: Mapped[str | None] = mapped_column(String(300), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    prep_topics_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType(), default=list, nullable=False
    )
