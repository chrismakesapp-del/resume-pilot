import pytest

from app.core.exceptions import AppError
from app.providers.remote_providers import _parse_model_content
from app.services.pdf_renderer import load_primary_resume_template, render_resume_html
from app.workflows.tailoring import _extract_tailored_resume


def test_parse_model_content_reads_resume_json():
    parsed = _parse_model_content('{"identity": {"full_name": "Jane Doe"}, "summary": "Engineer"}')
    tailored = _extract_tailored_resume(parsed)
    assert tailored["identity"]["full_name"] == "Jane Doe"


def test_parse_model_content_rejects_plain_markdown_resume():
    with pytest.raises(AppError):
        _parse_model_content("# Jane Doe\n\n**Staff Engineer**\n\n- Built APIs")


def test_extract_tailored_resume_rejects_markdown_resume_string():
    with pytest.raises(AppError):
        _extract_tailored_resume({"resume": "# Jane Doe\n\n**Staff Engineer**"})


def test_resume_html_renders_markdown_emphasis_as_bold():
    html = render_resume_html(
        structured_resume={
            "identity": {"full_name": "Jane Doe"},
            "summary": "Built **Python** services.",
            "skill_categories": [],
            "experience": [],
            "projects": [],
            "education": [],
            "certifications": [],
            "additional_sections": [],
        },
        html_template="<p>{{ resume.summary }}</p>",
        css_styles="",
    )
    assert "<strong>Python</strong>" in html
    assert "**Python**" not in html


def test_primary_resume_template_keeps_original_layout():
    html_template, css_styles = load_primary_resume_template()
    html = render_resume_html(
        structured_resume={
            "identity": {
                "full_name": "Chris Ahn",
                "email": "chris@example.com",
                "phone": "(945) 335-0445",
                "location": "Houston, TX",
            },
            "headline": "Senior AI/ML Engineer",
            "summary": "Built production systems.",
            "skill_categories": [{"category": "Cloud", "skills": ["AWS"]}],
            "experience": [
                {
                    "company": "Abridge (AI Health Startup)",
                    "title": "Senior Machine Learning / AI Engineer",
                    "location": "San Francisco, CA",
                    "start_date": "Sep 2023",
                    "end_date": "Present",
                    "summary": "Led development of production systems.",
                    "bullets": ["Architected Agentic AI workflows."],
                    "projects": [],
                }
            ],
            "projects": [],
            "education": [
                {
                    "institution": "University of Houston",
                    "degree": "B.S. in Computer Science",
                    "location": "Houston, TX",
                    "graduation_date": "2014",
                }
            ],
            "certifications": [{"name": "AWS Certified Machine Learning – Specialty"}],
            "additional_sections": [],
        },
        html_template=html_template,
        css_styles=css_styles,
        page_length="3-page",
    )
    assert "Times New Roman" in html
    assert "Abridge (AI Health Startup)" in html
    assert "Senior Machine Learning / AI Engineer" in html
    assert "Professional Summary" in html
    assert "PROFESSIONAL SUMMARY" not in html
    assert "text-align: center" in html
