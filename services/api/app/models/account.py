import uuid
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import GUID, Base, JSONType
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class Account(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "accounts"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    retention_days: Mapped[int] = mapped_column(Integer, default=3650, nullable=False)
    settings_json: Mapped[dict[str, Any]] = mapped_column(JSONType(), default=dict, nullable=False)


class AccountMembership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "account_memberships"
    __table_args__ = (
        UniqueConstraint("account_id", "user_id", name="uq_account_membership_account_user"),
        Index("ix_account_memberships_user_account", "user_id", "account_id"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(32), default="owner", nullable=False)


class Profile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "profiles"
    __table_args__ = (Index("ix_profiles_account_archived", "account_id", "is_archived"),)

    account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    github_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    portfolio_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    headline: Mapped[str | None] = mapped_column(String(300), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    employment_history_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType(), default=list, nullable=False
    )
    education_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType(), default=list, nullable=False
    )
    certifications_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType(), default=list, nullable=False
    )
    technical_skills_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType(), default=list, nullable=False
    )
    projects_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONType(), default=list, nullable=False
    )
    career_preferences_json: Mapped[dict[str, Any]] = mapped_column(
        JSONType(), default=dict, nullable=False
    )
    target_roles_json: Mapped[list[str]] = mapped_column(JSONType(), default=list, nullable=False)
    default_prompt_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    default_template_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    preferred_length: Mapped[str] = mapped_column(String(32), default="2-page", nullable=False)
    filename_pattern: Mapped[str] = mapped_column(
        String(255),
        default="{CandidateName}.pdf",
        nullable=False,
    )
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class VerifiedExperience(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "verified_experiences"
    __table_args__ = (
        Index("ix_verified_experiences_account_profile", "account_id", "profile_id"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
    )
    profile_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(64), default="project", nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    organization: Mapped[str | None] = mapped_column(String(200), nullable=True)
    date_range: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    skills_json: Mapped[list[str]] = mapped_column(JSONType(), default=list, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
