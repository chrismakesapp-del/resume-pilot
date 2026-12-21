import json
import time
from urllib.parse import parse_qs, urlparse

from app.providers.chatgpt_plan_provider import collect_responses_stream
from app.providers.factory import get_llm_provider
from app.services import chatgpt_auth


def _register(client, email: str = "chatgpt.user@example.com"):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "ChatGPTUser!234", "full_name": "ChatGPT User"},
    ).json()


def test_ai_settings_include_chatgpt_provider(client):
    reg = _register(client)
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    account_id = reg["default_account_id"]
    resp = client.get(f"/api/v1/settings/ai?account_id={account_id}", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert any(p["id"] == "chatgpt" for p in body["available_providers"])
    assert body["chatgpt"]["connected"] is False
    assert body["chatgpt"]["redirect_uri"].startswith("http://127.0.0.1:")
    assert body["chatgpt"]["redirect_uri"].endswith("/auth/callback")


def test_chatgpt_connect_starts_pkce_authorization(client):
    reg = _register(client, "connect.user@example.com")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    account_id = reg["default_account_id"]
    resp = client.post(
        "/api/v1/chatgpt/connect",
        headers=headers,
        json={"account_id": account_id},
    )
    assert resp.status_code == 200
    url = resp.json()["authorize_url"]
    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    assert parsed.netloc == "auth.openai.com"
    assert params["client_id"] == ["dynamic_agent_client"]
    assert params["agent_name_hint"] == ["ResumePilot AI"]
    assert params["redirect_uri"][0].startswith("http://127.0.0.1:")
    assert "localhost" not in params["redirect_uri"][0]
    assert params["code_challenge_method"] == ["S256"]
    assert "chatgpt.tokens.use.direct" in params["scope"][0]
    assert params["resource"] == ["https://api.openai.com/v1"]
    assert params["ext_agent_host_id"][0].startswith("urn:uuid:")


def test_chatgpt_callback_rejects_unknown_state(client):
    resp = client.get("/auth/callback?code=abc&state=missing", follow_redirects=False)
    assert resp.status_code == 302
    assert "chatgpt=error" in resp.headers["location"]


def test_chatgpt_callback_saves_connection(client, monkeypatch):
    reg = _register(client, "callback.user@example.com")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    account_id = reg["default_account_id"]
    start = client.post("/api/v1/chatgpt/connect", headers=headers, json={"account_id": account_id}).json()
    state = parse_qs(urlparse(start["authorize_url"]).query)["state"][0]

    monkeypatch.setattr(
        chatgpt_auth,
        "_token_request",
        lambda form: {
            "access_token": "access-token",
            "refresh_token": "refresh-token",
            "id_token": "id-token",
            "token_type": "Bearer",
            "expires_in": 3600,
            "scope": "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct",
        },
    )
    monkeypatch.setattr(
        chatgpt_auth,
        "verify_id_token",
        lambda id_token, client_id, nonce: {
            "sub": "chatgpt-subject",
            "email": "plus.user@example.com",
            "name": "Plus User",
            "iss": "https://auth.openai.com",
            "nonce": nonce,
        },
    )
    monkeypatch.setattr(
        "app.api.v1.chatgpt.list_chatgpt_models",
        lambda account_id: [{"slug": "gpt-4o", "display_name": "GPT-4o"}],
    )

    resp = client.get(
        f"/auth/callback?code=auth-code&state={state}&client_id=oaiapp_test_client",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "chatgpt=connected" in resp.headers["location"]

    connection = client.get(f"/api/v1/chatgpt/connection?account_id={account_id}", headers=headers).json()
    assert connection["connected"] is True
    assert connection["plan_usage_enabled"] is True
    assert connection["email"] == "plus.user@example.com"
    assert "access_token" not in connection
    assert "refresh_token" not in connection

    settings = client.get(f"/api/v1/settings/ai?account_id={account_id}", headers=headers).json()
    assert settings["selected_provider"] == "chatgpt"
    stored = chatgpt_auth.get_connection(account_id)
    assert stored["client_id"] == "oaiapp_test_client"
    assert stored["access_token"] == "access-token"


def test_ai_settings_survive_chatgpt_model_refresh_failure(client, monkeypatch):
    reg = _register(client, "settings.offline@example.com")
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    account_id = reg["default_account_id"]
    monkeypatch.setattr(
        "app.api.v1.prompts_templates.public_connection",
        lambda _account_id: {
            "connected": True,
            "plan_usage_enabled": True,
            "models": [{"slug": "gpt-4o", "display_name": "GPT-4o"}],
        },
    )
    monkeypatch.setattr(
        "app.api.v1.prompts_templates.list_chatgpt_models",
        lambda _account_id: (_ for _ in ()).throw(RuntimeError("getaddrinfo failed")),
    )

    resp = client.get(f"/api/v1/settings/ai?account_id={account_id}", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["chatgpt"]["connected"] is True
    assert body["available_providers"][0]["models"] == ["gpt-4o"]


def test_chatgpt_provider_requires_connection():
    try:
        get_llm_provider(provider_override="chatgpt", allow_dev_fallback=False)
        raise AssertionError("expected ChatGPT connection error")
    except Exception as exc:
        assert "Connect ChatGPT" in str(exc)


def test_collect_responses_stream_waits_for_completed():
    lines = [
        'data: {"type":"response.output_text.delta","delta":"{\\"ok\\":"}',
        'data: {"type":"response.output_text.delta","delta":"true}"}',
        'data: {"type":"response.completed","response":{"output_text":"{\\"ok\\":true}","usage":{"input_tokens":3,"output_tokens":2}}}',
    ]
    text, completed = collect_responses_stream(lines)
    assert json.loads(text) == {"ok": True}
    assert completed["usage"]["output_tokens"] == 2


def test_collect_responses_stream_maps_usage_limit():
    lines = [
        'data: {"type":"response.failed","response":{"error":{"code":"subscription_sharing_usage_limit_exceeded"}}}',
    ]
    try:
        collect_responses_stream(lines)
        raise AssertionError("expected usage limit error")
    except Exception as exc:
        assert "usage limit" in str(exc).lower()


def test_host_id_is_stable():
    first = chatgpt_auth.get_or_create_host_id()
    second = chatgpt_auth.get_or_create_host_id()
    assert first == second
    assert first.startswith("urn:uuid:")


def test_pending_attempt_expires(monkeypatch):
    account_id = "11111111-1111-1111-1111-111111111111"
    url = chatgpt_auth.start_chatgpt_authorization(
        account_id=__import__("uuid").UUID(account_id),
        user_id=__import__("uuid").UUID("22222222-2222-2222-2222-222222222222"),
    )
    state = parse_qs(urlparse(url).query)["state"][0]
    pending = chatgpt_auth._load_pending()
    pending["attempts"][state]["expires_at"] = time.time() - 1
    chatgpt_auth._save_pending(pending)
    try:
        chatgpt_auth.complete_chatgpt_callback({"state": state, "code": "x", "client_id": "oaiapp_x"})
        raise AssertionError("expected expired attempt")
    except Exception as exc:
        assert "expired" in str(exc).lower()
