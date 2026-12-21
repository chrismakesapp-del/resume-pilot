from __future__ import annotations

import base64
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.exceptions import AppError

API_KEY_PROVIDERS = ("openai", "gemini", "grok", "anthropic")


def _keys_dir() -> Path:
    path = get_settings().chatgpt_data_dir.parent / "llm-keys"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _account_file(account_id: str | uuid.UUID) -> Path:
    return _keys_dir() / f"{account_id}.json"


def _fernet() -> Fernet:
    digest = hashlib.sha256(get_settings().jwt_secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _load_account_keys(account_id: str | uuid.UUID) -> dict[str, Any]:
    path = _account_file(account_id)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _save_account_keys(account_id: str | uuid.UUID, payload: dict[str, Any]) -> None:
    path = _account_file(account_id)
    if not payload:
        if path.exists():
            path.unlink()
        return
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _normalize_provider(provider: str) -> str:
    value = (provider or "").strip().lower()
    if value not in API_KEY_PROVIDERS:
        raise AppError("UNSUPPORTED_LLM_PROVIDER", f"{provider} does not use an API key.", status_code=400)
    return value


def save_account_api_key(account_id: str | uuid.UUID, provider: str, api_key: str) -> dict[str, Any]:
    provider_name = _normalize_provider(provider)
    cleaned = (api_key or "").strip()
    if len(cleaned) < 8:
        raise AppError("INVALID_API_KEY", "Enter a valid API secret key.", status_code=400)
    payload = _load_account_keys(account_id)
    payload[provider_name] = {
        "ciphertext": _fernet().encrypt(cleaned.encode("utf-8")).decode("utf-8"),
        "hint": cleaned[-4:],
    }
    _save_account_keys(account_id, payload)
    return public_key_status(account_id, provider_name)


def delete_account_api_key(account_id: str | uuid.UUID, provider: str) -> dict[str, Any]:
    provider_name = _normalize_provider(provider)
    payload = _load_account_keys(account_id)
    payload.pop(provider_name, None)
    _save_account_keys(account_id, payload)
    return public_key_status(account_id, provider_name)


def get_account_api_key(account_id: str | uuid.UUID | None, provider: str) -> str | None:
    if account_id is None:
        return None
    provider_name = (provider or "").strip().lower()
    if provider_name not in API_KEY_PROVIDERS:
        return None
    record = _load_account_keys(account_id).get(provider_name) or {}
    ciphertext = record.get("ciphertext")
    if not ciphertext:
        return None
    try:
        return _fernet().decrypt(str(ciphertext).encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None


def public_key_status(account_id: str | uuid.UUID, provider: str) -> dict[str, Any]:
    provider_name = (provider or "").strip().lower()
    record = _load_account_keys(account_id).get(provider_name) or {}
    hint = str(record.get("hint") or "")
    return {
        "has_user_key": bool(record.get("ciphertext")),
        "key_hint": hint[-4:] if hint else None,
    }


def resolve_provider_api_key(
    provider: str,
    account_id: str | uuid.UUID | None = None,
    env_key: str | None = None,
) -> str | None:
    # User keys from the dashboard are the source of truth. env_key is ignored.
    return get_account_api_key(account_id, provider)
