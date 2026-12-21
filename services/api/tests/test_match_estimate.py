from app.services.match_estimate import display_match_score, estimate_resume_match


STRONG_RESUME = {
    "headline": "Staff Forward Deployed AI Engineer | LLMs | Machine Learning",
    "summary": "Builds production LLM systems, RAG pipelines, and customer-facing AI deployments in Python.",
    "skill_categories": [
        {"category": "AI", "skills": ["Python", "LLM", "RAG", "Machine Learning", "FastAPI", "AWS"]}
    ],
    "experience": [
        {
            "company": "Abridge",
            "title": "Senior Machine Learning / AI Engineer",
            "bullets": ["Deployed LLM agent workflows and production data pipelines for enterprise customers."],
        }
    ],
}

WEAK_RESUME = {
    "headline": "Office Coordinator",
    "summary": "Managed calendars, travel, and office operations.",
    "skill_categories": [{"category": "Admin", "skills": ["Excel", "Scheduling"]}],
    "experience": [
        {
            "company": "Local Office",
            "title": "Office Coordinator",
            "bullets": ["Coordinated meetings and vendor invoices."],
        }
    ],
}

JD = """
Staff Forward Deployed AI Engineer
We are looking for a Staff Forward Deployed AI Engineer to implement LLM systems and agentic workflows.
Requirements
- Python
- Machine Learning
- AWS
- Customer-facing technical delivery
Preferred
- RAG
- FastAPI
"""


def test_match_estimate_is_higher_for_aligned_resume():
    strong = estimate_resume_match(
        resume=STRONG_RESUME,
        job_description=JD,
        job_title="Staff Forward Deployed AI Engineer",
    )
    weak = estimate_resume_match(
        resume=WEAK_RESUME,
        job_description=JD,
        job_title="Staff Forward Deployed AI Engineer",
    )
    assert strong["estimated_match_score"] > weak["estimated_match_score"]
    assert strong["estimated_match_score"] >= 70
    assert weak["estimated_match_score"] < 45
    assert "python" in strong["strong_matches"]
    assert "python" in weak["missing_qualifications"]


def test_display_match_score_requires_resume_and_jd():
    assert display_match_score(None, JD, "Engineer") is None
    assert display_match_score(STRONG_RESUME, "", "Engineer") is None
    assert display_match_score(STRONG_RESUME, JD, "Staff Forward Deployed AI Engineer") is not None


def test_short_aliases_do_not_match_inside_unrelated_words():
    resume = {
        "headline": "AI Engineer",
        "summary": "Delivers structured outputs, evaluation results, and production monitoring.",
        "skill_categories": [{"category": "AI", "skills": ["Python", "RAG"]}],
        "experience": [{"title": "AI Engineer", "bullets": ["Shipped LLM features for enterprise customers."]}],
    }
    report = estimate_resume_match(
        resume=resume,
        job_description="Need TypeScript, JavaScript, and Java experience.",
        job_title="AI Engineer",
    )
    assert "typescript" in report["missing_qualifications"]
    assert "javascript" in report["missing_qualifications"]
    assert "java" in report["missing_qualifications"]
    assert "typescript" not in report["strong_matches"]


def test_tailored_resume_scores_higher_than_primary_when_jd_skills_are_added():
    jd = """
    Staff Forward Deployed AI Engineer
    Programming proficiency in languages such as Python, TypeScript/JavaScript, Java, C++, or similar modern stacks.
    Build LLM systems and production data pipelines with customer-facing delivery.
    """
    primary = {
        "headline": "Senior AI/ML Engineer",
        "summary": "Builds production LLM systems in Python.",
        "skill_categories": [{"category": "AI", "skills": ["Python", "LLM", "RAG"]}],
        "experience": [{"title": "Machine Learning Engineer", "bullets": ["Deployed LLM workflows."]}],
    }
    tailored = {
        **primary,
        "headline": "Staff Forward Deployed AI Engineer",
        "skill_categories": [
            {"category": "AI", "skills": ["Python", "TypeScript/JavaScript", "Java", "C++", "LLM", "RAG"]}
        ],
        "experience": [
            {
                "title": "Senior Machine Learning / AI Engineer",
                "bullets": ["Led customer-facing delivery of LLM systems and production data pipelines."],
            }
        ],
    }
    primary_score = estimate_resume_match(
        resume=primary, job_description=jd, job_title="Staff Forward Deployed AI Engineer"
    )["estimated_match_score"]
    tailored_score = estimate_resume_match(
        resume=tailored, job_description=jd, job_title="Staff Forward Deployed AI Engineer"
    )["estimated_match_score"]
    assert tailored_score > primary_score
    assert tailored_score >= 70
