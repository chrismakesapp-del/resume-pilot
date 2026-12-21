import time
from typing import Any

import httpx

from app.core.exceptions import AppError
from app.providers.base import LLMProvider, LLMResult, extract_json_object


def _provider_error_detail(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        message = ((body.get("error") or {}) if isinstance(body, dict) else {}).get("message")
        if message:
            return f"{resp.status_code} {message}"
    except Exception:
        pass
    text = (resp.text or "").strip()
    return f"{resp.status_code} {text[:500]}".strip()


def _parse_model_content(content: str) -> dict[str, Any]:
    try:
        parsed = extract_json_object(content)
        if isinstance(parsed, dict):
            return parsed
    except Exception as exc:
        raise AppError(
            "LLM_RESPONSE_INVALID",
            "The LLM response was not valid resume JSON.",
            status_code=502,
        ) from exc
    raise AppError(
        "LLM_RESPONSE_INVALID",
        "The LLM response was not valid resume JSON.",
        status_code=502,
    )


class OpenAICompatibleProvider(LLMProvider):
    """Base provider for OpenAI-compatible Chat Completions APIs (xAI Grok & OpenAI)."""

    def __init__(
        self,
        *,
        provider_name: str,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: int = 180,
        max_retries: int = 2,
        input_cost_per_1k: float = 0.003,
        output_cost_per_1k: float = 0.015,
    ) -> None:
        super().__init__(model=model)
        self.provider_name = provider_name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.input_cost_per_1k = input_cost_per_1k
        self.output_cost_per_1k = output_cost_per_1k

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        stage_name: str,
        context_payload: dict[str, Any] | None = None,
    ) -> LLMResult:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        last_error: Exception | str | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.post(
                        f"{self.base_url}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
                    if resp.is_error:
                        detail = _provider_error_detail(resp)
                        raise AppError(
                            "LLM_PROVIDER_ERROR",
                            f"{self.provider_name} failed during stage '{stage_name}': {detail}",
                            status_code=502,
                        )
                    body = resp.json()
                    content = body["choices"][0]["message"]["content"] or ""
                    usage = body.get("usage", {})
                    prompt_tokens = int(usage.get("prompt_tokens", 0))
                    completion_tokens = int(usage.get("completion_tokens", 0))
                    cost = (
                        (prompt_tokens / 1000.0) * self.input_cost_per_1k
                        + (completion_tokens / 1000.0) * self.output_cost_per_1k
                    )
                    return LLMResult(
                        data=_parse_model_content(content),
                        provider=self.provider_name,
                        model=self.model,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        estimated_cost_usd=round(cost, 6),
                    )
            except AppError:
                raise
            except Exception as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(1.0 * (2**attempt))

        raise AppError(
            "LLM_PROVIDER_ERROR",
            f"{self.provider_name} failed during stage '{stage_name}': {last_error}",
            status_code=502,
        )


class GrokLLMProvider(OpenAICompatibleProvider):
    def __init__(
        self,
        api_key: str,
        model: str = "grok-3",
        base_url: str = "https://api.x.ai/v1",
        timeout_seconds: int = 180,
        max_retries: int = 2,
    ) -> None:
        super().__init__(
            provider_name="grok",
            api_key=api_key,
            base_url=base_url,
            model=model,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            input_cost_per_1k=0.003,
            output_cost_per_1k=0.015,
        )


class GeminiLLMProvider(OpenAICompatibleProvider):
    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai",
        timeout_seconds: int = 180,
        max_retries: int = 2,
    ) -> None:
        super().__init__(
            provider_name="gemini",
            api_key=api_key,
            base_url=base_url,
            model=model,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            input_cost_per_1k=0.0003,
            output_cost_per_1k=0.0025,
        )


class OpenAILLMProvider(OpenAICompatibleProvider):
    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o",
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: int = 180,
        max_retries: int = 2,
    ) -> None:
        super().__init__(
            provider_name="openai",
            api_key=api_key,
            base_url=base_url,
            model=model,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            input_cost_per_1k=0.0025,
            output_cost_per_1k=0.01,
        )


class AnthropicLLMProvider(LLMProvider):
    provider_name = "anthropic"

    def __init__(
        self,
        api_key: str,
        model: str = "claude-3-7-sonnet-latest",
        base_url: str = "https://api.anthropic.com",
        timeout_seconds: int = 180,
        max_retries: int = 2,
    ) -> None:
        super().__init__(model=model)
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        stage_name: str,
        context_payload: dict[str, Any] | None = None,
    ) -> LLMResult:
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "max_tokens": 8192,
            "temperature": 0.2,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.post(
                        f"{self.base_url}/v1/messages",
                        headers=headers,
                        json=payload,
                    )
                    if resp.is_error:
                        detail = _provider_error_detail(resp)
                        raise AppError(
                            "LLM_PROVIDER_ERROR",
                            f"anthropic failed during stage '{stage_name}': {detail}",
                            status_code=502,
                        )
                    body = resp.json()
                    text_blocks = [
                        block.get("text", "")
                        for block in body.get("content", [])
                        if block.get("type") == "text"
                    ]
                    usage = body.get("usage", {})
                    prompt_tokens = int(usage.get("input_tokens", 0))
                    completion_tokens = int(usage.get("output_tokens", 0))
                    cost = (prompt_tokens / 1000.0) * 0.003 + (completion_tokens / 1000.0) * 0.015
                    return LLMResult(
                        data=_parse_model_content("\n".join(text_blocks)),
                        provider=self.provider_name,
                        model=self.model,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        estimated_cost_usd=round(cost, 6),
                    )
            except AppError:
                raise
            except Exception as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(1.0 * (2**attempt))

        raise AppError(
            "LLM_PROVIDER_ERROR",
            f"anthropic failed during stage '{stage_name}': {last_error}",
            status_code=502,
        )
