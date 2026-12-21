from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import PromptTemplate, PromptVersion, ResumeTemplate, ResumeTemplateVersion

DEFAULT_TAILORING_PROMPT = """You are an expert technical resume writer, experienced hiring manager, and ATS optimization specialist.

Tailor the candidate's resume to the provided job description using only verified professional information from the candidate's primary resume, verified skill bank, and confirmed supplementary experience. The primary resume may omit skills to stay concise; add job-relevant skills from the verified skill bank when they match the job description.

Prioritize alignment with the job's essential responsibilities and required qualifications.

Rewrite the professional summary, technical skills, and experience bullets to emphasize relevant accomplishments, ownership, technical depth, and measurable business impact.

Preserve the candidate's identity, employers, official job titles, employment dates, education, certifications, and factual professional history.

Use natural, professional, concise American English. Avoid generic AI-generated language, repetitive sentence structures, exaggerated claims, excessive buzzwords, and keyword stuffing.

Do not fabricate experience or add unsupported technologies or metrics.

Preserve the base professional headline unless the user explicitly requests a supported modification.

Maintain an ATS-friendly structure with standard section headings.

Return a structured resume, a summary of changes, a requirement-to-evidence mapping, and a list of qualifications that remain unsupported."""

EXECUTIVE_CLEAN_CSS = """@page {
  size: letter;
  margin: 0.55in 0.65in;
}
* { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0; color: #111827; background: #ffffff;
  font-family: Georgia, "Times New Roman", serif;
}
body.length-2-page { font-size: 9.8pt; line-height: 1.34; }
body.length-3-page { font-size: 10.4pt; line-height: 1.42; }
.resume-page { width: 100%; max-width: 7.2in; margin: 0 auto; }
.resume-header { text-align: center; border-bottom: 1.5pt solid #111827; padding-bottom: 6pt; margin-bottom: 10pt; }
.candidate-name { margin: 0; font-size: 20pt; font-weight: 700; color: #111827; }
.candidate-headline { margin: 2pt 0 4pt 0; font-size: 10.5pt; font-style: italic; color: #374151; }
.contact-line { font-size: 8.8pt; color: #374151; }
.resume-section { margin-bottom: 9pt; }
.section-heading {
  margin: 0 0 5pt 0; padding-bottom: 2pt; border-bottom: 0.75pt solid #6b7280;
  font-size: 10.5pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.8pt;
  break-after: avoid; page-break-after: avoid;
}
.summary-text, .role-summary, .edu-details, .sub-project-desc { margin: 2pt 0 3pt 0; }
.skills-list { margin: 0; padding: 0; list-style: none; }
.skill-row { margin-bottom: 2.5pt; }
.skill-category { font-weight: 700; }
.experience-item, .project-item, .education-item { margin-bottom: 8pt; break-inside: avoid; page-break-inside: avoid; }
.entry-header { display: flex; justify-content: space-between; align-items: baseline; gap: 8pt; }
.role-title { font-weight: 700; }
.company-name { font-style: italic; font-weight: 600; }
.entry-dates { font-size: 9pt; white-space: nowrap; color: #374151; }
.bullet-list { margin: 2pt 0 0 0; padding-left: 16pt; }
.bullet-list li { margin-bottom: 2.2pt; }
.employer-projects { margin-top: 4pt; padding-left: 8pt; border-left: 1pt solid #9ca3af; }
.sub-project-name { font-weight: 700; }
.sub-project-tech { font-size: 9pt; color: #4b5563; }
"""


def seed_global_defaults(db: Session) -> None:
    """Idempotently seed the global default tailoring prompt and ATS resume templates."""
    settings = get_settings()

    existing_prompt = db.execute(
        select(PromptTemplate).where(PromptTemplate.scope == "global", PromptTemplate.is_default.is_(True))
    ).scalar_one_or_none()
    if existing_prompt is None:
        prompt = PromptTemplate(
            scope="global",
            account_id=None,
            profile_id=None,
            name="ResumePilot Standard Technical ATS Tailoring Prompt",
            description="Evidence-based, factual technical resume tailoring prompt.",
            is_default=True,
        )
        db.add(prompt)
        db.flush()
        version = PromptVersion(
            prompt_template_id=prompt.id,
            version_number=1,
            prompt_text=DEFAULT_TAILORING_PROMPT,
        )
        db.add(version)
        db.flush()
        prompt.active_version_id = version.id

    classic_html_path = settings.templates_dir / "classic-ats.html"
    classic_css_path = settings.templates_dir / "classic-ats.css"
    classic_html = classic_html_path.read_text(encoding="utf-8") if classic_html_path.exists() else "<html><body>{{ resume.identity.full_name }}</body></html>"
    classic_css = classic_css_path.read_text(encoding="utf-8") if classic_css_path.exists() else ""

    existing_classic = db.execute(
        select(ResumeTemplate).where(ResumeTemplate.scope == "global", ResumeTemplate.slug == "classic-ats")
    ).scalar_one_or_none()
    if existing_classic is None:
        tpl = ResumeTemplate(
            scope="global",
            account_id=None,
            slug="classic-ats",
            name="Classic ATS Single-Column",
            description="Clean single-column US Letter ATS-friendly technical resume layout.",
            is_default=True,
        )
        db.add(tpl)
        db.flush()
        ver = ResumeTemplateVersion(
            resume_template_id=tpl.id,
            version_number=1,
            html_template=classic_html,
            css_styles=classic_css,
            page_config_json={"paper_size": "letter", "supported_lengths": ["2-page", "3-page"]},
        )
        db.add(ver)
        db.flush()
        tpl.active_version_id = ver.id

    existing_exec = db.execute(
        select(ResumeTemplate).where(ResumeTemplate.scope == "global", ResumeTemplate.slug == "executive-clean")
    ).scalar_one_or_none()
    if existing_exec is None:
        tpl2 = ResumeTemplate(
            scope="global",
            account_id=None,
            slug="executive-clean",
            name="Executive Classic Serif",
            description="Refined single-column serif layout for Staff, Principal, and Leadership roles.",
            is_default=False,
        )
        db.add(tpl2)
        db.flush()
        ver2 = ResumeTemplateVersion(
            resume_template_id=tpl2.id,
            version_number=1,
            html_template=classic_html,
            css_styles=EXECUTIVE_CLEAN_CSS,
            page_config_json={"paper_size": "letter", "supported_lengths": ["2-page", "3-page"]},
        )
        db.add(ver2)
        db.flush()
        tpl2.active_version_id = ver2.id

    db.commit()
