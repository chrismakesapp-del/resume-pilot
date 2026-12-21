from app.core.exceptions import AppError
from app.providers.factory import get_llm_provider
from app.services.llm_credentials import get_account_api_key


def _register(client, email: str):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "ApiKeyUser!234", "full_name": "API Key User"},
    ).json()


def test_user_api_key_is_stored_privately_and_never_returned(client):
    user = _register(client, "keys.owner@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    account_id = user["default_account_id"]
    secret = "sk-test-user-secret-9876"

    saved = client.patch(
        "/api/v1/settings/ai",
        headers=headers,
        json={
            "account_id": account_id,
            "llm_provider": "openai",
            "llm_model": "gpt-4o",
            "api_key": secret,
        },
    )
    assert saved.status_code == 200
    assert secret not in saved.text

    settings = client.get(f"/api/v1/settings/ai?account_id={account_id}", headers=headers)
    assert settings.status_code == 200
    body = settings.json()
    openai = next(item for item in body["available_providers"] if item["id"] == "openai")
    assert openai["has_user_key"] is True
    assert openai["key_hint"] == "9876"
    assert openai["configured"] is True
    assert secret not in settings.text
    assert get_account_api_key(account_id, "openai") == secret

    llm = get_llm_provider(
        provider_override="openai",
        model_override="gpt-4o",
        allow_dev_fallback=False,
        account_id=account_id,
    )
    assert llm.provider_name == "openai"
    assert llm.api_key == secret


def test_user_api_keys_are_isolated_between_users(client):
    owner = _register(client, "keys.one@example.com")
    other = _register(client, "keys.two@example.com")
    owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    client.patch(
        "/api/v1/settings/ai",
        headers=owner_headers,
        json={
            "account_id": owner["default_account_id"],
            "llm_provider": "anthropic",
            "llm_model": "claude-3-5-haiku-latest",
            "api_key": "sk-ant-owner-secret-1111",
        },
    )

    other_settings = client.get(
        f"/api/v1/settings/ai?account_id={other['default_account_id']}",
        headers=other_headers,
    ).json()
    anthropic = next(item for item in other_settings["available_providers"] if item["id"] == "anthropic")
    assert anthropic["has_user_key"] is False
    assert get_account_api_key(other["default_account_id"], "anthropic") is None

    forbidden = client.get(
        f"/api/v1/settings/ai?account_id={owner['default_account_id']}",
        headers=other_headers,
    )
    assert forbidden.status_code in {403, 404}


def test_user_can_replace_and_clear_saved_api_key(client):
    user = _register(client, "keys.replace@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    account_id = user["default_account_id"]

    client.patch(
        "/api/v1/settings/ai",
        headers=headers,
        json={
            "account_id": account_id,
            "llm_provider": "grok",
            "llm_model": "grok-3",
            "api_key": "xai-first-key-0001",
        },
    )
    client.patch(
        "/api/v1/settings/ai",
        headers=headers,
        json={
            "account_id": account_id,
            "llm_provider": "grok",
            "llm_model": "grok-3",
            "api_key": "xai-second-key-0002",
        },
    )
    assert get_account_api_key(account_id, "grok") == "xai-second-key-0002"

    cleared = client.patch(
        "/api/v1/settings/ai",
        headers=headers,
        json={
            "account_id": account_id,
            "llm_provider": "grok",
            "llm_model": "grok-3",
            "clear_api_key": True,
        },
    )
    assert cleared.status_code == 200
    settings = client.get(f"/api/v1/settings/ai?account_id={account_id}", headers=headers).json()
    grok = next(item for item in settings["available_providers"] if item["id"] == "grok")
    assert grok["has_user_key"] is False
    assert get_account_api_key(account_id, "grok") is None


def test_owner_can_reveal_saved_api_key(client):
    user = _register(client, "keys.reveal@example.com")
    other = _register(client, "keys.reveal.other@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    account_id = user["default_account_id"]
    secret = "sk-gemini-user-secret-2468"

    saved = client.patch(
        "/api/v1/settings/ai",
        headers=headers,
        json={
            "account_id": account_id,
            "llm_provider": "gemini",
            "llm_model": "gemini-2.5-flash",
            "api_key": secret,
        },
    )
    assert saved.status_code == 200
    assert secret not in saved.text

    settings = client.get(f"/api/v1/settings/ai?account_id={account_id}", headers=headers)
    assert settings.status_code == 200
    body = settings.json()
    gemini = next(item for item in body["available_providers"] if item["id"] == "gemini")
    assert gemini["has_user_key"] is True
    assert gemini["configured"] is True
    assert secret not in settings.text
    assert all(item["id"] != "dev_test" for item in body["available_providers"])

    revealed = client.get(
        f"/api/v1/settings/ai/key?account_id={account_id}&provider=gemini",
        headers=headers,
    )
    assert revealed.status_code == 200
    assert revealed.json()["api_key"] == secret

    forbidden = client.get(
        f"/api/v1/settings/ai/key?account_id={account_id}&provider=gemini",
        headers=other_headers,
    )
    assert forbidden.status_code in {403, 404}

    llm = get_llm_provider(
        provider_override="gemini",
        model_override="gemini-2.5-flash",
        allow_dev_fallback=False,
        account_id=account_id,
    )
    assert llm.provider_name == "gemini"
    assert llm.api_key == secret


def test_missing_user_key_does_not_fall_back_to_dev_test(client):
    user = _register(client, "keys.missing@example.com")
    account_id = user["default_account_id"]
    try:
        get_llm_provider(
            provider_override="openai",
            allow_dev_fallback=False,
            account_id=account_id,
        )
        raise AssertionError("Expected missing OpenAI key to fail")
    except AppError as exc:
        assert exc.code == "LLM_NOT_CONFIGURED"
