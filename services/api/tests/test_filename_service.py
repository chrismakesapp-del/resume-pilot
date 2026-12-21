from app.services.filename_service import (
    LEGACY_DEFAULT_FILENAME_PATTERN,
    PREVIOUS_DEFAULT_FILENAME_PATTERN,
    build_resume_filename,
    served_resume_filename,
)


def test_default_filename_uses_candidate_name_only():
    name = build_resume_filename(
        candidate_name="Chris Ahn",
        company_name="Procore Technologies, Inc.",
        job_title="Staff Forward Deployed AI Engineer",
        version_number=4,
        pattern=LEGACY_DEFAULT_FILENAME_PATTERN,
    )
    assert name == "Chris_Ahn.pdf"
    assert "Procore" not in name
    assert "Staff_Forward_Deployed" not in name
    assert "2026-" not in name


def test_previous_default_filename_also_uses_candidate_name_only():
    name = build_resume_filename(
        candidate_name="Chris Ahn",
        company_name="Procore Technologies, Inc.",
        job_title="Staff Forward Deployed AI Engineer",
        version_number=8,
        pattern=PREVIOUS_DEFAULT_FILENAME_PATTERN,
    )
    assert name == "Chris_Ahn.pdf"


def test_custom_pattern_can_still_include_role():
    name = build_resume_filename(
        candidate_name="Alex Rivera",
        company_name="Helios AI Systems",
        job_title="Senior AI Platform Engineer",
        version_number=1,
        pattern="{CandidateName}_{CompanyName}_{JobTitle}_v{Version}.pdf",
    )
    assert name.startswith("Alex_Rivera_Helios_AI_Systems_Senior_AI_Platform_")
    assert name.endswith("_v01.pdf")
    assert len(name) <= 76


def test_served_filename_rewrites_stored_company_version_name():
    name = served_resume_filename(
        candidate_name="Chris Ahn",
        company_name="Procore Technologies, Inc.",
        job_title="Staff Forward Deployed AI Engineer",
        version_number=8,
        pattern=LEGACY_DEFAULT_FILENAME_PATTERN,
        stored_filename="Chris_Ahn_Procore_Technologies_Inc_v08.pdf",
    )
    assert name == "Chris_Ahn.pdf"
