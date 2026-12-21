import uuid

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.providers.base import LLMProvider
from app.providers.chatgpt_plan_provider import ChatGPTPlanLLMProvider
from app.providers.dev_test_provider import DevelopmentTestLLMProvider
from app.providers.remote_providers import (
    AnthropicLLMProvider,
    GeminiLLMProvider,
    GrokLLMProvider,
    OpenAILLMProvider,
)
from app.services.chatgpt_auth import public_connection
from app.services.llm_credentials import get_account_api_key


def get_llm_provider(
    provider_override: str | None = None,
    model_override: str | None = None,
    allow_dev_fallback: bool = False,
    account_id: uuid.UUID | None = None,
) -> LLMProvider:
    settings = get_settings()
    provider_name = (provider_override or settings.llm_provider or "openai").lower()

    if provider_name == "grok":
        api_key = get_account_api_key(account_id, "grok")
        if api_key:
            return GrokLLMProvider(
                api_key=api_key,
                model=model_override or "grok-3",
                base_url=settings.grok_base_url,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
        if allow_dev_fallback:
            return DevelopmentTestLLMProvider(model="dev-deterministic-v1")
        raise AppError(
            "LLM_NOT_CONFIGURED",
            "Add a Grok API key in AI Providers.",
            status_code=400,
        )

    if provider_name == "chatgpt":
        if account_id is None:
            raise AppError(
                "CHATGPT_NOT_CONNECTED",
                "Connect ChatGPT in AI settings to tailor resumes with your ChatGPT plan.",
                status_code=400,
            )
        status = public_connection(account_id)
        if not status["connected"]:
            raise AppError(
                "CHATGPT_NOT_CONNECTED",
                "Connect ChatGPT in AI settings to tailor resumes with your ChatGPT plan.",
                status_code=400,
            )
        if not status["plan_usage_enabled"]:
            raise AppError(
                "CHATGPT_PLAN_USAGE_DISABLED",
                "ChatGPT plan usage is not enabled for ResumePilot AI. Enable it from AI settings.",
                status_code=400,
            )
        model = model_override
        if not model:
            slugs = [item.get("slug") for item in status.get("models") or [] if item.get("slug")]
            model = slugs[0] if slugs else "gpt-4o"
        return ChatGPTPlanLLMProvider(
            account_id=account_id,
            model=model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )

    if provider_name == "openai":
        api_key = get_account_api_key(account_id, "openai")
        if api_key:
            return OpenAILLMProvider(
                api_key=api_key,
                model=model_override or settings.openai_model or "gpt-4o",
                base_url=settings.openai_base_url,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
        if account_id is not None:
            status = public_connection(account_id)
            if status["connected"] and status["plan_usage_enabled"]:
                return get_llm_provider(
                    provider_override="chatgpt",
                    model_override=model_override,
                    allow_dev_fallback=False,
                    account_id=account_id,
                )
        if allow_dev_fallback:
            return DevelopmentTestLLMProvider(model="dev-deterministic-v1")
        raise AppError(
            "LLM_NOT_CONFIGURED",
            "Add an OpenAI API key in AI Providers or connect ChatGPT.",
            status_code=400,
        )

    if provider_name == "gemini":
        api_key = get_account_api_key(account_id, "gemini")
        if api_key:
            return GeminiLLMProvider(
                api_key=api_key,
                model=model_override or "gemini-2.5-flash",
                base_url=settings.gemini_base_url,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
        if allow_dev_fallback:
            return DevelopmentTestLLMProvider(model="dev-deterministic-v1")
        raise AppError(
            "LLM_NOT_CONFIGURED",
            "Add a Gemini API key in AI Providers.",
            status_code=400,
        )

    if provider_name == "anthropic":
        api_key = get_account_api_key(account_id, "anthropic")
        if api_key:
            return AnthropicLLMProvider(
                api_key=api_key,
                model=model_override or settings.anthropic_model or "claude-3-7-sonnet-latest",
                base_url=settings.anthropic_base_url,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            )
        if allow_dev_fallback:
            return DevelopmentTestLLMProvider(model="dev-deterministic-v1")
        raise AppError(
            "LLM_NOT_CONFIGURED",
            "Add an Anthropic API key in AI Providers.",
            status_code=400,
        )

    if provider_name == "dev_test":
        return DevelopmentTestLLMProvider(model=model_override or "dev-deterministic-v1")

    raise AppError("UNSUPPORTED_LLM_PROVIDER", f"Unsupported LLM provider: {provider_name}", status_code=400)
