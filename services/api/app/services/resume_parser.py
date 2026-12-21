import io
import re
from typing import Any

import fitz  # PyMuPDF
from docx import Document

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.schemas.resume_schema import (
    CertificationEntry,
    EducationEntry,
    ExperienceEntry,
    ResumeIdentity,
    ResumeProject,
    SkillCategory,
    StructuredResume,
)

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
PDF_MAGIC = b"%PDF-"
DOCX_MAGIC = b"PK\x03\x04"

SECTION_ALIASES = {
    "summary": {"summary", "professional summary", "profile", "objective", "about"},
    "skills": {"skills", "technical skills", "core competencies", "technologies", "tech stack"},
    "experience": {
        "experience",
        "professional experience",
        "work experience",
        "employment history",
        "career history",
    },
    "projects": {"projects", "selected projects", "key projects", "personal projects"},
    "education": {"education", "academic background", "academics"},
    "certifications": {"certifications", "licenses", "licenses & certifications", "credentials"},
}

BULLET_GLYPHS = set("•●▪◦‣∙·*-") | {
    "\uf0b7",
    "\u2022",
    "\u25cf",
    "\u25aa",
    "\u25e6",
    "\u2043",
    "\u2219",
}
DATE_PATTERN = re.compile(
    r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\d{4})\s*[-–—to]+\s*((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}|\d{4}|Present|Current)",
    re.IGNORECASE,
)
DEGREE_PATTERN = re.compile(
    r"\b(?:B\.?\s*S\.?|M\.?\s*S\.?|B\.?\s*A\.?|M\.?\s*A\.?|Ph\.?\s*D\.?|Bachelor|Master|Associate|MBA|B\.?Eng)\b",
    re.IGNORECASE,
)
CONTACT_PATTERN = re.compile(r"@|\(\d{3}\)|\d{3}[\s.-]\d{3}[\s.-]\d{4}")


def validate_resume_upload(filename: str, content_type: str | None, data: bytes) -> str:
    settings = get_settings()
    if not data:
        raise AppError("EMPTY_FILE", "Uploaded resume file is empty.", status_code=400)
    if len(data) > settings.max_resume_upload_bytes:
        raise AppError(
            "FILE_TOO_LARGE",
            f"Uploaded resume exceeds maximum allowed size of {settings.max_resume_upload_bytes // (1024 * 1024)} MB.",
            status_code=413,
        )

    lower_name = (filename or "").lower()
    ext = ".pdf" if lower_name.endswith(".pdf") else ".docx" if lower_name.endswith(".docx") else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError("UNSUPPORTED_FILE_TYPE", "Only PDF and DOCX resume files are supported.", status_code=400)

    if ext == ".pdf" and not data.startswith(PDF_MAGIC):
        raise AppError("INVALID_PDF", "File extension is .pdf but file header is not a valid PDF.", status_code=400)
    if ext == ".docx" and not data.startswith(DOCX_MAGIC):
        raise AppError("INVALID_DOCX", "File extension is .docx but file header is not a valid DOCX archive.", status_code=400)

    return ext


def extract_text_from_pdf(data: bytes) -> str:
    try:
        doc = fitz.open(stream=data, filetype="pdf")
        pages = [page.get_text("text") for page in doc]
        doc.close()
        return "\n".join(pages).strip()
    except Exception as exc:
        raise AppError("PDF_PARSE_ERROR", f"Failed to extract text from PDF: {exc}", status_code=400) from exc


def extract_text_from_docx(data: bytes) -> str:
    try:
        document = Document(io.BytesIO(data))
        lines: list[str] = []
        for para in document.paragraphs:
            if para.text.strip():
                lines.append(para.text.strip())
        for table in document.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    lines.append(row_text)
        return "\n".join(lines).strip()
    except Exception as exc:
        raise AppError("DOCX_PARSE_ERROR", f"Failed to extract text from DOCX: {exc}", status_code=400) from exc


def extract_resume_text(ext: str, data: bytes) -> str:
    if ext == ".pdf":
        return extract_text_from_pdf(data)
    if ext == ".docx":
        return extract_text_from_docx(data)
    raise AppError("UNSUPPORTED_FILE_TYPE", f"Unsupported resume extension: {ext}", status_code=400)


def _match_section_heading(line: str) -> str | None:
    normalized = re.sub(r"[^a-z&\s]", "", line.lower()).strip()
    if len(normalized) > 40:
        return None
    for canonical, aliases in SECTION_ALIASES.items():
        if normalized in aliases:
            return canonical
    return None


def _is_bullet_glyph_only(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and all(ch in BULLET_GLYPHS or ch.isspace() for ch in stripped)


def _bullet_body(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or stripped[0] not in BULLET_GLYPHS:
        return None
    return stripped[1:].strip()


def _normalize_resume_lines(raw_text: str) -> list[str]:
    """Collapse PDF bullet glyphs onto the following text line."""
    normalized: list[str] = []
    pending_bullet = False
    for raw_line in raw_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if _is_bullet_glyph_only(line):
            pending_bullet = True
            continue
        body = _bullet_body(line)
        if pending_bullet:
            normalized.append(f"• {body if body is not None else line}")
            pending_bullet = False
            continue
        if body is not None:
            if body:
                normalized.append(f"• {body}")
            continue
        normalized.append(line)
    return normalized


def _join_hyphen_or_space(previous: str, current: str) -> str:
    if previous.endswith("-") and not previous.endswith(" -"):
        return previous + current
    return f"{previous} {current}".strip()


def _looks_like_role_header(line: str) -> bool:
    if not line or "," in line or line.endswith((".", "!", "?")):
        return False
    words = line.split()
    return 1 <= len(words) <= 8 and not line[:1].islower()


def _looks_like_continuation(previous: str, current: str) -> bool:
    if not previous or not current:
        return False
    if current.startswith("•") or DATE_PATTERN.search(current) or _match_section_heading(current):
        return False
    if current[:1].islower() or current[:1].isdigit():
        return True
    if previous.endswith("-") and not previous.endswith(" -"):
        return True
    if previous.endswith((",", ";", "/")):
        return True
    if previous.startswith("•") and previous.rstrip()[-1:] not in ".!?" and not _looks_like_role_header(current):
        return True
    return False


def _join_wrapped_lines(lines: list[str]) -> list[str]:
    merged: list[str] = []
    for line in lines:
        if merged and _looks_like_continuation(merged[-1], line):
            merged[-1] = _join_hyphen_or_space(merged[-1], line)
        else:
            merged.append(line)
    return merged


def _split_skill_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch in ",|;" and depth == 0:
            token = "".join(buf).strip()
            if token:
                tokens.append(token)
            buf = []
        else:
            buf.append(ch)
    token = "".join(buf).strip()
    if token:
        tokens.append(token)
    return tokens


def _parse_title_company(header: str) -> tuple[str, str]:
    header_part = header.strip(" |-–—,")
    if "—" in header_part:
        parts = [p.strip() for p in header_part.split("—", 1)]
        return parts[0], parts[1]
    if "|" in header_part:
        parts = [p.strip() for p in header_part.split("|", 1)]
        return parts[0], parts[1]
    if " at " in header_part.lower():
        idx = header_part.lower().find(" at ")
        return header_part[:idx].strip(), header_part[idx + 4 :].strip()
    if " - " in header_part:
        parts = [p.strip() for p in header_part.split(" - ", 1)]
        return parts[0], parts[1]
    return header_part or "Software Engineer", "Employer"


def _company_and_title(header_lines: list[str]) -> tuple[str, str]:
    cleaned = [ln.strip() for ln in header_lines if ln.strip() and not ln.startswith("•")]
    if not cleaned:
        return "Employer", "Software Engineer"
    if len(cleaned) == 1:
        title, company = _parse_title_company(cleaned[0])
        return company, title
    # Multi-line headers are usually Company, then Title, then the date line.
    if any(sep in cleaned[-1] for sep in ("—", "|", " at ", " - ")):
        title, company = _parse_title_company(cleaned[-1])
        return company, title
    return cleaned[0], cleaned[1]


def _parse_experience(lines: list[str]) -> list[ExperienceEntry]:
    lines = _join_wrapped_lines(lines)
    experiences: list[ExperienceEntry] = []
    current: ExperienceEntry | None = None
    pending: list[str] = []

    def flush_pending_into_current() -> None:
        nonlocal pending
        if current is None or not pending:
            pending = []
            return
        remaining = list(pending)
        if remaining and not current.summary:
            current.summary = remaining.pop(0)
        current.bullets.extend(remaining)
        pending = []

    for line in lines:
        if line.startswith("•"):
            if current is None:
                current = ExperienceEntry(
                    company="Employer",
                    title="Software Engineer",
                    start_date="Unknown",
                    end_date="Present",
                    bullets=[],
                )
            flush_pending_into_current()
            bullet = line[1:].strip()
            if bullet:
                current.bullets.append(bullet)
            continue

        date_match = DATE_PATTERN.search(line)
        if date_match:
            # Pending lines immediately before a date belong to the next role, not the previous one.
            header_lines = list(pending)
            pending = []
            if current is not None:
                experiences.append(current)
            header_part = line[: date_match.start()].strip(" |-–—,")
            if header_part:
                header_lines.append(header_part)
            company, title = _company_and_title(header_lines)
            location = line[date_match.end() :].strip(" |-–—,") or None
            current = ExperienceEntry(
                company=company,
                title=title,
                location=location,
                start_date=date_match.group(1),
                end_date=date_match.group(2),
                bullets=[],
            )
            pending = []
            continue

        pending.append(line)

    if current is not None:
        flush_pending_into_current()
        experiences.append(current)
    return experiences


def _parse_education(lines: list[str]) -> list[EducationEntry]:
    education: list[EducationEntry] = []
    group: list[str] = []

    def flush_group() -> None:
        nonlocal group
        if not group:
            return
        if len(group) == 1:
            clean = group[0]
            years = re.findall(r"\b(?:19|20)\d{2}\b", clean)
            grad = years[-1] if years else None
            if "—" in clean:
                deg, inst = [p.strip() for p in clean.split("—", 1)]
            elif "," in clean:
                deg, inst = [p.strip() for p in clean.split(",", 1)]
            else:
                deg, inst = clean, clean
            education.append(EducationEntry(institution=inst, degree=deg, graduation_date=grad))
            group = []
            return

        institution = next((ln for ln in group if not DEGREE_PATTERN.search(ln) and not DATE_PATTERN.search(ln) and not re.fullmatch(r"(?:19|20)\d{2}.*", ln)), group[0])
        degree = next((ln for ln in group if DEGREE_PATTERN.search(ln)), group[1] if len(group) > 1 else group[0])
        years = [year for ln in group for year in re.findall(r"\b(?:19|20)\d{2}\b", ln)]
        location = None
        for ln in group:
            if "|" in ln:
                location = ln.split("|", 1)[1].strip() or None
        education.append(
            EducationEntry(
                institution=institution,
                degree=degree,
                location=location,
                graduation_date=years[-1] if years else None,
            )
        )
        group = []

    for line in lines:
        clean = line.lstrip("• ").strip()
        if not clean:
            continue
        starts_new = bool(group) and (
            DATE_PATTERN.search(group[-1])
            or re.search(r"\b(?:19|20)\d{2}\b", group[-1])
        ) and not DATE_PATTERN.search(clean) and not re.fullmatch(r"(?:19|20)\d{2}.*", clean)
        if starts_new:
            flush_group()
        group.append(clean)
        if len(group) >= 3 or (
            len(group) == 1 and ("—" in clean or "," in clean) and re.search(r"\b(?:19|20)\d{2}\b", clean)
        ):
            flush_group()
    flush_group()
    return education


def resume_parse_needs_refresh(structured: dict[str, Any] | None) -> bool:
    """Detect stored parses that dropped employers or kept PDF bullet glyphs as bullets."""
    data = structured or {}
    experiences = data.get("experience") or []
    bullets = [str(bullet) for exp in experiences for bullet in (exp.get("bullets") or [])]
    if any(_is_bullet_glyph_only(bullet) or not re.search(r"[A-Za-z0-9]", bullet or "") for bullet in bullets):
        return True
    if experiences and all((exp.get("company") or "") == "Employer" for exp in experiences):
        return True
    certifications = data.get("certifications") or []
    if any(_is_bullet_glyph_only(str(cert.get("name") or "")) for cert in certifications):
        return True
    return False


def parse_resume_text_to_structured(
    raw_text: str,
    fallback_identity: dict[str, Any] | None = None,
) -> StructuredResume:
    fallback = fallback_identity or {}
    lines = _normalize_resume_lines(raw_text)

    email_match = re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", raw_text)
    phone_match = re.search(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}", raw_text)
    linkedin_match = re.search(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9_-]+", raw_text, re.I)
    github_match = re.search(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_-]+", raw_text, re.I)

    full_name = fallback.get("full_name") or (lines[0] if lines else "Candidate")
    if lines and not re.search(r"@|\d{3}", lines[0]) and len(lines[0].split()) <= 5:
        full_name = lines[0]

    headline = fallback.get("headline")
    if len(lines) > 1 and _match_section_heading(lines[1]) is None and "@" not in lines[1] and "|" not in lines[1]:
        headline = lines[1]
    elif (
        len(lines) > 2
        and CONTACT_PATTERN.search(lines[1] or "")
        and _match_section_heading(lines[2]) is None
        and "@" not in lines[2]
    ):
        headline = lines[2]

    sections: dict[str, list[str]] = {
        "header": [],
        "summary": [],
        "skills": [],
        "experience": [],
        "projects": [],
        "education": [],
        "certifications": [],
    }
    current = "header"
    for line in lines:
        heading = _match_section_heading(line)
        if heading:
            current = heading
            continue
        sections[current].append(line)

    summary = " ".join(sections["summary"]).strip() or fallback.get("summary")

    skill_categories: list[SkillCategory] = []
    skill_lines: list[str] = []
    for line in sections["skills"]:
        clean = line.lstrip("• ").strip()
        if skill_lines and ":" not in clean:
            skill_lines[-1] = _join_hyphen_or_space(skill_lines[-1], clean)
        else:
            skill_lines.append(clean)
    for clean in skill_lines:
        if ":" in clean:
            cat, rest = clean.split(":", 1)
            skills = _split_skill_tokens(rest)
            if skills:
                skill_categories.append(SkillCategory(category=cat.strip(), skills=skills))
        else:
            skills = _split_skill_tokens(clean)
            if skills:
                skill_categories.append(SkillCategory(category="Technical Skills", skills=skills))

    experiences = _parse_experience(sections["experience"])

    projects: list[ResumeProject] = []
    active_proj: ResumeProject | None = None
    for line in _join_wrapped_lines(sections["projects"]):
        if line.startswith("•"):
            if active_proj is not None:
                active_proj.bullets.append(line[1:].strip())
        else:
            if active_proj is not None:
                projects.append(active_proj)
            if "—" in line or ":" in line:
                sep = "—" if "—" in line else ":"
                name, desc = [p.strip() for p in line.split(sep, 1)]
                active_proj = ResumeProject(name=name, description=desc, bullets=[])
            else:
                active_proj = ResumeProject(name=line, bullets=[])
    if active_proj is not None:
        projects.append(active_proj)

    education = _parse_education(sections["education"])

    certifications: list[CertificationEntry] = []
    for line in sections["certifications"]:
        clean = line.lstrip("• ").strip()
        if not clean or _is_bullet_glyph_only(clean):
            continue
        if "—" in clean:
            name, issuer = [p.strip() for p in clean.split("—", 1)]
            certifications.append(CertificationEntry(name=name, issuer=issuer))
        else:
            certifications.append(CertificationEntry(name=clean))

    identity = ResumeIdentity(
        full_name=full_name,
        email=email_match.group(0) if email_match else fallback.get("email"),
        phone=phone_match.group(0) if phone_match else fallback.get("phone"),
        location=fallback.get("location"),
        linkedin_url=linkedin_match.group(0) if linkedin_match else fallback.get("linkedin_url"),
        github_url=github_match.group(0) if github_match else fallback.get("github_url"),
        portfolio_url=fallback.get("portfolio_url"),
    )

    return StructuredResume(
        identity=identity,
        headline=headline,
        summary=summary,
        skill_categories=skill_categories,
        experience=experiences,
        projects=projects,
        education=education,
        certifications=certifications,
    )
