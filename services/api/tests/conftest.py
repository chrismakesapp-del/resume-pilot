import io
import os
import tempfile
from pathlib import Path

import fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient

# Configure isolated test environment BEFORE importing app modules
_TEST_TMPDIR = Path(tempfile.mkdtemp(prefix="resumepilot_test_"))
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_TMPDIR / 'test.db').as_posix()}"
os.environ["STORAGE_PROVIDER"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = (_TEST_TMPDIR / "storage").as_posix()
os.environ["CELERY_EXECUTION_MODE"] = "eager"
os.environ["LLM_PROVIDER"] = "dev_test"
os.environ["RATE_LIMIT_ENABLED"] = "false"

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.seed import seed_global_defaults  # noqa: E402


@pytest.fixture(scope="function")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_global_defaults(db)
    finally:
        db.close()

    app = create_app()
    with TestClient(app) as tc:
        yield tc


def build_synthetic_pdf(lines: list[str]) -> bytes:
    """Create a valid, text-selectable synthetic PDF resume for testing."""
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    y = 50
    for line in lines:
        page.insert_text((45, y), line, fontsize=10, fontname="helv")
        y += 16
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def build_synthetic_docx(lines: list[str]) -> bytes:
    """Create a valid synthetic DOCX resume for testing."""
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


SYNTHETIC_RESUME_BACKEND = [
    "Alex Rivera",
    "Senior Backend & AI Platform Engineer",
    "alex.rivera@example.com | 555-234-5678 | Austin, TX | github.com/alexrivera",
    "PROFESSIONAL SUMMARY",
    "Backend engineer with 8 years building distributed Python, FastAPI, PostgreSQL, Redis, and AWS cloud systems.",
    "TECHNICAL SKILLS",
    "Languages: Python, TypeScript, SQL",
    "Frameworks: FastAPI, Celery, React, Next.js",
    "Infrastructure: AWS, Docker, Kubernetes, PostgreSQL, Redis, S3",
    "PROFESSIONAL EXPERIENCE",
    "Senior Software Engineer — Nimbus Cloud Systems Jan 2022 - Present",
    "- Architected multi-tenant FastAPI and PostgreSQL services handling 12000 requests per second with 99.98% uptime.",
    "- Built asynchronous Celery and Redis workflows reducing resume processing latency by 42%.",
    "- Implemented AWS S3 encrypted document pipelines with Terraform and GitHub Actions CI/CD.",
    "Software Engineer — Vertex Analytics Corp Jun 2019 - Dec 2021",
    "- Developed Python data APIs and React dashboards serving 45 enterprise clients.",
    "- Optimized PostgreSQL full-text search indexes cutting query times by 65%.",
    "EDUCATION",
    "B.S. Computer Science — University of Texas at Austin 2019",
    "CERTIFICATIONS",
    "AWS Certified Solutions Architect — Amazon Web Services",
]

SYNTHETIC_RESUME_FRONTEND = [
    "Jordan Chen",
    "Staff Frontend & Design Systems Engineer",
    "jordan.chen@example.com | 555-876-5432 | Seattle, WA | github.com/jordanchen",
    "PROFESSIONAL SUMMARY",
    "Frontend architect specializing in React, TypeScript, Next.js, Tailwind CSS, and browser extensions.",
    "TECHNICAL SKILLS",
    "Frontend: React, Next.js, TypeScript, Tailwind CSS, Playwright",
    "PROFESSIONAL EXPERIENCE",
    "Staff Frontend Engineer — Aurora Design Labs Mar 2021 - Present",
    "- Led a 6-engineer design system initiative adopted across 18 web applications.",
    "- Reduced bundle size by 38% and improved Core Web Vitals LCP by 450ms.",
    "EDUCATION",
    "B.S. Human-Computer Interaction — University of Washington 2018",
]
