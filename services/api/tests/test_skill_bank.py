from app.services.skill_bank import build_verified_skill_bank, flatten_skills, merge_skill_categories
from app.workflows.validator import validate_tailored_resume
from tests.conftest import SYNTHETIC_RESUME_BACKEND, build_synthetic_pdf


def test_merge_skill_categories_keeps_extra_verified_skills():
    resume_skills = [{"category": "Languages", "skills": ["Python", "SQL"]}]
    existing = [
        {"category": "Languages", "skills": ["Python"]},
        {"category": "Additional verified skills", "skills": ["LangGraph", "Airflow"]},
    ]
    merged = merge_skill_categories(existing, resume_skills)
    skills = {skill.lower() for skill in flatten_skills(merged)}
    assert "python" in skills
    assert "sql" in skills
    assert "langgraph" in skills
    assert "airflow" in skills


def test_skill_bank_skills_are_supported_during_validation():
    primary = {
        "identity": {"full_name": "Alex Rivera", "email": "alex.rivera@example.com"},
        "headline": "Backend Engineer",
        "summary": "Backend engineer.",
        "skill_categories": [{"category": "Core", "skills": ["Python"]}],
        "experience": [
            {
                "company": "Nimbus Cloud",
                "title": "Senior Engineer",
                "start_date": "Jan 2022",
                "end_date": "Present",
                "bullets": ["Built FastAPI services."],
                "projects": [],
            }
        ],
        "projects": [],
        "education": [],
        "certifications": [],
        "additional_sections": [],
    }
    tailored = {
        **primary,
        "skill_categories": [{"category": "Core", "skills": ["Python", "LangGraph"]}],
    }
    blocked = validate_tailored_resume(primary_resume=primary, tailored_resume=tailored)
    assert blocked["passed"] is False
    assert any(issue["code"] == "UNSUPPORTED_SKILL" for issue in blocked["issues"])

    allowed = validate_tailored_resume(
        primary_resume=primary,
        tailored_resume=tailored,
        verified_skill_bank=[{"category": "Additional verified skills", "skills": ["LangGraph"]}],
    )
    assert allowed["passed"] is True, allowed


def test_primary_resume_upload_preserves_extra_skill_bank_entries(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "skillbank@example.com",
            "password": "StrongPassword!123",
            "full_name": "Skill Bank Tester",
        },
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    account_id = reg["default_account_id"]
    profile = client.post(
        f"/api/v1/accounts/{account_id}/profiles",
        headers=headers,
        json={
            "label": "Backend",
            "full_name": "Alex Rivera",
            "email": "alex.rivera@example.com",
        },
    ).json()
    profile_id = profile["id"]

    pdf = build_synthetic_pdf(SYNTHETIC_RESUME_BACKEND)
    uploaded = client.post(
        f"/api/v1/profiles/{profile_id}/primary-resumes",
        headers=headers,
        files={"file": ("alex_v1.pdf", pdf, "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text

    current = client.get(f"/api/v1/profiles/{profile_id}", headers=headers).json()
    bank = list(current["technical_skills_json"] or [])
    bank.append({"category": "Additional verified skills", "skills": ["LangGraph"]})
    patched = client.patch(
        f"/api/v1/profiles/{profile_id}",
        headers=headers,
        json={"technical_skills_json": bank},
    )
    assert patched.status_code == 200, patched.text

    reuploaded = client.post(
        f"/api/v1/profiles/{profile_id}/primary-resumes",
        headers=headers,
        files={"file": ("alex_v2.pdf", pdf, "application/pdf")},
    )
    assert reuploaded.status_code == 201, reuploaded.text
    refreshed = client.get(f"/api/v1/profiles/{profile_id}", headers=headers).json()
    skills = {skill.lower() for skill in flatten_skills(refreshed["technical_skills_json"])}
    assert "python" in skills
    assert "langgraph" in skills

    verified = build_verified_skill_bank(
        profile_skills=refreshed["technical_skills_json"],
        primary_resume=reuploaded.json()["active_version"]["structured_json"],
    )
    assert "LangGraph" in flatten_skills(verified)
