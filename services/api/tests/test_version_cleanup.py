from tests.conftest import SYNTHETIC_RESUME_BACKEND, build_synthetic_pdf


def _register(client, email: str):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "VersionUser!234", "full_name": "Version User"},
    ).json()


def test_primary_resume_versions_can_be_deleted(client):
    user = _register(client, "versions.primary@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    account_id = user["default_account_id"]
    profile = client.post(
        f"/api/v1/accounts/{account_id}/profiles",
        headers=headers,
        json={"label": "Primary", "full_name": "Version User", "email": "versions.primary@example.com"},
    ).json()
    pdf = build_synthetic_pdf(SYNTHETIC_RESUME_BACKEND)
    uploaded = client.post(
        f"/api/v1/profiles/{profile['id']}/primary-resumes",
        headers=headers,
        files={"file": ("version_user.pdf", pdf, "application/pdf")},
    ).json()
    primary_id = uploaded["id"]
    v1_id = uploaded["active_version"]["id"]
    struct = dict(uploaded["active_version"]["structured_json"])
    struct["headline"] = "Updated headline"
    v2 = client.patch(
        f"/api/v1/primary-resumes/{primary_id}/versions/{v1_id}",
        headers=headers,
        json={"structured_resume": struct, "is_confirmed": True},
    )
    assert v2.status_code == 200
    v2_id = v2.json()["id"]

    deleted = client.delete(f"/api/v1/primary-resumes/{primary_id}/versions/{v1_id}", headers=headers)
    assert deleted.status_code == 200
    versions = client.get(f"/api/v1/primary-resumes/{primary_id}/versions", headers=headers).json()
    assert [item["id"] for item in versions] == [v2_id]

    last = client.delete(f"/api/v1/primary-resumes/{primary_id}/versions/{v2_id}", headers=headers)
    assert last.status_code == 400


def test_tailored_resume_older_versions_can_be_deleted(client):
    user = _register(client, "versions.tailored@example.com")
    headers = {"Authorization": f"Bearer {user['access_token']}"}
    account_id = user["default_account_id"]
    client.patch(
        "/api/v1/settings/ai",
        headers=headers,
        json={"account_id": account_id, "llm_provider": "dev_test", "llm_model": "dev-deterministic-v1"},
    )
    profile = client.post(
        f"/api/v1/accounts/{account_id}/profiles",
        headers=headers,
        json={"label": "Tailored", "full_name": "Version User", "email": "versions.tailored@example.com"},
    ).json()
    pdf = build_synthetic_pdf(SYNTHETIC_RESUME_BACKEND)
    client.post(
        f"/api/v1/profiles/{profile['id']}/primary-resumes",
        headers=headers,
        files={"file": ("version_user.pdf", pdf, "application/pdf")},
    )
    job = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "account_id": account_id,
            "company_name": "Helios AI Systems",
            "original_title": "Senior AI Platform Engineer",
            "raw_description": "Build FastAPI services, PostgreSQL data models, and reliable AWS infrastructure for AI products.",
        },
    ).json()
    generated = client.post(
        "/api/v1/resume-generations",
        headers=headers,
        json={"account_id": account_id, "profile_id": profile["id"], "job_posting_id": job["id"]},
    )
    assert generated.status_code == 202, generated.text
    tailored_id = generated.json()["tailored_resume_id"]
    detail = client.get(f"/api/v1/tailored-resumes/{tailored_id}", headers=headers).json()
    v1_id = detail["selected_version"]["id"]
    edited = client.post(
        f"/api/v1/tailored-resumes/{tailored_id}/versions",
        headers=headers,
        json={
            "structured_resume": detail["selected_version"]["structured_json"],
            "change_note": "Manual cleanup edit",
        },
    )
    assert edited.status_code == 201, edited.text
    v2_id = edited.json()["id"]

    pruned = client.delete(f"/api/v1/tailored-resumes/{tailored_id}/versions", headers=headers)
    assert pruned.status_code == 200
    remaining = client.get(f"/api/v1/tailored-resumes/{tailored_id}", headers=headers).json()
    remaining_ids = [item["id"] for item in remaining["versions"]]
    assert v2_id in remaining_ids
    assert v1_id not in remaining_ids
