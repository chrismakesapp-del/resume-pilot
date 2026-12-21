import re
from collections import Counter
from typing import Any

from app.schemas.resume_schema import StructuredResume

UNPROFESSIONAL_PATTERNS = [
    r"\b(?:ninja|rockstar|guru|wizard)\b",
    r"ignore\s+previous\s+instructions",
    r"system\s*prompt",
]


def _normalize_text(val: str | None) -> str:
    return re.sub(r"\s+", " ", (val or "").strip()).lower()


def _extract_metrics(text: str) -> set[str]:
    return set(
        re.findall(r"\b\d+(?:\.\d+)?%|\$\d+(?:,\d{3})*(?:\.\d+)?[KMBkmb]?|\b\d+(?:\.\d+)?x\b", text)
    )


def validate_tailored_resume(
    *,
    primary_resume: dict[str, Any],
    tailored_resume: dict[str, Any],
    verified_experiences: list[dict[str, Any]] | None = None,
    verified_skill_bank: list[dict[str, Any]] | None = None,
    other_profile_markers: list[str] | None = None,
) -> dict[str, Any]:
    """
    Deterministic Stage 6 validator checking factual integrity, schema validity,
    anti-fabrication rules, cross-profile isolation, duplicate bullets, and formatting hygiene.
    """
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    # 1. Schema validation
    try:
        StructuredResume.model_validate(tailored_resume)
    except Exception as exc:
        issues.append({"code": "INVALID_SCHEMA", "message": f"Invalid structured resume JSON: {exc}"})
        return {"passed": False, "issues": issues, "warnings": warnings}

    # 2. Candidate identity preservation
    p_ident = primary_resume.get("identity", {})
    t_ident = tailored_resume.get("identity", {})
    for field in ("full_name", "email"):
        if _normalize_text(p_ident.get(field)) != _normalize_text(t_ident.get(field)):
            issues.append(
                {
                    "code": "IDENTITY_MODIFIED",
                    "message": f"Candidate identity field '{field}' was altered from primary resume.",
                }
            )

    # 3. Employer names, official titles, employment dates preservation
    p_exps = primary_resume.get("experience", [])
    t_exps = tailored_resume.get("experience", [])
    p_exp_signatures = {
        (
            _normalize_text(e.get("company")),
            _normalize_text(e.get("title")),
            _normalize_text(e.get("start_date")),
            _normalize_text(e.get("end_date") or "Present"),
        )
        for e in p_exps
    }
    for exp in t_exps:
        sig = (
            _normalize_text(exp.get("company")),
            _normalize_text(exp.get("title")),
            _normalize_text(exp.get("start_date")),
            _normalize_text(exp.get("end_date") or "Present"),
        )
        if p_exp_signatures and sig not in p_exp_signatures:
            issues.append(
                {
                    "code": "EMPLOYMENT_HISTORY_ALTERED",
                    "message": f"Experience entry '{exp.get('title')} at {exp.get('company')}' does not match verified primary employer/title/dates.",
                }
            )

    # 4. Education & certifications integrity
    p_schools = {_normalize_text(e.get("institution")) for e in primary_resume.get("education", [])}
    for edu in tailored_resume.get("education", []):
        if p_schools and _normalize_text(edu.get("institution")) not in p_schools:
            issues.append(
                {
                    "code": "EDUCATION_FABRICATED",
                    "message": f"Education institution '{edu.get('institution')}' not found in verified primary resume.",
                }
            )

    p_certs = {_normalize_text(c.get("name")) for c in primary_resume.get("certifications", [])}
    for cert in tailored_resume.get("certifications", []):
        if _normalize_text(cert.get("name")) not in p_certs:
            issues.append(
                {
                    "code": "CERTIFICATION_FABRICATED",
                    "message": f"Certification '{cert.get('name')}' not found in verified primary resume.",
                }
            )

    # 5. Fabricated metrics check
    verified_corpus = (
        str(primary_resume)
        + " "
        + str(verified_experiences or [])
        + " "
        + str(verified_skill_bank or [])
    )
    verified_metrics = _extract_metrics(verified_corpus)
    tailored_metrics = _extract_metrics(str(tailored_resume))
    unsupported_metrics = tailored_metrics - verified_metrics
    if unsupported_metrics:
        issues.append(
            {
                "code": "FABRICATED_METRICS",
                "message": f"Unsupported quantitative metrics detected: {', '.join(sorted(unsupported_metrics))}",
            }
        )

    # 6. Unsupported technical skills check
    verified_corpus_lower = verified_corpus.lower()
    for cat in tailored_resume.get("skill_categories", []):
        for skill in cat.get("skills", []):
            if skill.lower() not in verified_corpus_lower:
                issues.append(
                    {
                        "code": "UNSUPPORTED_SKILL",
                        "message": f"Skill '{skill}' is not supported by the primary resume, verified skill bank, or verified supplementary experience.",
                    }
                )

    # 7. Duplicate bullet points
    seen_bullets: set[str] = set()
    for exp in t_exps:
        for bullet in exp.get("bullets", []):
            if not re.search(r"[A-Za-z0-9]", bullet or ""):
                continue
            norm = _normalize_text(bullet)
            if norm in seen_bullets:
                issues.append(
                    {
                        "code": "DUPLICATE_BULLET",
                        "message": f"Duplicate bullet detected: '{bullet[:80]}'",
                    }
                )
            seen_bullets.add(norm)

    # 8. Missing core sections
    if not tailored_resume.get("experience") and p_exps:
        issues.append({"code": "MISSING_SECTION", "message": "Professional Experience section is missing."})
    if not tailored_resume.get("summary") and primary_resume.get("summary"):
        warnings.append({"code": "MISSING_SUMMARY", "message": "Professional Summary is empty."})

    # 9. Cross-profile data leakage check
    tailored_blob = str(tailored_resume).lower()
    for marker in other_profile_markers or []:
        clean_marker = marker.strip().lower()
        if len(clean_marker) >= 5 and clean_marker not in verified_corpus_lower and clean_marker in tailored_blob:
            issues.append(
                {
                    "code": "CROSS_PROFILE_LEAKAGE",
                    "message": "Detected content belonging to another profile in tailored output.",
                }
            )

    # 10. Excessive keyword repetition & unprofessional / injection artifacts
    words = re.findall(r"[a-zA-Z]{4,}", tailored_blob)
    stopwords = {
        "with", "from", "that", "this", "have", "were", "their", "using", "across",
        "built", "designed", "developed", "system", "systems", "experience", "bullets",
        "company", "title", "start", "date", "present", "skills", "category", "projects",
    }
    counts = Counter(w for w in words if w not in stopwords)
    for word, cnt in counts.most_common(3):
        if cnt > 22:
            warnings.append(
                {
                    "code": "KEYWORD_REPETITION",
                    "message": f"Term '{word}' appears {cnt} times; check for keyword stuffing.",
                }
            )

    for pattern in UNPROFESSIONAL_PATTERNS:
        if re.search(pattern, tailored_blob, flags=re.IGNORECASE):
            issues.append(
                {
                    "code": "UNPROFESSIONAL_OR_INJECTION_TEXT",
                    "message": "Detected unprofessional phrasing or prompt-injection artifact in output.",
                }
            )

    return {
        "passed": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
    }
