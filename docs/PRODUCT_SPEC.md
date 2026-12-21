# ResumePilot AI — Product Specification

## 1. Product Overview

**ResumePilot AI** is a production-grade AI resume tailoring and job application management platform built around a Chrome Side Panel extension and a full-featured SaaS web dashboard backed by a multi-tenant FastAPI + PostgreSQL + Celery + S3/MinIO platform.

Candidates use ResumePilot AI to extract complete job descriptions directly from job boards and company career pages, select the right professional profile, generate an evidence-based tailored ATS-friendly PDF resume in seconds, upload it directly into the job application form, and preserve an immutable, searchable history of every job description, tailored resume, and submission for future interviews.

## 2. Core Design Principles

1. **Factual Integrity Above All**: Tailored resumes strictly preserve candidate identity, employers, official job titles, employment dates, education, certifications, and factual accomplishments. Missing skills are surfaced as explicit qualification gaps rather than fabricated.
2. **Strict Tenant & Profile Isolation**: Hierarchy is strictly `User → Account → Profile → Primary Resume → Tailored Resumes → Job Applications`. Each user has one account. Data from one user or profile is never mixed with or exposed to another.
3. **Immutability & Traceability**: Every primary resume update, manual resume edit, and AI tailoring run produces an immutable version linked to exact input snapshots, job description versions, prompts, templates, and LLM metadata.
4. **Minimal Manual Friction**: The Chrome Side Panel stays docked alongside job postings so candidates can extract, tailor, preview, download, and upload without tab switching.
5. **Honest Automation**: Automated resume upload verifies DOM acceptance and never falsely reports success. Uploading a resume never auto-submits an application or marks it as Applied without explicit confirmation.

## 3. Core Functional Scope

### 3.1 Account & Profile Hierarchy
- **Users**: Registration, login, logout, email verification, password reset, refresh token rotation, active session management, user settings, and secure account deletion.
- **Accounts**: Each user has exactly one account that represents that user. Registration creates it automatically. Users can rename the account and update retention settings. Additional career tracks are modeled as profiles, not extra accounts.
- **Profiles**: Distinct candidate profiles or career tracks with complete identity, contact details, URLs (LinkedIn/GitHub/Portfolio), headline, summary, structured history, career preferences, target roles, default prompt, default template, preferred length (`2-page` or `3-page`), verified supplementary experiences, duplicate/archive/delete/default actions.

### 3.2 Primary Resume Management
- Supports PDF (`.pdf`) and DOCX (`.docx`) upload with strict MIME, magic-byte, extension, and file-size validation.
- Stores immutable original files in private S3-compatible storage with SHA-256 checksums.
- Extracts structured sections (identity, headline, summary, employment history, nested employer projects, skills, education, certifications) using PyMuPDF and `python-docx`.
- Lets users review, edit, and confirm structured data before activating a version.
- Never overwrites the primary resume during tailoring; preserves complete primary resume version history.

### 3.3 Job Description Extraction Engine
- Modular site adapter architecture supporting LinkedIn Jobs, Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Indeed, iCIMS, and generic career pages.
- Multi-tier strategy: JSON-LD `JobPosting` → Site DOM selectors → Semantic HTML/metadata → Cleaned visible content → Optional backend AI extraction fallback → Manual paste fallback.
- SPA support via `MutationObserver`, noise removal (nav/ads/footers/recommended jobs), duplicate detection via external job ID, canonical URL, and normalized content hash.

### 3.4 Stateful AI Resume Tailoring Workflow
Eight explicit, persisted stages:
1. **Input Validation & Snapshot**
2. **Job Description Analysis** (must-have vs. preferred skills, seniority, domain, ATS keywords)
3. **Resume Matching** (strong/partial matches, gaps, evidence map, internal estimated match score)
4. **Tailoring Strategy** (emphasis, bullet reordering, skill prioritization, terminology alignment)
5. **Structured Resume Generation** (JSON schema output via Grok/OpenAI/Anthropic or dev test provider)
6. **Deterministic & AI-Assisted Validation** (identity/employer/title/date/metric/skill/cross-profile/duplicate/keyword-stuffing checks + bounded repair loop)
7. **ATS-Friendly PDF Rendering** (HTML/CSS template rendered via Playwright Chromium to US Letter PDF)
8. **Cloud Storage & Record Persistence** (PDF, JSON, JD snapshot, analysis, match report, validation report, prompt & template snapshots)

### 3.5 Automatic Resume Upload & Fallbacks
- Resume-specific file input detection rejecting cover letter, ID, photo, and unrelated inputs.
- Fetches authorized PDF bytes through backend, constructs browser `File` via `DataTransfer`, dispatches `input`/`change`/`drop` events, and verifies DOM file acceptance.
- Provides a clear manual fallback (download PDF + visually highlight target input) whenever sites block programmatic upload.
- Logs every upload attempt in `upload_events`.

### 3.6 Application History, Search & Interview Preparation
- Full application lifecycle statuses: `saved`, `resume_generated`, `resume_uploaded`, `applied`, `interview_scheduled`, `interviewing`, `offer_received`, `rejected`, `withdrawn`, `archived`.
- Table and Kanban tracker views with PostgreSQL full-text search across company, title, candidate, JD text, skills, URL, status, date range, and resume version.
- Dedicated Interview Preparation Workspace per application with side-by-side original JD & confirmed submitted resume, all versions, primary resume provenance, match analysis, qualification gaps, verified interview topics, notes, timeline, and downloadable preparation package.

## 4. Non-Functional Requirements
- **Security**: Argon2id password hashing, short-lived JWTs, opaque rotated refresh tokens, strict RBAC/tenant isolation, rate limiting, prompt injection defense, encrypted S3 storage, audit logs without PII/secret leakage.
- **Reliability**: Asynchronous Celery task execution with Redis, idempotency keys, retries with exponential backoff, cancellation, and persisted progress across browser/server restarts.
- **Maintainability**: Strict TypeScript, typed Python 3.x + Pydantic v2, clean separation of routes/services/repositories/workflows/providers/adapters.
