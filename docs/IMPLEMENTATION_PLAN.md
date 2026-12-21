# ResumePilot AI — Phased Implementation Plan

## Phase 1: Foundation & Multi-Tenant Core
- Monorepo setup (`apps/web`, `apps/extension`, `services/api`, `packages/*`, `infrastructure/*`, `docs/`).
- Docker Compose configuration (`postgres`, `redis`, `minio`, `minio-init`, `api`, `worker`, `web`).
- FastAPI core configuration, structured logging, security utilities (Argon2id, JWT, refresh token rotation, rate limiting, CORS).
- Complete 24-table SQLAlchemy 2.x schema and Alembic migrations (with PostgreSQL native UUID/JSONB/GIN FTS support + SQLite test compatibility).
- Authentication, User, Account, Membership (RBAC), and Profile APIs + Verified Experiences.
- Seed global default prompt template and default ATS-friendly HTML/CSS resume templates.
- Unit & API tests for auth, accounts, profiles, and tenant isolation.

## Phase 2: Primary Resume Management & Cloud Storage
- `StorageProvider` interface with `S3StorageProvider` (Amazon S3 & MinIO) and `LocalFilesystemStorageProvider` (offline local dev/test).
- File upload validation (MIME type, magic bytes, extension, max size, SHA-256 checksum).
- PDF (PyMuPDF) and DOCX (`python-docx`) text extraction and structured resume parser.
- Primary resume version history, user review/confirmation editing, and version activation.
- Tests for PDF/DOCX parsing, cloud storage key topology, checksums, and non-overwrite invariants.

## Phase 3: Stateful 8-Stage AI Resume Tailoring & PDF Rendering
- `LLMProvider` abstraction with `GrokLLMProvider`, `OpenAILLMProvider`, `AnthropicLLMProvider`, and `DevelopmentTestLLMProvider`.
- Prompt injection defense and prompt precedence resolver (per-gen → profile → account → global).
- 8-stage tailoring workflow (`Input Validation` → `JD Analysis` → `Resume Matching` → `Tailoring Strategy` → `Structured Generation` → `Deterministic Validation & Repair` → `Playwright Chromium PDF Rendering` → `Cloud Storage Persistence`).
- Celery + Redis background task queue with progress tracking, SSE events, idempotency keys, retries, cancellation, and cost/token accounting.
- Manual resume version editing and primary-vs-tailored structured diff computation.
- Tests for factual integrity, anti-hallucination validator, cross-profile leakage prevention, PDF text selectability, and task idempotency.

## Phase 4: Browser Extension (WXT MV3 Side Panel & JD Extraction)
- WXT Chrome Manifest V3 extension with persistent Side Panel, Background Service Worker, and Content Scripts.
- Minimal Chrome permissions, secure session token storage (`chrome.storage.session`), last-selected account/profile persistence.
- Modular Job Description Extraction Engine with 4-tier strategy (JSON-LD → Site DOM → Semantic HTML → Visible Content + AI/Manual fallback) and SPA `MutationObserver`.
- Dedicated website adapters: LinkedIn Jobs, Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Indeed, iCIMS, and Generic career pages.
- Full Side Panel workflow: Auth, Account/Profile picker, JD extract/edit, duplicate detection warning, prompt & custom instructions, generation progress (persisted across panel close/reopen), match score & gaps, PDF preview, download, history, dashboard deep links.

## Phase 5: Automatic Resume Upload & Manual Fallback
- Resume-specific file input detector rejecting cover letter, ID, photo, and unrelated file fields.
- Website-specific upload adapters (Greenhouse, Lever, Ashby, Workday, LinkedIn, SmartRecruiters, Generic + drag-and-drop + same-origin iframe).
- Authorized PDF fetch → `File` + `DataTransfer` injection → event dispatch → DOM acceptance verification → `POST /applications/{id}/upload-events`.
- Honest manual fallback (download PDF + visual field highlight) when sites restrict programmatic file inputs.
- Vitest test suite for extraction adapters and upload detection/verification logic.

## Phase 6: Web Dashboard, Application Tracker & Interview Prep
- Next.js App Router SaaS dashboard with light/dark mode, responsive sidebar, TanStack Query, React Hook Form, Zod.
- All required pages: Login, Register, Overview, Accounts, Profiles, Primary Resumes, Resume Editor & Diff Viewer, Tailored Resume Library, Application Tracker (Table + Kanban views), Application Detail, Interview Preparation Workspace (side-by-side JD & submitted resume + downloadable prep package), Prompts, Templates, AI Settings, Storage Settings, User Settings.
- Full-text search, multi-facet filtering, duplicate detection, and explicit submission confirmation.

## Phase 7: Production Hardening, Testing & Deployment
- Comprehensive Pytest suite (auth, RBAC, tenant isolation, IDOR, prompt injection, parsing, tailoring, PDF rendering, applications, search, interview prep, full 25-step acceptance scenario).
- Frontend TypeScript strict check, Vitest unit tests, and Next.js production build.
- Extension Vitest tests and WXT Chrome MV3 production build.
- GitHub Actions CI/CD workflow, Dockerfiles, AWS deployment blueprint, and complete documentation (`SECURITY.md`, `TESTING.md`, `EXTENSION_COMPATIBILITY.md`, `PROGRESS.md`, `README.md`).
