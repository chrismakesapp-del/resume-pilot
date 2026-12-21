import re
from datetime import UTC, datetime

LEGACY_DEFAULT_FILENAME_PATTERN = "{CandidateName}_{CompanyName}_{JobTitle}_{Date}_v{Version}.pdf"
PREVIOUS_DEFAULT_FILENAME_PATTERN = "{CandidateName}_{CompanyName}_v{Version}.pdf"
DEFAULT_FILENAME_PATTERN = "{CandidateName}.pdf"
MAX_FILENAME_STEM = 72


def sanitize_filename_segment(value: str, fallback: str = "Unknown", max_len: int = 50) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", (value or "").strip()).strip("_")
    if not cleaned:
        return fallback
    return cleaned[:max_len].strip("_") or fallback


def resolve_filename_pattern(pattern: str | None) -> str:
    fmt = (pattern or DEFAULT_FILENAME_PATTERN).strip()
    if not fmt or fmt in {LEGACY_DEFAULT_FILENAME_PATTERN, PREVIOUS_DEFAULT_FILENAME_PATTERN}:
        return DEFAULT_FILENAME_PATTERN
    return fmt


def build_resume_filename(
    *,
    candidate_name: str,
    company_name: str,
    job_title: str,
    version_number: int = 1,
    pattern: str | None = None,
    date_str: str | None = None,
) -> str:
    fmt = resolve_filename_pattern(pattern)
    if not fmt.lower().endswith(".pdf"):
        fmt = f"{fmt}.pdf"

    today = date_str or datetime.now(UTC).strftime("%Y-%m-%d")
    tokens = {
        "CandidateName": sanitize_filename_segment(candidate_name, "Candidate", 24),
        "CompanyName": sanitize_filename_segment(company_name, "Company", 28),
        "JobTitle": sanitize_filename_segment(job_title, "Role", 24),
        "Date": re.sub(r"[^0-9-]", "", today),
        "Version": f"{max(1, version_number):02d}",
    }

    result = fmt
    for key, val in tokens.items():
        result = result.replace(f"{{{key}}}", val)

    # Final safety scrub against invalid filesystem characters
    stem = result[:-4]
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("_")
    if len(safe_stem) > MAX_FILENAME_STEM:
        safe_stem = safe_stem[:MAX_FILENAME_STEM].rstrip("._-")
    return f"{safe_stem or 'Resume'}.pdf"


def served_resume_filename(
    *,
    candidate_name: str,
    company_name: str = "",
    job_title: str = "",
    version_number: int = 1,
    pattern: str | None = None,
    stored_filename: str | None = None,
) -> str:
    resolved = resolve_filename_pattern(pattern)
    if resolved == DEFAULT_FILENAME_PATTERN:
        return build_resume_filename(
            candidate_name=candidate_name,
            company_name=company_name,
            job_title=job_title,
            version_number=version_number,
            pattern=pattern,
        )
    return stored_filename or build_resume_filename(
        candidate_name=candidate_name,
        company_name=company_name,
        job_title=job_title,
        version_number=version_number,
        pattern=pattern,
    )
