from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

from app.core.config import get_settings
from app.core.exceptions import AppError

logger = logging.getLogger(__name__)

ISSUER = "https://auth.openai.com"
AUTHORIZATION_ENDPOINT = "https://auth.openai.com/api/accounts/authorize"
TOKEN_ENDPOINT = "https://auth.openai.com/api/accounts/oauth/token"
JWKS_URI = "https://auth.openai.com/.well-known/jwks.json"
DISCOVERY_URI = "https://auth.openai.com/.well-known/openid-configuration"
DYNAMIC_CLIENT_ID = "dynamic_agent_client"
DIRECT_SCOPE = "chatgpt.tokens.use.direct"
REQUESTED_SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
PENDING_TTL_SECONDS = 600
REFRESH_SKEW_SECONDS = 60

_lock = threading.RLock()
_jwks_client: jwt.PyJWKClient | None = None
_discovery: dict[str, Any] | None = None


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _data_dir() -> Path:
    path = get_settings().chatgpt_data_dir
    path.mkdir(parents=True, exist_ok=True)
    return path


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _read_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default
    return data if isinstance(data, dict) else default


def _host_path() -> Path:
    return _data_dir() / "host.json"


def _connections_path() -> Path:
    return _data_dir() / "connections.json"


def _pending_path() -> Path:
    return _data_dir() / "pending.json"


def get_or_create_host_id() -> str:
    with _lock:
        data = _read_json(_host_path(), {})
        host_id = data.get("ext_agent_host_id")
        if isinstance(host_id, str) and host_id.startswith("urn:uuid:"):
            return host_id
        host_id = f"urn:uuid:{uuid.uuid4()}"
        _atomic_write(_host_path(), {"ext_agent_host_id": host_id})
        return host_id


def _load_connections() -> dict[str, Any]:
    return _read_json(_connections_path(), {"connections": {}})


def _save_connections(data: dict[str, Any]) -> None:
    _atomic_write(_connections_path(), data)


def _load_pending() -> dict[str, Any]:
    data = _read_json(_pending_path(), {"attempts": {}})
    attempts = data.get("attempts")
    if not isinstance(attempts, dict):
        attempts = {}
    now = time.time()
    fresh = {
        state: attempt
        for state, attempt in attempts.items()
        if isinstance(attempt, dict) and float(attempt.get("expires_at", 0)) > now
    }
    if fresh != attempts:
        _atomic_write(_pending_path(), {"attempts": fresh})
    return {"attempts": fresh}


def _save_pending(data: dict[str, Any]) -> None:
    _atomic_write(_pending_path(), data)


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _jwks() -> jwt.PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = jwt.PyJWKClient(JWKS_URI, timeout=5)
    return _jwks_client


def _openid_config() -> dict[str, Any]:
    global _discovery
    if _discovery is not None:
        return _discovery
    try:
        with httpx.Client(timeout=10) as client:
            resp = client.get(DISCOVERY_URI)
            resp.raise_for_status()
            body = resp.json()
            if isinstance(body, dict):
                _discovery = body
                return body
    except Exception:
        logger.warning("ChatGPT OpenID discovery failed; using documented endpoints.")
    _discovery = {
        "issuer": ISSUER,
        "authorization_endpoint": AUTHORIZATION_ENDPOINT,
        "token_endpoint": TOKEN_ENDPOINT,
        "jwks_uri": JWKS_URI,
        "revocation_endpoint": "https://auth.openai.com/api/accounts/oauth/revoke",
    }
    return _discovery


def public_connection(account_id: str | uuid.UUID) -> dict[str, Any]:
    settings = get_settings()
    record = get_connection(account_id)
    if record is None:
        return {
            "connected": False,
            "plan_usage_enabled": False,
            "email": None,
            "name": None,
            "client_registered": False,
            "models": [],
            "usage_url": settings.chatgpt_usage_url,
            "redirect_uri": settings.chatgpt_redirect_uri,
        }
    has_tokens = bool(record.get("access_token") or record.get("refresh_token"))
    scopes = _scope_set(record.get("scopes"))
    return {
        "connected": has_tokens and bool(record.get("subject")),
        "plan_usage_enabled": has_tokens and DIRECT_SCOPE in scopes,
        "email": record.get("email"),
        "name": record.get("name"),
        "client_registered": bool(record.get("client_id") and record.get("client_id") != DYNAMIC_CLIENT_ID),
        "models": record.get("models") or [],
        "usage_url": settings.chatgpt_usage_url,
        "redirect_uri": settings.chatgpt_redirect_uri,
    }


def get_connection(account_id: str | uuid.UUID) -> dict[str, Any] | None:
    with _lock:
        connections = _load_connections().get("connections") or {}
        record = connections.get(str(account_id))
        return dict(record) if isinstance(record, dict) else None


def _scope_set(value: Any) -> set[str]:
    if isinstance(value, list):
        return {str(item) for item in value if item}
    if isinstance(value, str):
        return {part for part in value.split() if part}
    return set()


def _save_connection(account_id: str | uuid.UUID, record: dict[str, Any]) -> None:
    with _lock:
        data = _load_connections()
        connections = data.setdefault("connections", {})
        connections[str(account_id)] = record
        _save_connections(data)


def start_chatgpt_authorization(
    *,
    account_id: uuid.UUID,
    user_id: uuid.UUID,
    reconnect: bool = False,
    request_plan_usage: bool = True,
) -> str:
    settings = get_settings()
    host_id = get_or_create_host_id()
    existing = get_connection(account_id)
    issued_client_id = None
    if existing and existing.get("client_id") and existing.get("client_id") != DYNAMIC_CLIENT_ID:
        issued_client_id = str(existing["client_id"])

    verifier, challenge = _pkce_pair()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    redirect_uri = settings.chatgpt_redirect_uri
    scopes = REQUESTED_SCOPES if request_plan_usage else "openid profile email offline_access"

    params: dict[str, str] = {
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "scope": scopes,
        "resource": settings.chatgpt_resource,
        "state": state,
        "nonce": nonce,
        "code_challenge_method": "S256",
        "code_challenge": challenge,
        "ext_agent_host_id": host_id,
    }

    if issued_client_id and (reconnect or existing):
        params["client_id"] = issued_client_id
        if existing and existing.get("id_token"):
            params["id_token_hint"] = str(existing["id_token"])
        if existing and existing.get("email"):
            params["login_hint"] = str(existing["email"])
        if request_plan_usage and existing and DIRECT_SCOPE not in _scope_set(existing.get("scopes")):
            params["prompt"] = "consent"
    else:
        params["client_id"] = DYNAMIC_CLIENT_ID
        params["agent_name_hint"] = settings.chatgpt_app_name

    with _lock:
        pending = _load_pending()
        pending["attempts"][state] = {
            "account_id": str(account_id),
            "user_id": str(user_id),
            "code_verifier": verifier,
            "nonce": nonce,
            "redirect_uri": redirect_uri,
            "client_id": params["client_id"],
            "issued_client_id": issued_client_id,
            "expected_subject": existing.get("subject") if existing and issued_client_id else None,
            "expires_at": time.time() + PENDING_TTL_SECONDS,
        }
        _save_pending(pending)

    authorize = _openid_config().get("authorization_endpoint") or AUTHORIZATION_ENDPOINT
    return f"{authorize}?{urlencode(params)}"


def _consume_pending(state: str) -> dict[str, Any]:
    with _lock:
        pending = _load_pending()
        attempt = pending["attempts"].pop(state, None)
        _save_pending(pending)
    if not isinstance(attempt, dict):
        raise AppError("CHATGPT_AUTH_EXPIRED", "This ChatGPT sign-in attempt expired. Start again from AI settings.", status_code=400)
    return attempt


def verify_id_token(id_token: str, *, client_id: str, nonce: str) -> dict[str, Any]:
    header = jwt.get_unverified_header(id_token)
    if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str) or not header["kid"]:
        raise AppError("CHATGPT_ID_TOKEN_INVALID", "ChatGPT returned an identity token that could not be verified.", status_code=400)
    try:
        key = _jwks().get_signing_key_from_jwt(id_token)
        identity = jwt.decode(
            id_token,
            key.key,
            algorithms=["RS256"],
            issuer=ISSUER,
            audience=client_id,
            options={"require": ["iss", "aud", "sub", "exp", "iat", "nonce"]},
            leeway=5,
        )
    except jwt.PyJWTError as exc:
        raise AppError("CHATGPT_ID_TOKEN_INVALID", "ChatGPT identity verification failed.", status_code=400) from exc

    token_nonce = identity.get("nonce")
    if not isinstance(token_nonce, str) or not secrets.compare_digest(token_nonce.encode(), nonce.encode()):
        raise AppError("CHATGPT_ID_TOKEN_INVALID", "ChatGPT identity verification failed.", status_code=400)
    if not isinstance(identity.get("sub"), str) or not identity["sub"].strip():
        raise AppError("CHATGPT_ID_TOKEN_INVALID", "ChatGPT identity verification failed.", status_code=400)
    return identity


def _token_request(form: dict[str, str]) -> dict[str, Any]:
    token_endpoint = _openid_config().get("token_endpoint") or TOKEN_ENDPOINT
    try:
        with httpx.Client(timeout=30) as client:
            resp = client.post(
                token_endpoint,
                data=form,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
    except httpx.HTTPError as exc:
        raise AppError(
            "CHATGPT_UNREACHABLE",
            "Could not reach ChatGPT to refresh the sign-in. Try again when the network is available.",
            status_code=502,
        ) from exc
    if resp.is_error:
        detail = _oauth_error_detail(resp)
        raise AppError("CHATGPT_TOKEN_EXCHANGE_FAILED", f"ChatGPT token exchange failed: {detail}", status_code=400)
    body = resp.json()
    if not isinstance(body, dict) or not isinstance(body.get("access_token"), str):
        raise AppError("CHATGPT_TOKEN_EXCHANGE_FAILED", "ChatGPT did not return an access token.", status_code=400)
    return body


def _oauth_error_detail(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        if isinstance(body, dict):
            return str(body.get("error_description") or body.get("error") or body.get("detail") or resp.status_code)
    except Exception:
        pass
    return str(resp.status_code)


def complete_chatgpt_callback(query: dict[str, str]) -> dict[str, Any]:
    state = query.get("state") or ""
    if not state:
        raise AppError("CHATGPT_AUTH_INVALID", "ChatGPT sign-in did not return a valid state.", status_code=400)
    attempt = _consume_pending(state)

    if query.get("error"):
        if query.get("error") == "access_denied":
            raise AppError("CHATGPT_AUTH_DENIED", "ChatGPT sign-in was cancelled.", status_code=400)
        raise AppError("CHATGPT_AUTH_FAILED", "ChatGPT sign-in did not complete.", status_code=400)

    code = query.get("code")
    if not code:
        raise AppError("CHATGPT_AUTH_INVALID", "ChatGPT sign-in did not return an authorization code.", status_code=400)

    issued_client_id = query.get("client_id") or attempt.get("issued_client_id") or attempt.get("client_id")
    if not issued_client_id or issued_client_id == DYNAMIC_CLIENT_ID:
        raise AppError("CHATGPT_REGISTRATION_INCOMPLETE", "ChatGPT did not issue a client ID for this app.", status_code=400)
    if attempt.get("issued_client_id") and query.get("client_id") and query["client_id"] != attempt["issued_client_id"]:
        raise AppError("CHATGPT_AUTH_INVALID", "ChatGPT returned a different client registration than this account.", status_code=400)

    # Persist the issued client ID before exchanging a one-time code.
    account_id = attempt["account_id"]
    existing = get_connection(account_id) or {}
    existing["client_id"] = issued_client_id
    existing["ext_agent_host_id"] = get_or_create_host_id()
    _save_connection(account_id, existing)

    settings = get_settings()
    tokens = _token_request(
        {
            "grant_type": "authorization_code",
            "client_id": issued_client_id,
            "code": code,
            "code_verifier": attempt["code_verifier"],
            "redirect_uri": attempt["redirect_uri"],
            "resource": settings.chatgpt_resource,
        }
    )
    id_token = tokens.get("id_token")
    if not isinstance(id_token, str) or not id_token:
        raise AppError("CHATGPT_ID_TOKEN_INVALID", "ChatGPT did not return a verifiable identity.", status_code=400)

    identity = verify_id_token(id_token, client_id=issued_client_id, nonce=attempt["nonce"])
    expected_subject = attempt.get("expected_subject")
    if expected_subject and identity["sub"] != expected_subject:
        raise AppError("CHATGPT_ACCOUNT_MISMATCH", "The ChatGPT account did not match the saved connection.", status_code=400)

    scopes = sorted(_scope_set(tokens.get("scope") or query.get("scope")))
    expires_in = int(tokens.get("expires_in") or 3600)
    record = {
        "email": identity.get("email") or existing.get("email"),
        "name": identity.get("name") or existing.get("name"),
        "issuer": identity.get("iss") or ISSUER,
        "subject": identity["sub"],
        "client_id": issued_client_id,
        "ext_agent_host_id": get_or_create_host_id(),
        "id_token": id_token,
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token") or existing.get("refresh_token"),
        "token_type": tokens.get("token_type") or "Bearer",
        "expires_in": expires_in,
        "expires_at": time.time() + expires_in,
        "scopes": scopes,
        "models": existing.get("models") or [],
        "saved_at": _utcnow().isoformat(),
        "user_id": attempt["user_id"],
    }
    _save_connection(account_id, record)
    return {"account_id": account_id, "connection": public_connection(account_id)}


def _refresh_connection(account_id: str, record: dict[str, Any]) -> dict[str, Any]:
    refresh_token = record.get("refresh_token")
    client_id = record.get("client_id")
    if not refresh_token or not client_id or client_id == DYNAMIC_CLIENT_ID:
        raise AppError(
            "CHATGPT_REAUTH_REQUIRED",
            "Sign in with ChatGPT again to continue using your ChatGPT plan.",
            status_code=401,
        )
    settings = get_settings()
    try:
        tokens = _token_request(
            {
                "grant_type": "refresh_token",
                "client_id": client_id,
                "refresh_token": refresh_token,
                "resource": settings.chatgpt_resource,
            }
        )
    except AppError as exc:
        message = str(exc.message).lower()
        if any(code in message for code in ("invalid_grant", "invalid_refresh_token", "token_expired", "refresh_token")):
            record["access_token"] = None
            record["refresh_token"] = None
            _save_connection(account_id, record)
            raise AppError(
                "CHATGPT_REAUTH_REQUIRED",
                "Sign in with ChatGPT again to continue using your ChatGPT plan.",
                status_code=401,
            ) from exc
        raise

    expires_in = int(tokens.get("expires_in") or 3600)
    record["access_token"] = tokens["access_token"]
    if tokens.get("refresh_token"):
        record["refresh_token"] = tokens["refresh_token"]
    if tokens.get("id_token"):
        record["id_token"] = tokens["id_token"]
    if tokens.get("scope"):
        record["scopes"] = sorted(_scope_set(tokens.get("scope")))
    record["expires_in"] = expires_in
    record["expires_at"] = time.time() + expires_in
    record["saved_at"] = _utcnow().isoformat()
    _save_connection(account_id, record)
    return record


def get_valid_access_token(account_id: str | uuid.UUID) -> str:
    with _lock:
        record = get_connection(account_id)
        if record is None or not record.get("access_token"):
            raise AppError(
                "CHATGPT_NOT_CONNECTED",
                "Connect ChatGPT in AI settings to tailor resumes with your ChatGPT plan.",
                status_code=400,
            )
        if DIRECT_SCOPE not in _scope_set(record.get("scopes")):
            raise AppError(
                "CHATGPT_PLAN_USAGE_DISABLED",
                "ChatGPT plan usage is not enabled for ResumePilot AI. Enable it from AI settings.",
                status_code=400,
            )
        expires_at = float(record.get("expires_at") or 0)
        if expires_at - REFRESH_SKEW_SECONDS <= time.time():
            record = _refresh_connection(str(account_id), record)
        token = record.get("access_token")
        if not isinstance(token, str) or not token:
            raise AppError(
                "CHATGPT_REAUTH_REQUIRED",
                "Sign in with ChatGPT again to continue using your ChatGPT plan.",
                status_code=401,
            )
        return token


def save_connection_models(account_id: str | uuid.UUID, models: list[dict[str, str]]) -> None:
    with _lock:
        record = get_connection(account_id)
        if record is None:
            return
        record["models"] = models
        _save_connection(account_id, record)


def disconnect_chatgpt(account_id: str | uuid.UUID) -> dict[str, Any]:
    record = get_connection(account_id)
    revoked = True
    if record and record.get("refresh_token") and record.get("client_id"):
        revoked = _revoke_refresh_token(str(record["refresh_token"]), str(record["client_id"]))
    if record:
        record["access_token"] = None
        record["refresh_token"] = None
        record["id_token"] = None
        record["scopes"] = []
        record["expires_at"] = 0
        _save_connection(account_id, record)
    status = public_connection(account_id)
    status["revocation_confirmed"] = revoked
    return status


def _revoke_refresh_token(refresh_token: str, client_id: str) -> bool:
    endpoint = _openid_config().get("revocation_endpoint") or "https://auth.openai.com/api/accounts/oauth/revoke"
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.post(
                    endpoint,
                    data={
                        "token": refresh_token,
                        "token_type_hint": "refresh_token",
                        "client_id": client_id,
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
            if resp.status_code == 200:
                return True
            if resp.status_code < 500:
                return False
        except Exception as exc:
            last_error = exc
        time.sleep(0.4 * (2**attempt))
    if last_error:
        logger.warning("ChatGPT session revocation was not confirmed.")
    return False
