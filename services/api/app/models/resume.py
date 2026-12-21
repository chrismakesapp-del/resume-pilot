import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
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


class FileAsset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "file_assets"
    __table_args__ = (
        Index("ix_file_assets_account_profile", "account_id", "profile_id"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    profile_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    storage_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    bucket: Mapped[str] = mapped_column(String(128), nullable=False)
    object_key: Mapped[str] = mapped_column(String(1024), unique=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(300), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PrimaryResume(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "primary_resumes"
    __table_args__ = (
        Index("ix_primary_resumes_account_profile", "account_id", "profile_id"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), default="Primary Resume", nullable=False)
    active_version_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class PrimaryResumeVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "primary_resume_versions"
    __table_args__ = (
        UniqueConstraint(
            "primary_resume_id", "version_number", name="uq_primary_resume_version_num"
        ),
    )

    primary_resume_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("primary_resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(300), nullable=False)
    original_file_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("file_assets.id", ondelete="SET NULL"), nullable=True
    )
    structured_file_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("file_assets.id", ondelete="SET NULL"), nullable=True
    )
    raw_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    structured_json: Mapped[dict[str, Any]] = mapped_column(JSONType(), default=dict, nullable=False)
    parse_status: Mapped[str] = mapped_column(String(32), default="parsed", nullable=False)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class TailoredResume(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tailored_resumes"
    __table_args__ = (
        Index("ix_tailored_resumes_account_profile", "account_id", "profile_id"),
        Index("ix_tailored_resumes_application", "application_id"),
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
    primary_resume_version_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("primary_resume_versions.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(260), nullable=False)
    latest_version_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)


class TailoredResumeVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tailored_resume_versions"
    __table_args__ = (
        UniqueConstraint(
            "tailored_resume_id", "version_number", name="uq_tailored_resume_version_num"
        ),
    )

    tailored_resume_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("tailored_resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="ai", nullable=False)
    structured_json: Mapped[dict[str, Any]] = mapped_column(JSONType(), default=dict, nullable=False)
    pdf_file_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("file_assets.id", ondelete="SET NULL"), nullable=True
    )
    json_file_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("file_assets.id", ondelete="SET NULL"), nullable=True
    )
    template_version_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("resume_template_versions.id", ondelete="SET NULL"), nullable=True
    )
    prompt_version_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("prompt_versions.id", ondelete="SET NULL"), nullable=True
    )
    download_filename: Mapped[str] = mapped_column(String(320), nullable=False)
    match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    changes_summary_json: Mapped[list[str]] = mapped_column(JSONType(), default=list, nullable=False)
    page_length: Mapped[str] = mapped_column(String(32), default="2-page", nullable=False)
