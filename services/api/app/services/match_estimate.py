from __future__ import annotations

import re
from typing import Any

STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "for", "in", "on", "with", "by", "at",
    "from", "as", "is", "are", "be", "this", "that", "your", "you", "our", "we", "will",
    "able", "using", "use", "used", "into", "across", "over", "than", "their", "they",
    "who", "what", "when", "where", "how", "all", "any", "both", "each", "few", "more",
    "most", "other", "some", "such", "only", "own", "same", "so", "too", "very", "can",
    "just", "about", "also", "role", "team", "teams", "work", "working", "including",
    "include", "includes", "required", "preferred", "plus", "etc", "job", "description",
}

SKILL_CATALOG = [
    "python", "typescript", "javascript", "java", "c++", "c#", "go", "golang", "rust",
    "sql", "postgresql", "mysql", "mongodb", "redis", "spark", "pyspark", "pandas",
    "fastapi", "flask", "django", "react", "next.js", "node.js", "nodejs",
    "aws", "gcp", "azure", "docker", "kubernetes", "terraform", "ci/cd", "github actions",
    "machine learning", "deep learning", "nlp", "llm", "llms", "large language models",
    "generative ai", "genai", "rag", "langchain", "langgraph", "prompt engineering",
    "mlops", "sagemaker", "pytorch", "tensorflow", "scikit-learn", "sklearn",
    "data pipelines", "etl", "airflow", "kafka", "microservices", "rest apis",
    "graphql", "linux", "git", "agile", "leadership", "customer-facing",
    "forward deployed", "production deployment", "model deployment", "evaluation",
]

SKILL_ALIASES = {
    "js": "javascript",
    "ts": "typescript",
    "k8s": "kubernetes",
    "golang": "go",
    "nodejs": "node.js",
    "node": "node.js",
    "llms": "llm",
    "large language models": "llm",
    "genai": "generative ai",
    "sklearn": "scikit-learn",
    "postgres": "postgresql",
    "amazon web services": "aws",
    "google cloud": "gcp",
}

LANGUAGE_SKILLS = {"python", "typescript", "javascript", "java", "c++", "c#", "go", "rust"}
ALTERNATIVE_LANGUAGE_HINT = re.compile(r"\b(such as|or similar|including|e\.g\.|for example)\b", re.I)

REQUIRED_HEADINGS = re.compile(
    r"(requirements|qualifications|what you.?ll need|what we.?re looking for|you have|must have|minimum qualifications)",
    re.I,
)
PREFERRED_HEADINGS = re.compile(
    r"(preferred|nice to have|bonus|pluses|desired)",
    re.I,
)
TITLE_STOPWORDS = STOPWORDS | {"senior", "staff", "junior", "lead", "principal", "sr", "jr"}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _canonical_skill(skill: str) -> str:
    value = _norm(skill)
    return SKILL_ALIASES.get(value, value)


def _match_blob(text: str) -> str:
    value = _norm(text)
    return value.replace("/", " ").replace("-", " ").replace("_", " ")


def flatten_resume_text(resume: dict[str, Any] | None) -> str:
    if not isinstance(resume, dict):
        return ""
    parts: list[str] = []
    identity = resume.get("identity") or {}
    if isinstance(identity, dict):
        parts.extend(str(identity.get(key) or "") for key in ("full_name", "headline"))
    parts.append(str(resume.get("headline") or ""))
    parts.append(str(resume.get("summary") or ""))
    for category in resume.get("skill_categories") or []:
        if isinstance(category, dict):
            parts.append(str(category.get("category") or ""))
            parts.extend(str(skill) for skill in (category.get("skills") or []))
        elif isinstance(category, str):
            parts.append(category)
    for exp in resume.get("experience") or []:
        if not isinstance(exp, dict):
            continue
        parts.extend(str(exp.get(key) or "") for key in ("company", "title", "location", "summary"))
        parts.extend(str(bullet) for bullet in (exp.get("bullets") or []))
    for project in resume.get("projects") or []:
        if isinstance(project, dict):
            parts.extend(str(project.get(key) or "") for key in ("name", "description", "summary"))
            parts.extend(str(item) for item in (project.get("bullets") or project.get("highlights") or []))
    for edu in resume.get("education") or []:
        if isinstance(edu, dict):
            parts.extend(str(edu.get(key) or "") for key in ("school", "degree", "field", "details"))
    for cert in resume.get("certifications") or []:
        parts.append(str(cert.get("name") if isinstance(cert, dict) else cert))
    for section in resume.get("additional_sections") or []:
        if isinstance(section, dict):
            parts.append(str(section.get("heading") or section.get("title") or ""))
            content = section.get("content") or section.get("items") or section.get("bullets") or ""
            if isinstance(content, list):
                parts.extend(str(item) for item in content)
            else:
                parts.append(str(content))
    return "\n".join(part for part in parts if part)


def _term_in_blob(blob: str, term: str) -> bool:
    needle = _match_blob(term)
    if not needle:
        return False
    if needle in {"c++", "c#"}:
        return needle in blob
    pattern = r"(?<![a-z0-9+#])" + re.escape(needle) + r"(?![a-z0-9+#])"
    return bool(re.search(pattern, blob))


def _contains_term(haystack: str, term: str) -> bool:
    blob = _match_blob(haystack)
    canonical = _canonical_skill(term)
    candidates = {canonical, _norm(term)}
    candidates.update(alias for alias, mapped in SKILL_ALIASES.items() if mapped == canonical)
    return any(_term_in_blob(blob, candidate) for candidate in candidates if candidate)


def _split_jd_sections(jd_text: str) -> tuple[str, str, str]:
    required: list[str] = []
    preferred: list[str] = []
    current = "body"
    for raw_line in (jd_text or "").splitlines():
        line = raw_line.strip()
        if REQUIRED_HEADINGS.search(line) and len(line) < 80:
            current = "required"
            continue
        if PREFERRED_HEADINGS.search(line) and len(line) < 80:
            current = "preferred"
            continue
        if current == "required":
            required.append(line)
        elif current == "preferred":
            preferred.append(line)
    return jd_text or "", "\n".join(required), "\n".join(preferred)


def extract_jd_skills(jd_text: str) -> list[str]:
    blob = _match_blob(jd_text)
    found: list[str] = []
    seen: set[str] = set()
    for skill in sorted(SKILL_CATALOG, key=len, reverse=True):
        canonical = _canonical_skill(skill)
        if canonical in seen:
            continue
        if _term_in_blob(blob, skill) or _term_in_blob(blob, canonical):
            seen.add(canonical)
            found.append(canonical)
    return found


def _resume_listed_skills(resume: dict[str, Any] | None) -> list[str]:
    skills: list[str] = []
    for category in (resume or {}).get("skill_categories") or []:
        if isinstance(category, dict):
            skills.extend(str(skill) for skill in (category.get("skills") or []) if str(skill).strip())
        elif isinstance(category, str) and category.strip():
            skills.append(category)
    return skills


def _jd_skill_terms(jd_text: str, resume: dict[str, Any] | None) -> list[str]:
    found = extract_jd_skills(jd_text)
    seen = set(found)
    for skill in _resume_listed_skills(resume):
        canonical = _canonical_skill(skill)
        if not canonical or canonical in seen or len(canonical) < 2:
            continue
        if _contains_term(jd_text, skill):
            seen.add(canonical)
            found.append(canonical)
    return found


def _coverage(terms: list[str], resume_text: str) -> tuple[float, list[str], list[str]]:
    if not terms:
        return 0.0, [], []
    matched = [term for term in terms if _contains_term(resume_text, term)]
    missing = [term for term in terms if term not in matched]
    return len(matched) / len(terms), matched, missing


def _language_group_coverage(jd_text: str, skills: list[str], resume_text: str) -> tuple[list[str], float | None]:
    languages = [skill for skill in skills if skill in LANGUAGE_SKILLS]
    if len(languages) < 2 or not ALTERNATIVE_LANGUAGE_HINT.search(jd_text or ""):
        return skills, None
    others = [skill for skill in skills if skill not in LANGUAGE_SKILLS]
    matched_langs = [skill for skill in languages if _contains_term(resume_text, skill)]
    group_cov = 1.0 if matched_langs else 0.0
    if matched_langs and len(matched_langs) < len(languages):
        group_cov = 0.7 + 0.3 * (len(matched_langs) / len(languages))
    adjusted = others + (["language stack"] if matched_langs else [])
    other_cov, _, _ = _coverage(others, resume_text)
    if others:
        coverage = (other_cov * len(others) + group_cov) / (len(others) + 1)
    else:
        coverage = group_cov
    return adjusted, coverage


def _title_fit(job_title: str, resume: dict[str, Any], resume_text: str) -> float:
    tokens = [
        token
        for token in re.findall(r"[a-z0-9+#.]{2,}", _norm(job_title))
        if token not in TITLE_STOPWORDS
    ]
    if not tokens:
        return 0.5
    headline = _norm(str((resume or {}).get("headline") or ""))
    titles = " ".join(
        _norm(str(exp.get("title") or ""))
        for exp in ((resume or {}).get("experience") or [])
        if isinstance(exp, dict)
    )
    blob = f"{headline} {titles} {_norm(resume_text)}"
    hits = sum(1 for token in tokens if token in blob)
    return hits / len(tokens)


def _keyword_overlap(jd_text: str, resume_text: str) -> float:
    jd_tokens = {
        token
        for token in re.findall(r"[a-z][a-z0-9+#.]{2,}", _norm(jd_text))
        if token not in STOPWORDS
    }
    resume_tokens = {
        token
        for token in re.findall(r"[a-z][a-z0-9+#.]{2,}", _norm(resume_text))
        if token not in STOPWORDS
    }
    if not jd_tokens:
        return 0.0
    return len(jd_tokens & resume_tokens) / len(jd_tokens)


def estimate_resume_match(
    *,
    resume: dict[str, Any] | None,
    job_description: str,
    job_title: str = "",
) -> dict[str, Any]:
    resume_text = flatten_resume_text(resume)
    full_jd, required_text, preferred_text = _split_jd_sections(job_description)
    all_skills = _jd_skill_terms(full_jd, resume)
    required_skills = extract_jd_skills(required_text) or all_skills
    preferred_skills = extract_jd_skills(preferred_text)

    skill_cov, matched, missing = _coverage(all_skills, resume_text)
    _, language_cov = _language_group_coverage(full_jd, all_skills, resume_text)
    if language_cov is not None:
        skill_cov = language_cov
    required_cov, _, _ = _coverage(required_skills, resume_text)
    preferred_cov = _coverage(preferred_skills, resume_text)[0] if preferred_skills else skill_cov
    title_fit = _title_fit(job_title, resume or {}, resume_text)
    keyword_fit = _keyword_overlap(full_jd, resume_text)

    if len(all_skills) < 3:
        score = 100.0 * (0.55 * keyword_fit + 0.25 * title_fit + 0.20 * skill_cov)
    else:
        score = 100.0 * (
            0.40 * skill_cov
            + 0.20 * required_cov
            + 0.10 * preferred_cov
            + 0.15 * title_fit
            + 0.15 * keyword_fit
        )
    score = round(max(0.0, min(100.0, score)), 1)
    return {
        "estimated_match_score": score,
        "score_disclaimer": "Internal estimate based on tailored resume-to-JD evidence; not an official ATS score.",
        "strong_matches": matched,
        "missing_qualifications": missing,
        "title_fit": round(title_fit, 3),
        "keyword_fit": round(keyword_fit, 3),
    }


def display_match_score(
    resume: dict[str, Any] | None,
    job_description: str | None,
    job_title: str | None = None,
) -> float | None:
    if not resume or not (job_description or "").strip():
        return None
    return float(estimate_resume_match(resume=resume, job_description=job_description or "", job_title=job_title or "")["estimated_match_score"])
