# ResumePilot AI

Production-ready AI-powered resume tailoring and job application management platform with a **Chrome Manifest V3 Side Panel Extension**, **Next.js App Router SaaS Web Dashboard**, **FastAPI + PostgreSQL + Celery + Redis Backend**, **Playwright Chromium ATS PDF Engine**, and **Amazon S3 / MinIO Private Object Storage**.

## Key Capabilities

- **One Account Per User, Multi-Profile Hierarchy**: `User → Account → Profile → Primary Resume → Tailored Resumes → Job Applications`. Each user has exactly one account; additional career tracks are separate profiles.
- **Primary Resume Management**: Upload PDF (PyMuPDF) or DOCX (`python-docx`) with magic-byte validation, structured section parsing, user confirmation, immutable version history, and private cloud storage. Primary resumes are never overwritten.
- **Chrome Side Panel Extension (WXT MV3)**: Modular website extraction adapters for **LinkedIn Jobs, Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Indeed, iCIMS**, and generic career pages (4-tier strategy: JSON-LD → Site DOM → Semantic HTML → Visible Content + SPA `MutationObserver` + manual fallback).
- **8-Stage Factual AI Resume Tailoring Workflow**:
  1. Input validation & immutable snapshot
  2. Job description analysis (must-have vs. preferred skills)
  3. Evidence-based resume matching (labeled internal estimate, not official ATS score)
  4. Tailoring strategy
  5. Structured JSON generation using the provider chosen on **AI Providers**: ChatGPT plan, OpenAI, Gemini, Grok, or Anthropic
  6. Deterministic factual validation + bounded repair loop (preserves identity, employers, official titles, dates, education, certifications, metrics; blocks unsupported skills & cross-profile leakage; sanitizes prompt injections)
  7. ATS-friendly single-column US Letter PDF generation via **Playwright Chromium**
  8. Cloud storage persistence (`accounts/{account_id}/profiles/{profile_id}/applications/{application_id}/resumes/{tailored_resume_id}/...`)
- **Automatic Resume Upload ("Upload to Application")**: Resume-only file input detector explicitly rejecting cover letters, IDs, photos, and unrelated fields; `DataTransfer` injection with honest DOM verification; clear manual fallback (download PDF + highlight upload field); never auto-submits applications.
- **Application History, Search & Interview Preparation Workspace**: Table & Kanban views, full-text search, duplicate job detection, explicit submission confirmation locking the submitted resume version, side-by-side JD & submitted resume view, and downloadable Markdown/JSON interview prep packages.

---

## Documentation Index

- [Product Specification](docs/PRODUCT_SPEC.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Database Schema & ERD](docs/DATABASE_SCHEMA.md)
- [REST API Specification](docs/API_SPEC.md)
- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [Security & Privacy Architecture](docs/SECURITY.md)
- [Testing Strategy](docs/TESTING.md)
- [Chrome Extension Compatibility](docs/EXTENSION_COMPATIBILITY.md)
- [Implementation Progress](docs/PROGRESS.md)
- [AWS Production Deployment Guide](infrastructure/aws/AWS_DEPLOYMENT.md)

---

## Quick Start (Docker Compose — Full Production-Like Stack)

Runs PostgreSQL 16, Redis 7, MinIO (S3-compatible private bucket), FastAPI API, Celery Worker, and Next.js Web Dashboard:

```bash
cp .env.example .env
docker compose up --build
```

After the stack is up, open the dashboard **AI Providers** page to connect ChatGPT or save a private API key.

Services:
- Web Dashboard: `http://localhost:3000`
- FastAPI Backend & OpenAPI Docs: `http://localhost:8000/docs`
- MinIO Console: `http://localhost:9001`

---

## Local Development Setup (Without Docker)

### 1. Backend API (`services/api`)

```bash
cd services/api
python3 -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
# Optional if system Chrome is not installed:
# playwright install chromium

# Start FastAPI (uses SQLite + Local Storage + Eager tasks by default when DATABASE_URL is unset)
uvicorn app.main:app --reload --port 8000
```

> **Configuring Real AI Providers**:
> Open the dashboard, go to **AI Providers**, and either connect ChatGPT or paste a private API key for OpenAI, Gemini, Grok, or Anthropic. Keys are stored per user and are not read from a local `.env` file.

### 2. Web Dashboard (`apps/web`)

```bash
# From repository root:
npm install
npm run dev:web
```

Open `http://localhost:3000`, register an account, create a profile, upload a PDF or DOCX primary resume, and start tailoring.

### 3. Chrome Extension Installation (`apps/extension`)

```bash
# Build production Chrome Manifest V3 bundle:
npm run build:extension
```

Install in Google Chrome:
1. Open `chrome://extensions`
2. Enable **Developer mode** (top right)
3. Click **Load unpacked**
4. Select `apps/extension/.output/chrome-mv3`
5. Pin **ResumePilot AI** to your toolbar and click its icon on any job posting to open the persistent Side Panel.
6. Reload the unpacked extension after pulling updates.
7. On first **Extract Page** or **Upload to Application**, approve the site-access prompt so the content script can read that job page.

---

## Running Automated Tests

```bash
# 1. Backend Pytest Suite (Auth, Refresh Rotation, Tenant Isolation, Prompt Injection, PDF/DOCX, 8-Stage Tailoring, Playwright PDF, Full 25-Step E2E)
cd services/api
.venv/Scripts/pytest -v

# 2. Frontend & Extension Unit Tests, Strict TypeScript Checks, and Production Builds
cd ../..
npm run test:web
npm run test:extension
npm run typecheck
npm run build:web
npm run build:extension
```
