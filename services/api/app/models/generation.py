import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import GUID, Base, JSONType
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

GENERATION_STATES = (
    "queued",
    "analyzing_jd",
    "matching_resume",
    "tailoring",
    "validating",
    "rendering_pdf",
    "saving_to_cloud",
    "completed",
    "failed",
    "cancelled",
)


class PromptTemplate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "prompt_templates"
    __table_args__ = (Index("ix_prompt_templates_scope_account", "scope", "account_id"),)

    scope: Mapped[str] = mapped_column(String(32), default="account", nullable=False)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True
    )
    profile_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active_version_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)


class PromptVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "prompt_versions"
    __table_args__ = (
        UniqueConstraint("prompt_template_id", "version_number", name="uq_prompt_version_num"),
    )

    prompt_template_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("prompt_templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    prompt_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class ResumeTemplate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resume_templates"
    __table_args__ = (Index("ix_resume_templates_scope_account", "scope", "account_id"),)

    scope: Mapped[str] = mapped_column(String(32), default="global", nullable=False)
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True
    )
    slug: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active_version_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)


class ResumeTemplateVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resume_template_versions"
    __table_args__ = (
        UniqueConstraint(
            "resume_template_id", "version_number", name="uq_resume_template_version_num"
        ),
    )

    resume_template_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("resume_templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    html_template: Mapped[str] = mapped_column(Text, nullable=False)
    css_styles: Mapped[str] = mapped_column(Text, nullable=False)
    page_config_json: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), default=dict, nullable=False
    )


class GenerationTask(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "generation_tasks"
    __table_args__ = (
        UniqueConstraint("account_id", "idempotency_key", name="uq_generation_task_idempotency"),
        Index("ix_generation_tasks_account_status", "account_id", "status"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    application_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
    )
    tailored_resume_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("tailored_resumes.id", ondelete="SET NULL"), nullable=True
    )
    tailored_resume_version_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("tailored_resume_versions.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    celery_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="queued", nullable=False)
    current_stage: Mapped[str] = mapped_column(String(80), default="Queued", nullable=False)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    input_snapshot_json: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), default=dict, nullable=False
    )
    provider_name: Mapped[str] = mapped_column(String(40), default="dev_test", nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), default="dev-deterministic", nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class GenerationReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "generation_reports"

    generation_task_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("generation_tasks.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    tailored_resume_version_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("tailored_resume_versions.id", ondelete="SET NULL"), nullable=True
    )
    jd_analysis_json: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), default=dict, nullable=False
    )
    match_report_json: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), default=dict, nullable=False
    )
    tailoring_strategy_json: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), default=dict, nullable=False
    )
    validation_report_json: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), default=dict, nullable=False
    )
    requirement_evidence_map_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType(), default=list, nullable=False
    )
    unsupported_gaps_json: Mapped[list[str]] = mapped_column(
        JSONType(), default=list, nullable=False
    )
    report_file_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("file_assets.id", ondelete="SET NULL"), nullable=True
    )
