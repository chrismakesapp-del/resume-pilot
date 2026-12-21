import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.resume_schema import StructuredResume


class ResumeGenerationCreateRequest(BaseModel):
    account_id: uuid.UUID
    profile_id: uuid.UUID
    job_posting_id: uuid.UUID
    application_id: uuid.UUID | None = None
    prompt_template_id: uuid.UUID | None = None
    custom_instructions: str | None = Field(default=None, max_length=4000)
    resume_template_id: uuid.UUID | None = None
    preferred_length: Literal["2-page", "3-page"] | None = None
    provider_override: Literal["grok", "openai", "gemini", "anthropic", "chatgpt", "dev_test"] | None = None
    model_override: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=128)


class GenerationTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    account_id: uuid.UUID
    profile_id: uuid.UUID
    application_id: uuid.UUID
    tailored_resume_id: uuid.UUID | None
    tailored_resume_version_id: uuid.UUID | None
    status: str
    current_stage: str
    progress_percent: int
    cancel_requested: bool
    provider_name: str
    model_name: str
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TailoredResumeVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tailored_resume_id: uuid.UUID
    version_number: int
    source_type: str
    structured_json: dict[str, Any]
    download_filename: str
    match_score: float | None
    changes_summary_json: list[str]
    page_length: str
    pdf_file_asset_id: uuid.UUID | None
    template_version_id: uuid.UUID | None
    prompt_version_id: uuid.UUID | None
    created_at: datetime


class ManualResumeVersionCreateRequest(BaseModel):
    structured_resume: StructuredResume
    resume_template_id: uuid.UUID | None = None
    page_length: Literal["2-page", "3-page"] | None = None
    change_note: str | None = Field(default="Manual edit", max_length=500)


class PromptTemplateCreateRequest(BaseModel):
    scope: Literal["account", "profile"] = "account"
    account_id: uuid.UUID
    profile_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    prompt_text: str = Field(min_length=20)
    is_default: bool = False


class PromptTemplateUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    is_default: bool | None = None


class PromptVersionCreateRequest(BaseModel):
    prompt_text: str = Field(min_length=20)


class ResumeTemplateCreateRequest(BaseModel):
    account_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=2, max_length=120)
    description: str | None = None
    html_template: str = Field(min_length=50)
    css_styles: str = Field(min_length=10)
    page_config_json: dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False


class ResumeTemplateUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    is_default: bool | None = None


class ResumeTemplateVersionCreateRequest(BaseModel):
    html_template: str = Field(min_length=50)
    css_styles: str = Field(min_length=10)
    page_config_json: dict[str, Any] = Field(default_factory=dict)


class AISettingsUpdateRequest(BaseModel):
    account_id: uuid.UUID
    llm_provider: Literal["grok", "openai", "gemini", "anthropic", "chatgpt", "dev_test"]
    llm_model: str = Field(min_length=1, max_length=120)
    api_key: str | None = Field(default=None, max_length=512)
    clear_api_key: bool = False
