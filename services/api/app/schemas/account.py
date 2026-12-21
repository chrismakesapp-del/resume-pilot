import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.schemas.resume_schema import StructuredResume


class AccountCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    retention_days: int = Field(default=3650, ge=30, le=36500)


class AccountUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    is_archived: bool | None = None
    retention_days: int | None = Field(default=None, ge=30, le=36500)
    settings_json: dict[str, Any] | None = None


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    is_archived: bool
    retention_days: int
    settings_json: dict[str, Any]
    role: str = "owner"
    created_at: datetime
    updated_at: datetime


class ProfileCreateRequest(BaseModel):
    label: str = Field(min_length=1, max_length=160)
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=64)
    location: str | None = Field(default=None, max_length=200)
    linkedin_url: str | None = Field(default=None, max_length=500)
    github_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)
    headline: str | None = Field(default=None, max_length=300)
    summary: str | None = None
    employment_history_json: list[dict[str, Any]] = Field(default_factory=list)
    education_json: list[dict[str, Any]] = Field(default_factory=list)
    certifications_json: list[dict[str, Any]] = Field(default_factory=list)
    technical_skills_json: list[dict[str, Any]] = Field(default_factory=list)
    projects_json: list[dict[str, Any]] = Field(default_factory=list)
    career_preferences_json: dict[str, Any] = Field(default_factory=dict)
    target_roles_json: list[str] = Field(default_factory=list)
    default_prompt_id: uuid.UUID | None = None
    default_template_id: uuid.UUID | None = None
    preferred_length: Literal["2-page", "3-page"] = "2-page"
    filename_pattern: str = "{CandidateName}.pdf"
    is_default: bool = False


class ProfileUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=160)
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=64)
    location: str | None = Field(default=None, max_length=200)
    linkedin_url: str | None = Field(default=None, max_length=500)
    github_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)
    headline: str | None = Field(default=None, max_length=300)
    summary: str | None = None
    employment_history_json: list[dict[str, Any]] | None = None
    education_json: list[dict[str, Any]] | None = None
    certifications_json: list[dict[str, Any]] | None = None
    technical_skills_json: list[dict[str, Any]] | None = None
    projects_json: list[dict[str, Any]] | None = None
    career_preferences_json: dict[str, Any] | None = None
    target_roles_json: list[str] | None = None
    default_prompt_id: uuid.UUID | None = None
    default_template_id: uuid.UUID | None = None
    preferred_length: Literal["2-page", "3-page"] | None = None
    filename_pattern: str | None = None
    is_default: bool | None = None
    is_archived: bool | None = None


class VerifiedExperienceCreate(BaseModel):
    category: str = Field(default="project", max_length=64)
    title: str = Field(min_length=1, max_length=240)
    organization: str | None = Field(default=None, max_length=200)
    date_range: str | None = Field(default=None, max_length=100)
    description: str = Field(min_length=1)
    skills_json: list[str] = Field(default_factory=list)
    is_verified: bool = True


class VerifiedExperienceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    profile_id: uuid.UUID
    category: str
    title: str
    organization: str | None
    date_range: str | None
    description: str
    skills_json: list[str]
    is_verified: bool
    created_at: datetime


class PrimaryResumeVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    primary_resume_id: uuid.UUID
    version_number: int
    original_filename: str
    parse_status: str
    is_confirmed: bool
    content_sha256: str
    structured_json: dict[str, Any]
    raw_text: str | None = None
    created_at: datetime


class PrimaryResumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    profile_id: uuid.UUID
    title: str
    active_version_id: uuid.UUID | None
    is_active: bool
    active_version: PrimaryResumeVersionOut | None = None
    created_at: datetime
    updated_at: datetime


class PrimaryResumeVersionUpdateRequest(BaseModel):
    structured_resume: StructuredResume
    is_confirmed: bool = True


class ActivatePrimaryResumeRequest(BaseModel):
    version_id: uuid.UUID | None = None


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    label: str
    full_name: str
    email: str
    phone: str | None
    location: str | None
    linkedin_url: str | None
    github_url: str | None
    portfolio_url: str | None
    headline: str | None
    summary: str | None
    employment_history_json: list[dict[str, Any]]
    education_json: list[dict[str, Any]]
    certifications_json: list[dict[str, Any]]
    technical_skills_json: list[dict[str, Any]]
    projects_json: list[dict[str, Any]]
    career_preferences_json: dict[str, Any]
    target_roles_json: list[str]
    default_prompt_id: uuid.UUID | None
    default_template_id: uuid.UUID | None
    preferred_length: str
    filename_pattern: str
    is_default: bool
    is_archived: bool
    active_primary_resume: PrimaryResumeOut | None = None
    verified_experiences: list[VerifiedExperienceOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
