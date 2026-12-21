from tests.conftest import SYNTHETIC_RESUME_BACKEND, build_synthetic_pdf


def test_prompts_templates_versions_and_profile_features(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "poweruser@example.com",
            "password": "PowerUser!1234",
            "full_name": "Morgan Ellis",
        },
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    account_id = reg["default_account_id"]

    # Create profile and duplicate it
    prof = client.post(
        f"/api/v1/accounts/{account_id}/profiles",
        headers=headers,
        json={
            "label": "ML Systems",
            "full_name": "Morgan Ellis",
            "email": "morgan@example.com",
            "headline": "Staff ML Platform Engineer",
        },
    ).json()
    profile_id = prof["id"]

    dup = client.post(f"/api/v1/profiles/{profile_id}/duplicate", headers=headers)
    assert dup.status_code == 201
    assert "(Copy)" in dup.json()["label"]

    # Add verified supplementary experience
    ve = client.post(
        f"/api/v1/profiles/{profile_id}/verified-experiences",
        headers=headers,
        json={
            "category": "open_source",
            "title": "Maintainer of FastVector",
            "organization": "Open Source",
            "date_range": "2023 - Present",
            "description": "Built high-throughput Python vector indexing utilities.",
            "skills_json": ["Python", "SIMD"],
        },
    )
    assert ve.status_code == 201
    assert len(client.get(f"/api/v1/profiles/{profile_id}/verified-experiences", headers=headers).json()) == 1

    # Upload primary resume v1, review/confirm to create v2, then switch back to v1
    pdf = build_synthetic_pdf(SYNTHETIC_RESUME_BACKEND)
    up = client.post(
        f"/api/v1/profiles/{profile_id}/primary-resumes",
        headers=headers,
        files={"file": ("morgan_v1.pdf", pdf, "application/pdf")},
    ).json()
    pr_id = up["id"]
    v1_id = up["active_version"]["id"]
    struct = dict(up["active_version"]["structured_json"])
    struct["headline"] = "Staff ML Platform & Distributed Systems Engineer"

    v2 = client.patch(
        f"/api/v1/primary-resumes/{pr_id}/versions/{v1_id}",
        headers=headers,
        json={"structured_resume": struct, "is_confirmed": True},
    )
    assert v2.status_code == 200
    assert v2.json()["version_number"] == 2

    versions = client.get(f"/api/v1/primary-resumes/{pr_id}/versions", headers=headers).json()
    assert len(versions) == 2

    act = client.post(
        f"/api/v1/primary-resumes/{pr_id}/activate",
        headers=headers,
        json={"version_id": v1_id},
    )
    assert act.status_code == 200
    assert act.json()["active_version_id"] == v1_id

    # Prompt templates CRUD & versioning
    prompts = client.get(f"/api/v1/prompts?account_id={account_id}", headers=headers).json()
    assert any(p["scope"] == "global" and p["is_default"] for p in prompts)

    custom_p = client.post(
        "/api/v1/prompts",
        headers=headers,
        json={
            "scope": "account",
            "account_id": account_id,
            "name": "Concise Staff IC Prompt",
            "prompt_text": "Emphasize system design ownership, reliability metrics, and crisp American English bullets without fabrication.",
            "is_default": True,
        },
    )
    assert custom_p.status_code == 201
    p_id = custom_p.json()["id"]

    p_v2 = client.post(
        f"/api/v1/prompts/{p_id}/versions",
        headers=headers,
        json={"prompt_text": "Updated concise Staff IC tailoring prompt emphasizing distributed systems and measurable reliability."},
    )
    assert p_v2.status_code == 201
    assert p_v2.json()["version_number"] == 2

    # Resume templates CRUD & versioning
    templates = client.get(f"/api/v1/templates?account_id={account_id}", headers=headers).json()
    assert any(t["slug"] == "classic-ats" for t in templates)

    custom_t = client.post(
        "/api/v1/templates",
        headers=headers,
        json={
            "account_id": account_id,
            "name": "Minimal Clean Mono",
            "slug": "minimal-clean-mono",
            "html_template": "<!DOCTYPE html><html><body><h1>{{ resume.identity.full_name }}</h1></body></html>",
            "css_styles": "body { font-family: Arial, sans-serif; }",
        },
    )
    assert custom_t.status_code == 201

    # AI and Storage settings
    ai_get = client.get(f"/api/v1/settings/ai?account_id={account_id}", headers=headers)
    assert ai_get.status_code == 200
    assert any(p["id"] == "grok" for p in ai_get.json()["available_providers"])

    ai_upd = client.patch(
        "/api/v1/settings/ai",
        headers=headers,
        json={"account_id": account_id, "llm_provider": "dev_test", "llm_model": "dev-deterministic-v1"},
    )
    assert ai_upd.status_code == 200

    st_get = client.get(f"/api/v1/settings/storage?account_id={account_id}", headers=headers)
    assert st_get.status_code == 200
    assert st_get.json()["encryption_at_rest"] == "AES256"
