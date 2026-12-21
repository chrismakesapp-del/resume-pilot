import html
import logging
import re
import shutil
from copy import deepcopy
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
from jinja2 import Environment, select_autoescape
from markupsafe import Markup

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_jinja_env = Environment(autoescape=select_autoescape(["html", "xml"]))


def render_resume_markup(value: Any) -> Markup:
    text = html.escape("" if value is None else str(value))
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", text)
    return Markup(text)


_jinja_env.filters["resume_md"] = render_resume_markup


def _markup_resume_value(value: Any) -> Any:
    if isinstance(value, str):
        return render_resume_markup(value)
    if isinstance(value, list):
        return [_markup_resume_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _markup_resume_value(item) for key, item in value.items()}
    return value


def load_primary_resume_template() -> tuple[str, str]:
    templates_dir = get_settings().templates_dir
    html_path = templates_dir / "primary-classic.html"
    css_path = templates_dir / "primary-classic.css"
    return html_path.read_text(encoding="utf-8"), css_path.read_text(encoding="utf-8")


def restore_primary_header_contacts(
    structured_resume: dict[str, Any],
    *,
    primary_raw_text: str = "",
    primary_pdf_bytes: bytes | None = None,
) -> dict[str, Any]:
    data = deepcopy(structured_resume or {})
    identity = dict(data.get("identity") or {})
    contact_line = ""
    for line in (primary_raw_text or "").splitlines()[:5]:
        if "|" in line and ("@" in line or "linkedin" in line.lower()):
            contact_line = line
            break
    if contact_line:
        parts = [part.strip() for part in contact_line.split("|") if part.strip()]
        if parts:
            current_location = str(identity.get("location") or "").strip()
            if not current_location or parts[0].startswith(current_location) or current_location in parts[0]:
                identity["location"] = parts[0]
        if not identity.get("email"):
            identity["email"] = next((part for part in parts if "@" in part), identity.get("email"))
        if not identity.get("phone"):
            identity["phone"] = next(
                (part for part in parts if re.search(r"\d{3}", part) and "@" not in part and "linkedin" not in part.lower()),
                identity.get("phone"),
            )
    if not identity.get("linkedin_url") and primary_pdf_bytes:
        try:
            doc = fitz.open(stream=primary_pdf_bytes, filetype="pdf")
            try:
                for page in doc:
                    for link in page.get_links():
                        uri = str(link.get("uri") or "")
                        if "linkedin.com" in uri.lower():
                            identity["linkedin_url"] = uri
                            break
                    if identity.get("linkedin_url"):
                        break
            finally:
                doc.close()
        except Exception:
            logger.debug("Unable to recover LinkedIn URL from the primary resume PDF.", exc_info=True)
    data["identity"] = identity
    return data


def render_resume_html(
    *,
    structured_resume: dict[str, Any],
    html_template: str,
    css_styles: str,
    page_length: str = "2-page",
) -> str:
    template = _jinja_env.from_string(html_template)
    return template.render(
        resume=_markup_resume_value(structured_resume),
        css_styles=css_styles,
        page_length=page_length,
    )


def _find_chrome_executable() -> str | None:
    settings = get_settings()
    if settings.pdf_chrome_executable_path and Path(settings.pdf_chrome_executable_path).exists():
        return settings.pdf_chrome_executable_path

    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
    ]
    for path in candidates:
        if Path(path).exists():
            return path

    for binary in ("chromium", "chromium-browser", "google-chrome", "chrome"):
        found = shutil.which(binary)
        if found:
            return found
    return None


def _render_pdf_with_pymupdf_fallback(structured_resume: dict[str, Any]) -> bytes:
    """Fallback text-selectable US Letter PDF renderer if Chromium is unavailable."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)  # US Letter 8.5 x 11 in
    y = 44.0
    left = 42.0
    max_width = 528.0

    def ensure_space(needed: float = 24.0) -> None:
        nonlocal page, y
        if y + needed > 750:
            page = doc.new_page(width=612, height=792)
            y = 44.0

    def write_line(text: str, size: float = 10.0, bold: bool = False, spacing: float = 4.0) -> None:
        nonlocal y
        fontname = "helv" if not bold else "hebo"
        rect = fitz.Rect(left, y, left + max_width, 755)
        ensure_space(size * 2.5)
        rect = fitz.Rect(left, y, left + max_width, 755)
        rc = page.insert_textbox(rect, text, fontsize=size, fontname=fontname, color=(0.08, 0.1, 0.15))
        lines_est = max(1, (len(text) // 90) + 1)
        if rc < 0:
            ensure_space(80)
            rect = fitz.Rect(left, y, left + max_width, 755)
            page.insert_textbox(rect, text, fontsize=size, fontname=fontname, color=(0.08, 0.1, 0.15))
        y += lines_est * (size * 1.35) + spacing

    ident = structured_resume.get("identity", {})
    write_line(ident.get("full_name", "Candidate"), size=18.0, bold=True, spacing=3.0)
    if structured_resume.get("headline"):
        write_line(structured_resume["headline"], size=11.0, bold=True, spacing=3.0)
    contact_parts = [
        ident.get(k) for k in ("location", "email", "phone", "linkedin_url", "github_url", "portfolio_url")
        if ident.get(k)
    ]
    if contact_parts:
        write_line(" | ".join(contact_parts), size=9.0, spacing=8.0)

    if structured_resume.get("summary"):
        write_line("PROFESSIONAL SUMMARY", size=10.5, bold=True, spacing=3.0)
        write_line(structured_resume["summary"], size=9.8, spacing=8.0)

    if structured_resume.get("skill_categories"):
        write_line("TECHNICAL SKILLS", size=10.5, bold=True, spacing=3.0)
        for group in structured_resume["skill_categories"]:
            if group.get("skills"):
                write_line(f"{group['category']}: {', '.join(group['skills'])}", size=9.5, spacing=3.0)
        y += 4.0

    if structured_resume.get("experience"):
        write_line("PROFESSIONAL EXPERIENCE", size=10.5, bold=True, spacing=3.0)
        for exp in structured_resume["experience"]:
            header = f"{exp.get('title', '')} — {exp.get('company', '')} ({exp.get('start_date', '')} – {exp.get('end_date', 'Present')})"
            write_line(header, size=10.0, bold=True, spacing=2.0)
            for bullet in exp.get("bullets", []):
                write_line(f"• {bullet}", size=9.5, spacing=2.0)
            for proj in exp.get("projects", []):
                write_line(f"Project: {proj.get('name', '')}", size=9.5, bold=True, spacing=2.0)
                for pb in proj.get("bullets", []):
                    write_line(f"  - {pb}", size=9.3, spacing=1.5)
            y += 4.0

    if structured_resume.get("education"):
        write_line("EDUCATION", size=10.5, bold=True, spacing=3.0)
        for edu in structured_resume["education"]:
            line = f"{edu.get('degree', '')} — {edu.get('institution', '')} {edu.get('graduation_date') or ''}".strip()
            write_line(line, size=9.5, spacing=3.0)

    if structured_resume.get("certifications"):
        write_line("CERTIFICATIONS", size=10.5, bold=True, spacing=3.0)
        for cert in structured_resume["certifications"]:
            line = f"• {cert.get('name', '')}" + (f" — {cert['issuer']}" if cert.get("issuer") else "")
            write_line(line, size=9.5, spacing=2.0)

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def render_resume_pdf(
    *,
    structured_resume: dict[str, Any],
    html_template: str,
    css_styles: str,
    page_length: str = "2-page",
) -> tuple[bytes, str]:
    """Render HTML/CSS resume to a selectable US Letter ATS-friendly PDF via Playwright Chromium."""
    rendered_html = render_resume_html(
        structured_resume=structured_resume,
        html_template=html_template,
        css_styles=css_styles,
        page_length=page_length,
    )
    settings = get_settings()

    try:
        from playwright.sync_api import sync_playwright

        chrome_path = _find_chrome_executable()
        with sync_playwright() as p:
            launch_kwargs: dict[str, Any] = {"headless": True}
            if chrome_path:
                launch_kwargs["executable_path"] = chrome_path
            browser = p.chromium.launch(**launch_kwargs)
            try:
                page = browser.new_page()
                page.set_content(rendered_html, wait_until="load", timeout=settings.pdf_render_timeout_ms)
                pdf_bytes = page.pdf(
                    format="Letter",
                    print_background=True,
                    prefer_css_page_size=True,
                )
            finally:
                browser.close()
        return pdf_bytes, rendered_html
    except Exception as exc:
        logger.warning("Playwright Chromium PDF render unavailable (%s); using PyMuPDF fallback.", exc)
        return _render_pdf_with_pymupdf_fallback(structured_resume), rendered_html
