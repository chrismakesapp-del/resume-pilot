from app.services.resume_parser import parse_resume_text_to_structured, resume_parse_needs_refresh
from app.workflows.validator import validate_tailored_resume
from tests.conftest import SYNTHETIC_RESUME_BACKEND


WRAPPED_PDF_RESUME = "\n".join(
    [
        "Jordan Hale",
        "Austin, TX 78701 | jordan.hale@example.com | (512) 555-0199 | LinkedIn",
        "Senior AI/ML Engineer | RAG | Production AI Systems",
        "Professional Summary",
        "Senior AI/ML Engineer with 11+ years of experience building and productionizing machine",
        "learning systems across healthcare and large-scale personalization.",
        "Technical Skills",
        "Generative AI & LLMs: RAG, LangChain, LangGraph, Structured Outputs, Context",
        "Engineering, Prompt Engineering, LLM Evaluation",
        "Machine Learning: PyTorch, TensorFlow, Active Learning, Semi-",
        "Supervised Learning, Recommendation Systems",
        "Cloud: AWS (SageMaker, EKS, Lambda, S3, OpenSearch) | GCP (GKE, Vertex AI, BigQuery)",
        "Professional Experience",
        "Abridge (AI Health Startup)",
        "Senior Machine Learning / AI Engineer",
        "Sep 2023 - Present | San Francisco, CA",
        "Led development of production Generative and Agentic AI systems for clinical workflows, with recent",
        "work focused on clinical decision support and evidence-grounded RAG.",
        "\uf0b7",
        "Architected Agentic AI workflows using LangGraph and LangChain, integrating patient context,",
        "clinical evidence retrieval, and human-in-the-loop safeguards.",
        "\uf0b7",
        "Productionized Python/FastAPI services on GKE and reduced deployment time by approximately 50%.",
        "Scale AI",
        "Machine Learning Engineer",
        "May 2018 - Aug 2023 | San Francisco, CA",
        "\uf0b7",
        "Built ML-assisted data-labeling pipelines using TensorFlow and reduced turnaround time by 40%.",
        "Education",
        "University of Houston",
        "B.S. in Computer Science",
        "2010 – 2014 | Houston, TX",
        "Certifications",
        "\uf0b7",
        "AWS Certified Machine Learning – Specialty",
        "\uf0b7",
        "TensorFlow Developer Certificate",
    ]
)


def test_synthetic_single_line_resume_still_parses():
    parsed = parse_resume_text_to_structured("\n".join(SYNTHETIC_RESUME_BACKEND))
    assert parsed.identity.full_name == "Alex Rivera"
    assert parsed.experience[0].company == "Nimbus Cloud Systems"
    assert parsed.experience[0].title == "Senior Software Engineer"
    assert parsed.experience[0].start_date.lower().startswith("jan")
    assert parsed.education[0].institution == "University of Texas at Austin 2019" or "University of Texas" in parsed.education[0].institution
    assert parsed.certifications[0].name.startswith("AWS Certified")


def test_wrapped_pdf_resume_keeps_employers_skills_and_real_bullets():
    parsed = parse_resume_text_to_structured(WRAPPED_PDF_RESUME)
    data = parsed.model_dump()

    assert parsed.headline.startswith("Senior AI/ML Engineer")
    assert [exp.company for exp in parsed.experience] == ["Abridge (AI Health Startup)", "Scale AI"]
    assert parsed.experience[0].title == "Senior Machine Learning / AI Engineer"
    assert parsed.experience[1].title == "Machine Learning Engineer"
    assert parsed.experience[1].company == "Scale AI"
    assert parsed.experience[0].location == "San Francisco, CA"
    assert all(bullet.strip() != "\uf0b7" for exp in parsed.experience for bullet in exp.bullets)
    assert any("LangGraph" in bullet for bullet in parsed.experience[0].bullets)
    assert "evidence-grounded RAG" in (parsed.experience[0].summary or "")

    skills = {skill for cat in parsed.skill_categories for skill in cat.skills}
    assert "Context Engineering" in skills
    assert "Semi-Supervised Learning" in skills
    assert "AWS (SageMaker, EKS, Lambda, S3, OpenSearch)" in skills
    assert "GCP (GKE, Vertex AI, BigQuery)" in skills

    assert parsed.education[0].institution == "University of Houston"
    assert parsed.education[0].degree == "B.S. in Computer Science"
    assert parsed.education[0].graduation_date == "2014"
    assert [cert.name for cert in parsed.certifications] == [
        "AWS Certified Machine Learning – Specialty",
        "TensorFlow Developer Certificate",
    ]
    assert resume_parse_needs_refresh(data) is False

    report = validate_tailored_resume(primary_resume=data, tailored_resume=data)
    assert report["passed"] is True, report


def test_broken_glyph_parse_is_flagged_for_refresh():
    broken = {
        "experience": [
            {
                "company": "Employer",
                "title": "Software Engineer",
                "start_date": "Sep 2023",
                "bullets": ["\uf0b7", "Built RAG pipelines."],
            }
        ],
        "certifications": [{"name": "\uf0b7"}],
    }
    assert resume_parse_needs_refresh(broken) is True
