from __future__ import annotations

import json
import time
import uuid
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.providers.base import LLMProvider, LLMResult
from app.providers.remote_providers import _parse_model_content, _provider_error_detail
from app.services.chatgpt_auth import get_valid_access_token, save_connection_models

USAGE_URL = "https://chatgpt.com/settings/usage"


def _models_from_payload(payload: Any) -> list[dict[str, str]]:
    models: list[dict[str, str]] = []
    if not isinstance(payload, dict):
        return models
    raw_models = payload.get("models")
    if isinstance(raw_models, list):
        for item in raw_models:
            if not isinstance(item, dict):
                continue
            if item.get("visibility") not in (None, "list"):
                continue
            slug = item.get("slug") or item.get("id")
            if not slug:
                continue
            models.append(
                {
                    "slug": str(slug),
                    "display_name": str(item.get("display_name") or slug),
                }
            )
        return models
    data = payload.get("data")
    if isinstance(data, list):
        for item in data:
            if not isinstance(item, dict):
                continue
            slug = item.get("id") or item.get("slug")
            if slug:
                models.append({"slug": str(slug), "display_name": str(item.get("display_name") or slug)})
    return models


def list_chatgpt_models(account_id: str | uuid.UUID) -> list[dict[str, str]]:
    token = get_valid_access_token(account_id)
    settings = get_settings()
    try:
        with httpx.Client(timeout=30) as client:
            resp = client.get(
                "https://api.openai.com/v1/models",
                headers={"Authorization": f"Bearer {token}"},
            )
    except httpx.HTTPError as exc:
        raise AppError(
            "CHATGPT_MODELS_UNAVAILABLE",
            "Could not load ChatGPT models.",
            status_code=502,
        ) from exc
    if resp.is_error:
        raise AppError(
            "CHATGPT_MODELS_UNAVAILABLE",
            f"Could not load ChatGPT models: {_provider_error_detail(resp)}",
            status_code=502,
        )
    models = _models_from_payload(resp.json())
    if models:
        save_connection_models(account_id, models)
    return models


def _error_code_and_message(payload: Any) -> tuple[str | None, str]:
    if not isinstance(payload, dict):
        return None, ""
    error = payload.get("error")
    if isinstance(error, dict):
        return error.get("code"), str(error.get("message") or error.get("code") or "")
    if payload.get("detail"):
        return None, str(payload["detail"])
    return None, ""


def _raise_chatgpt_http_error(resp: httpx.Response, stage_name: str) -> None:
    try:
        payload = resp.json()
    except Exception:
        payload = None
    code, message = _error_code_and_message(payload)
    settings = get_settings()
    usage_url = settings.chatgpt_usage_url or USAGE_URL
    if code == "subscription_sharing_usage_limit_exceeded" or resp.status_code == 429:
        raise AppError(
            "CHATGPT_USAGE_LIMIT",
            f"ChatGPT plan usage limit reached. Manage usage at {usage_url}.",
            status_code=429,
        )
    if code == "subscription_sharing_user_not_eligible":
        raise AppError(
            "CHATGPT_PLAN_UNAVAILABLE",
            "ChatGPT plan usage is unavailable for this account or workspace.",
            status_code=403,
        )
    if resp.status_code in {401, 403} or code in {
        "subscription_sharing_invalid_user",
        "chatpass_v2_scope_not_authorized",
        "chatpass_v2_invalid_authorization_context",
    }:
        raise AppError(
            "CHATGPT_REAUTH_REQUIRED",
            "ChatGPT plan access was not accepted. Sign in with ChatGPT again from AI settings.",
            status_code=401,
        )
    detail = message or _provider_error_detail(resp)
    raise AppError(
        "LLM_PROVIDER_ERROR",
        f"chatgpt failed during stage '{stage_name}': {detail}",
        status_code=502,
    )


def _text_from_response_object(response: dict[str, Any]) -> str:
    output_text = response.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text
    chunks: list[str] = []
    for item in response.get("output") or []:
        if not isinstance(item, dict):
            continue
        for part in item.get("content") or []:
            if isinstance(part, dict) and part.get("type") in {"output_text", "text"}:
                text = part.get("text")
                if isinstance(text, str):
                    chunks.append(text)
    return "".join(chunks)


def collect_responses_stream(lines: Any) -> tuple[str, dict[str, Any]]:
    deltas: list[str] = []
    completed_response: dict[str, Any] | None = None
    for raw_line in lines:
        line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else str(raw_line)
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            event = json.loads(data)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        event_type = event.get("type")
        if event_type == "response.output_text.delta":
            delta = event.get("delta")
            if isinstance(delta, str):
                deltas.append(delta)
        elif event_type == "response.failed":
            response = event.get("response") if isinstance(event.get("response"), dict) else {}
            error = response.get("error") if isinstance(response.get("error"), dict) else event.get("error")
            code = error.get("code") if isinstance(error, dict) else None
            if code == "subscription_sharing_usage_limit_exceeded":
                raise AppError(
                    "CHATGPT_USAGE_LIMIT",
                    f"ChatGPT plan usage limit reached. Manage usage at {get_settings().chatgpt_usage_url}.",
                    status_code=429,
                )
            if code == "subscription_sharing_usage_unavailable":
                raise AppError(
                    "CHATGPT_USAGE_UNAVAILABLE",
                    "ChatGPT plan usage could not be checked. Try again shortly.",
                    status_code=503,
                )
            raise AppError(
                "LLM_PROVIDER_ERROR",
                f"chatgpt response failed: {code or 'unknown_error'}",
                status_code=502,
            )
        elif event_type in {"response.incomplete", "error"}:
            raise AppError("LLM_PROVIDER_ERROR", "chatgpt response did not complete.", status_code=502)
        elif event_type == "response.completed":
            response = event.get("response")
            completed_response = response if isinstance(response, dict) else {}
    if completed_response is None:
        raise AppError("LLM_PROVIDER_ERROR", "chatgpt stream ended without response.completed.", status_code=502)
    text = _text_from_response_object(completed_response) or "".join(deltas)
    return text, completed_response


class ChatGPTPlanLLMProvider(LLMProvider):
    provider_name = "chatgpt"

    def __init__(
        self,
        *,
        account_id: uuid.UUID,
        model: str,
        timeout_seconds: int = 180,
        max_retries: int = 2,
    ) -> None:
        super().__init__(model=model)
        self.account_id = account_id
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
        last_error: Exception | str | None = None
        use_json_format = True
        for attempt in range(self.max_retries + 1):
            try:
                return self._complete_once(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    stage_name=stage_name,
                    use_json_format=use_json_format,
                )
            except AppError as exc:
                if use_json_format and exc.code == "LLM_PROVIDER_ERROR" and "unsupported" in exc.message.lower():
                    use_json_format = False
                    last_error = exc
                    continue
                if exc.code in {
                    "CHATGPT_USAGE_LIMIT",
                    "CHATGPT_PLAN_UNAVAILABLE",
                    "CHATGPT_REAUTH_REQUIRED",
                    "CHATGPT_NOT_CONNECTED",
                    "CHATGPT_PLAN_USAGE_DISABLED",
                    "LLM_RESPONSE_INVALID",
                }:
                    raise
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(1.0 * (2**attempt))
                    continue
                raise
            except Exception as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(1.0 * (2**attempt))
        raise AppError(
            "LLM_PROVIDER_ERROR",
            f"chatgpt failed during stage '{stage_name}': {last_error}",
            status_code=502,
        )

    def _complete_once(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        stage_name: str,
        use_json_format: bool,
    ) -> LLMResult:
        token = get_valid_access_token(self.account_id)
        payload: dict[str, Any] = {
            "model": self.model,
            "instructions": system_prompt,
            "input": [{"role": "user", "content": user_prompt}],
            "store": False,
            "stream": True,
        }
        if use_json_format:
            payload["text"] = {"format": {"type": "json_object"}}

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=self.timeout_seconds) as client:
            with client.stream(
                "POST",
                "https://api.openai.com/v1/responses",
                headers=headers,
                json=payload,
            ) as resp:
                if resp.is_error:
                    # Need the body for error mapping.
                    resp.read()
                    _raise_chatgpt_http_error(resp, stage_name)
                text, completed = collect_responses_stream(resp.iter_lines())

        usage = completed.get("usage") if isinstance(completed.get("usage"), dict) else {}
        prompt_tokens = int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
        return LLMResult(
            data=_parse_model_content(text),
            provider=self.provider_name,
            model=self.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            estimated_cost_usd=0.0,
        )
