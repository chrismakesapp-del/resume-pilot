from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ResumePilot AI"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    public_api_url: str = "http://localhost:8000"
    public_web_url: str = "http://localhost:3000"

    # Security & JWT
    jwt_secret_key: str = Field(
        default="dev-only-change-me-in-production-64-bytes-minimum-entropy-key-9f1b03a6"
    )
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Database
    database_url: str = "sqlite:///./.local-data/resumepilot.db"

    # Redis & Celery
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    celery_execution_mode: Literal["celery", "eager"] = "eager"

    # Object Storage
    storage_provider: Literal["s3", "local"] = "local"
    s3_bucket_name: str = "resumepilot-assets"
    s3_region: str = "us-east-1"
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_sse_mode: str = "AES256"
    s3_presigned_url_expiry_seconds: int = 300
    local_storage_path: str = "./.local-data/storage"

    # File upload limits
    max_resume_upload_bytes: int = 10 * 1024 * 1024  # 10 MB

    # LLM Providers
    llm_provider: Literal["grok", "openai", "gemini", "anthropic", "chatgpt", "dev_test"] = "openai"
    llm_model: str = "gpt-4o"
    llm_timeout_seconds: int = 180
    llm_max_retries: int = 2

    grok_base_url: str = "https://api.x.ai/v1"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    anthropic_base_url: str = "https://api.anthropic.com"
    anthropic_model: str = "claude-3-7-sonnet-latest"

    # Sign in with ChatGPT / ChatGPT plan usage
    chatgpt_app_name: str = "ResumePilot AI"
    chatgpt_callback_host: str = "127.0.0.1"
    chatgpt_callback_port: int = 8000
    chatgpt_callback_path: str = "/auth/callback"
    chatgpt_usage_url: str = "https://chatgpt.com/settings/usage"
    chatgpt_resource: str = "https://api.openai.com/v1"

    # PDF Rendering
    pdf_chrome_executable_path: str | None = None
    pdf_render_timeout_ms: int = 30000

    # Rate Limiting
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 30
    rate_limit_generation_per_minute: int = 20
    rate_limit_general_per_minute: int = 240

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def repo_root(self) -> Path:
        return Path(__file__).resolve().parents[4]

    @property
    def templates_dir(self) -> Path:
        return self.repo_root / "packages" / "resume-templates"

    @property
    def chatgpt_data_dir(self) -> Path:
        return Path(self.local_storage_path).resolve().parent / "chatgpt"

    @property
    def chatgpt_redirect_uri(self) -> str:
        return (
            f"http://{self.chatgpt_callback_host}:{self.chatgpt_callback_port}"
            f"{self.chatgpt_callback_path}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
