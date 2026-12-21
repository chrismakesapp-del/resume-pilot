import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ApplicationStatusLiteral = Literal[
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
]


class ApplicationCreateRequest(BaseModel):
    account_id: uuid.UUID
    profile_id: uuid.UUID
    job_posting_id: uuid.UUID
    job_description_version_id: uuid.UUID | None = None
    application_url: str | None = Field(default=None, max_length=2048)
    notes: str | None = None
    recruiter_info_json: dict[str, Any] = Field(default_factory=dict)


class ApplicationUpdateRequest(BaseModel):
    status: ApplicationStatusLiteral | None = None
    application_url: str | None = Field(default=None, max_length=2048)
    interview_at: datetime | None = None
    notes: str | None = None
    recruiter_info_json: dict[str, Any] | None = None
    status_note: str | None = None


class UploadEventCreateRequest(BaseModel):
    tailored_resume_version_id: uuid.UUID
    target_url: str = Field(min_length=1, max_length=2048)
    platform: str = Field(default="generic", max_length=80)
    adapter_name: str = Field(default="generic", max_length=120)
    status: Literal["verified", "failed", "manual_fallback"]
    verification_method: str | None = Field(default=None, max_length=120)
    details_json: dict[str, Any] = Field(default_factory=dict)


class UploadEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_id: uuid.UUID
    tailored_resume_version_id: uuid.UUID
    target_url: str
    platform: str
    adapter_name: str
    status: str
    verification_method: str | None
    details_json: dict[str, Any]
    uploaded_at: datetime


class ConfirmSubmissionRequest(BaseModel):
    tailored_resume_version_id: uuid.UUID
    application_url: str | None = Field(default=None, max_length=2048)
    note: str | None = None


class StatusHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_id: uuid.UUID
    from_status: str | None
    to_status: str
    changed_by_user_id: uuid.UUID | None
    note: str | None
    changed_at: datetime


class InterviewCreateRequest(BaseModel):
    round_name: str = Field(min_length=1, max_length=160)
    scheduled_at: datetime | None = None
    interviewer_info: str | None = Field(default=None, max_length=300)
    notes: str | None = None


class InterviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    application_id: uuid.UUID
    round_name: str
    scheduled_at: datetime | None
    interviewer_info: str | None
    notes: str | None
    prep_topics_json: list[dict[str, Any]]
    created_at: datetime


class ApplicationSummaryOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    profile_id: uuid.UUID
    profile_name: str
    profile_label: str
    job_posting_id: uuid.UUID
    company_name: str
    job_title: str
    location: str | None
    salary_range: str | None
    work_mode: str | None = None
    source_platform: str
    job_url: str | None
    application_url: str | None
    status: str
    match_score: float | None
    active_tailored_resume_id: uuid.UUID | None
    uploaded_resume_version_id: uuid.UUID | None
    submitted_resume_version_id: uuid.UUID | None
    resume_versions_count: int = 0
    applied_at: datetime | None
    interview_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
