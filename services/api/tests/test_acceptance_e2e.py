import fitz

from tests.conftest import (
    SYNTHETIC_RESUME_BACKEND,
    SYNTHETIC_RESUME_FRONTEND,
    build_synthetic_docx,
    build_synthetic_pdf,
)


def test_full_end_to_end_acceptance_scenario(client):
    """
    Executes the complete ResumePilot AI end-to-end acceptance workflow:
    registration -> login -> account -> 2 isolated profiles -> PDF & DOCX uploads ->
    job extraction & duplicate detection -> 8-stage tailoring -> PDF verification ->
    manual edit -> upload event -> confirm submission -> regeneration without overwriting ->
    company search & interview prep package -> zero cross-profile leakage.
    """
    # 1. Register & Login
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "candidate@example.com",
            "password": "CandidatePassword!123",
            "full_name": "Alex Rivera",
        },
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "candidate@example.com", "password": "CandidatePassword!123"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # 2. Use the user's single account created at registration
    account_id = reg.json()["default_account_id"]
    assert account_id
    rename = client.patch(
        f"/api/v1/accounts/{account_id}",
        headers=headers,
        json={"name": "2026 Job Search Workspace"},
    )
    assert rename.status_code == 200
    duplicate = client.post(
        "/api/v1/accounts",
        headers=headers,
        json={"name": "Second Workspace"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "ACCOUNT_ALREADY_EXISTS"

    # 3. Create two distinct professional profiles
    prof_a = client.post(
        f"/api/v1/accounts/{account_id}/profiles",
        headers=headers,
        json={
            "label": "Backend & AI Track",
            "full_name": "Alex Rivera",
            "email": "alex.rivera@example.com",
            "location": "Austin, TX",
            "headline": "Senior Backend & AI Platform Engineer",
            "preferred_length": "2-page",
            "is_default": True,
        },
    ).json()
    prof_b = client.post(
        f"/api/v1/accounts/{account_id}/profiles",
        headers=headers,
        json={
            "label": "Frontend Systems Track",
            "full_name": "Jordan Chen",
            "email": "jordan.chen@example.com",
            "location": "Seattle, WA",
            "headline": "Staff Frontend & Design Systems Engineer",
            "preferred_length": "2-page",
        },
    ).json()
    profile_a_id = prof_a["id"]
    profile_b_id = prof_b["id"]

    # 4. Upload different primary resumes (PDF for Profile A, DOCX for Profile B)
    pdf_bytes = build_synthetic_pdf(SYNTHETIC_RESUME_BACKEND)
    docx_bytes = build_synthetic_docx(SYNTHETIC_RESUME_FRONTEND)

    up_a = client.post(
        f"/api/v1/profiles/{profile_a_id}/primary-resumes",
        headers=headers,
        files={"file": ("alex_primary.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Alex Primary Backend Resume"},
    )
    assert up_a.status_code == 201, up_a.text
    primary_a_ver_id = up_a.json()["active_version"]["id"]
    assert up_a.json()["active_version"]["structured_json"]["identity"]["full_name"] == "Alex Rivera"
    assert len(up_a.json()["active_version"]["structured_json"]["experience"]) >= 2

    up_b = client.post(
        f"/api/v1/profiles/{profile_b_id}/primary-resumes",
        headers=headers,
        files={
            "file": (
                "jordan_primary.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"title": "Jordan Primary Frontend Resume"},
    )
    assert up_b.status_code == 201, up_b.text
    assert up_b.json()["active_version"]["structured_json"]["identity"]["full_name"] == "Jordan Chen"

    # Reject invalid file extension / magic bytes
    bad_up = client.post(
        f"/api/v1/profiles/{profile_a_id}/primary-resumes",
        headers=headers,
        files={"file": ("malicious.pdf", b"NOT_A_REAL_PDF", "application/pdf")},
    )
    assert bad_up.status_code == 400

    # 5. Extract and store Job Description (simulating Chrome extension extraction)
    job_html = """
    <html><head>
      <script type="application/ld+json">
      {
        "@context": "https://schema.org/",
        "@type": "JobPosting",
        "title": "Senior AI Platform Engineer",
        "hiringOrganization": {"@type": "Organization", "name": "Helios AI Systems"},
        "employmentType": "FULL_TIME",
        "jobLocationType": "TELECOMMUTE",
        "identifier": {"value": "HELIOS-9842"},
        "description": "We are hiring a Senior AI Platform Engineer with 5+ years of experience in Python, FastAPI, PostgreSQL, Redis, Celery, Docker, Kubernetes, AWS, and Rust. Responsibilities include designing multi-tenant AI APIs and high-throughput asynchronous pipelines."
      }
      </script>
    </head><body></body></html>
    """
    ext_resp = client.post(
        "/api/v1/jobs/extract",
        headers=headers,
        json={
            "url": "https://boards.greenhouse.io/heliosai/jobs/9842?utm_source=linkedin",
            "raw_html": job_html,
        },
    )
    assert ext_resp.status_code == 200
    extracted = ext_resp.json()
    assert extracted["company_name"] == "Helios AI Systems"
    assert extracted["source_platform"] == "greenhouse"
    assert extracted["extraction_method"] == "json_ld"
    assert "utm_source" not in (extracted["canonical_url"] or "")

    job_resp = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "account_id": account_id,
            **{k: extracted[k] for k in [
                "company_name", "original_title", "normalized_title", "location",
                "salary_range", "employment_type", "work_mode", "source_platform",
                "original_url", "canonical_url", "external_job_id",
                "raw_description", "cleaned_description",
                "extraction_method", "extraction_confidence",
            ]},
        },
    )
    assert job_resp.status_code == 201
    job_id = job_resp.json()["id"]
    assert job_resp.json()["is_duplicate"] is False

    # Re-saving the same job before confirmation reuses the record without treating it as tracked
    dup_resp = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "account_id": account_id,
            "company_name": "Helios AI Systems",
            "original_title": "Senior AI Platform Engineer",
            "original_url": "https://boards.greenhouse.io/heliosai/jobs/9842",
            "external_job_id": "HELIOS-9842",
            "raw_description": extracted["raw_description"],
        },
    )
    assert dup_resp.status_code == 201
    assert dup_resp.json()["id"] == job_id
    assert dup_resp.json()["is_duplicate"] is False

    # 6. Generate Tailored Resume for Profile A (idempotent)
    gen_resp = client.post(
        "/api/v1/resume-generations",
        headers={**headers, "Idempotency-Key": "helios-v1-key"},
        json={
            "account_id": account_id,
            "profile_id": profile_a_id,
            "job_posting_id": job_id,
            "custom_instructions": "Emphasize FastAPI, PostgreSQL, and Celery experience.",
        },
    )
    assert gen_resp.status_code == 202, gen_resp.text
    task = gen_resp.json()
    assert task["status"] == "completed", task
    assert task["progress_percent"] == 100
    application_id = task["application_id"]
    tailored_resume_id = task["tailored_resume_id"]
    version_1_id = task["tailored_resume_version_id"]

    unconfirmed = client.get(
        f"/api/v1/applications?account_id={account_id}",
        headers=headers,
    )
    assert unconfirmed.status_code == 200
    assert unconfirmed.json()["total"] == 0
    unconfirmed_resumes = client.get(
        f"/api/v1/tailored-resumes?account_id={account_id}",
        headers=headers,
    )
    assert unconfirmed_resumes.status_code == 200
    assert unconfirmed_resumes.json()["items"] == []
    unconfirmed_jobs = client.get(
        f"/api/v1/jobs/search?account_id={account_id}&q=Helios",
        headers=headers,
    )
    assert unconfirmed_jobs.status_code == 200
    assert unconfirmed_jobs.json() == []

    # Idempotency check returns exact same task
    idem_resp = client.post(
        "/api/v1/resume-generations",
        headers={**headers, "Idempotency-Key": "helios-v1-key"},
        json={
            "account_id": account_id,
            "profile_id": profile_a_id,
            "job_posting_id": job_id,
        },
    )
    assert idem_resp.json()["id"] == task["id"]

    # 7. Inspect tailored resume, validation report, gaps, and primary diff
    tr_detail = client.get(f"/api/v1/tailored-resumes/{tailored_resume_id}", headers=headers)
    assert tr_detail.status_code == 200
    tr_data = tr_detail.json()
    assert tr_data["primary_resume_version_id"] == primary_a_ver_id
    assert tr_data["selected_version"]["structured_json"]
    assert "Jordan Chen" not in str(tr_data["selected_version"]["structured_json"])
    assert "Aurora Design Labs" not in str(tr_data["selected_version"]["structured_json"])
    assert tr_data["selected_version"]["download_filename"] == "Alex_Rivera.pdf"
    assert tr_data["selected_version"]["match_score"] is not None
    assert tr_data["selected_version"]["match_score"] > 0

    # 8. Preview HTML & Download real selectable ATS-friendly PDF
    preview_resp = client.get(
        f"/api/v1/tailored-resumes/{tailored_resume_id}/preview-html", headers=headers
    )
    assert preview_resp.status_code == 200
    assert "Alex Rivera" in preview_resp.text
    assert "Nimbus Cloud Systems" in preview_resp.text

    dl_resp = client.get(
        f"/api/v1/tailored-resumes/{tailored_resume_id}/download", headers=headers
    )
    assert dl_resp.status_code == 200
    assert dl_resp.headers["content-type"] == "application/pdf"
    assert dl_resp.content.startswith(b"%PDF-")

    # Verify PDF contains real selectable text via PyMuPDF
    pdf_doc = fitz.open(stream=dl_resp.content, filetype="pdf")
    extracted_pdf_text = "\n".join(p.get_text("text") for p in pdf_doc)
    pdf_doc.close()
    assert "Alex Rivera" in extracted_pdf_text
    assert "Nimbus Cloud Systems" in extracted_pdf_text
    assert "FastAPI" in extracted_pdf_text

    # 9. Record Upload Event (verified) -> status becomes 'resume_uploaded', NOT 'applied'
    up_ev = client.post(
        f"/api/v1/applications/{application_id}/upload-events",
        headers=headers,
        json={
            "tailored_resume_version_id": version_1_id,
            "target_url": "https://boards.greenhouse.io/heliosai/jobs/9842#app",
            "platform": "greenhouse",
            "adapter_name": "greenhouse_upload_adapter",
            "status": "verified",
            "verification_method": "input_files_and_dom_filename",
        },
    )
    assert up_ev.status_code == 201
    app_after_upload = client.get(f"/api/v1/applications/{application_id}", headers=headers).json()
    assert app_after_upload["status"] == "resume_uploaded"
    assert app_after_upload["submitted_resume_version_id"] is None

    # 10. Explicitly confirm submission -> status becomes 'applied' & locks v01
    conf = client.post(
        f"/api/v1/applications/{application_id}/confirm-submission",
        headers=headers,
        json={
            "tailored_resume_version_id": version_1_id,
            "note": "Submitted via Greenhouse form.",
        },
    )
    assert conf.status_code == 200
    assert conf.json()["status"] == "applied"
    assert conf.json()["submitted_resume_version_id"] == version_1_id
    tracked_dup = client.post(
        "/api/v1/jobs",
        headers=headers,
        json={
            "account_id": account_id,
            "company_name": "Helios AI Systems",
            "original_title": "Senior AI Platform Engineer",
            "original_url": "https://boards.greenhouse.io/heliosai/jobs/9842",
            "external_job_id": "HELIOS-9842",
            "raw_description": extracted["raw_description"],
        },
    )
    assert tracked_dup.status_code == 201
    assert tracked_dup.json()["is_duplicate"] is True

    # 11. Regenerate a new resume version (v02) AND create manual edit (v03) -> MUST NOT overwrite submitted v01!
    regen = client.post(
        "/api/v1/resume-generations",
        headers=headers,
        json={
            "account_id": account_id,
            "profile_id": profile_a_id,
            "job_posting_id": job_id,
            "application_id": application_id,
            "custom_instructions": "Highlight AWS S3 and Terraform experience.",
        },
    )
    assert regen.status_code == 202
    assert regen.json()["status"] == "completed"
    version_2_id = regen.json()["tailored_resume_version_id"]
    assert version_2_id != version_1_id

    edited_struct = dict(tr_data["selected_version"]["structured_json"])
    edited_struct["summary"] = (edited_struct.get("summary") or "") + " Available immediately."
    manual = client.post(
        f"/api/v1/tailored-resumes/{tailored_resume_id}/versions",
        headers=headers,
        json={"structured_resume": edited_struct, "change_note": "Added availability note"},
    )
    assert manual.status_code == 201
    assert manual.json()["version_number"] == 3
    assert manual.json()["source_type"] == "manual_edit"

    # Verify submitted_resume_version_id is STILL v01
    app_final = client.get(f"/api/v1/applications/{application_id}", headers=headers).json()
    assert app_final["submitted_resume_version_id"] == version_1_id
    assert len(app_final["tailored_resume_versions"]) == 3

    # 12. Search applications by company & inspect Interview Preparation Workspace
    search = client.get(
        f"/api/v1/applications?account_id={account_id}&q=Helios",
        headers=headers,
    )
    assert search.status_code == 200
    assert search.json()["total"] == 1
    assert search.json()["items"][0]["company_name"] == "Helios AI Systems"
    confirmed_resumes = client.get(
        f"/api/v1/tailored-resumes?account_id={account_id}",
        headers=headers,
    )
    assert confirmed_resumes.status_code == 200
    assert any(item["id"] == tailored_resume_id for item in confirmed_resumes.json()["items"])
    confirmed_jobs = client.get(
        f"/api/v1/jobs/search?account_id={account_id}&q=Helios",
        headers=headers,
    )
    assert confirmed_jobs.status_code == 200
    assert any(item["id"] == job_id for item in confirmed_jobs.json())

    prep = client.get(f"/api/v1/applications/{application_id}/interview-prep", headers=headers)
    assert prep.status_code == 200
    prep_data = prep.json()
    assert prep_data["confirmed_submitted_resume"]["id"] == version_1_id
    assert prep_data["confirmed_submitted_resume"]["is_confirmed_submitted"] is True
    assert "Senior AI Platform Engineer" in prep_data["job_posting"]["cleaned_description"]
    assert len(prep_data["all_generated_versions"]) == 3

    prep_pkg = client.get(
        f"/api/v1/applications/{application_id}/interview-prep/package?format=markdown",
        headers=headers,
    )
    assert prep_pkg.status_code == 200
    assert "Helios AI Systems" in prep_pkg.text

    # 13. Dashboard KPIs reflect real persisted state
    dash = client.get(f"/api/v1/accounts/{account_id}/dashboard", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["kpis"]["total_profiles"] == 2
    assert dash.json()["kpis"]["total_applications"] == 1
    assert dash.json()["kpis"]["total_generated_resumes"] == 3
