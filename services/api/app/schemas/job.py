import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class JobExtractRequest(BaseModel):
    url: str | None = None
    raw_html: str | None = None
    raw_text: str | None = None
    page_title: str | None = None
    source_platform: str | None = None
    use_ai_fallback: bool = True


class JobExtractResponse(BaseModel):
    company_name: str
    original_title: str
    normalized_title: str
    location: str | None = None
    salary_range: str | None = None
    employment_type: str | None = None
    work_mode: str | None = None
    source_platform: str = "generic"
    original_url: str | None = None
    canonical_url: str | None = None
    external_job_id: str | None = None
    raw_description: str
    cleaned_description: str
    extraction_method: str
    extraction_confidence: float
    content_hash: str


class JobCreateRequest(BaseModel):
    account_id: uuid.UUID
    company_name: str = Field(min_length=1, max_length=240)
    original_title: str = Field(min_length=1, max_length=260)
    normalized_title: str | None = Field(default=None, max_length=260)
    location: str | None = Field(default=None, max_length=240)
    salary_range: str | None = Field(default=None, max_length=160)
    employment_type: str | None = Field(default=None, max_length=80)
    work_mode: str | None = Field(default=None, max_length=40)
    source_platform: str = Field(default="generic", max_length=80)
    original_url: str | None = Field(default=None, max_length=2048)
    canonical_url: str | None = Field(default=None, max_length=2048)
    external_job_id: str | None = Field(default=None, max_length=200)
    raw_description: str = Field(min_length=10)
    cleaned_description: str | None = None
    extraction_method: str = Field(default="manual", max_length=64)
    extraction_confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class JobDescriptionVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    job_posting_id: uuid.UUID
    version_number: int
    raw_description: str
    cleaned_description: str
    extraction_method: str
    extraction_confidence: float
    extracted_at: datetime
    content_hash: str


class JobPostingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    company_name: str
    original_title: str
    normalized_title: str
    location: str | None
    salary_range: str | None
    employment_type: str | None
    work_mode: str | None
    source_platform: str
    original_url: str | None
    canonical_url: str | None
    external_job_id: str | None
    content_hash: str
    latest_version_id: uuid.UUID | None
    latest_version: JobDescriptionVersionOut | None = None
    is_duplicate: bool = False
    existing_applications: list[dict[str, Any]] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
