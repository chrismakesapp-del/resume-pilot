import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import GUID, Base
from app.core.security import utcnow
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class JobPosting(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_postings"
    __table_args__ = (
        Index("ix_job_postings_account_ext_id", "account_id", "external_job_id"),
        Index("ix_job_postings_account_canonical", "account_id", "canonical_url"),
        Index("ix_job_postings_account_hash", "account_id", "content_hash"),
        Index("ix_job_postings_account_company", "account_id", "company_name"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    company_name: Mapped[str] = mapped_column(String(240), nullable=False)
    original_title: Mapped[str] = mapped_column(String(260), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(260), nullable=False)
    location: Mapped[str | None] = mapped_column(String(240), nullable=True)
    salary_range: Mapped[str | None] = mapped_column(String(160), nullable=True)
    employment_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    work_mode: Mapped[str | None] = mapped_column(String(40), nullable=True)
    source_platform: Mapped[str] = mapped_column(String(80), default="generic", nullable=False)
    original_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    canonical_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    external_job_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    latest_version_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)


class JobDescriptionVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_description_versions"
    __table_args__ = (
        UniqueConstraint("job_posting_id", "version_number", name="uq_jd_version_number"),
    )

    job_posting_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("job_postings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_description: Mapped[str] = mapped_column(Text, nullable=False)
    cleaned_description: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    extraction_confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    extracted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    storage_file_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), ForeignKey("file_assets.id", ondelete="SET NULL"), nullable=True
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
