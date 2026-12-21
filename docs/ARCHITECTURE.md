# ResumePilot AI — System Architecture

## 1. High-Level Architecture

```text
+------------------------------+        +-----------------------------------+
|   Chrome Extension (WXT MV3) |        |    Next.js Web Dashboard (SSR)    |
|  - Side Panel UI (React)     |        |  - App Router + Tailwind + Query  |
|  - Site Extraction Adapters  |        |  - Table & Kanban Tracker         |
|  - Upload Adapters & Fallback|        |  - Resume Editor & Diff Viewer    |
|  - Background Service Worker |        |  - Interview Prep Workspace       |
+--------------+---------------+        +-----------------+-----------------+
               | HTTPS + Bearer JWT (CORS allowlisted)    |
               +-------------------+----------------------+
                                   v
                 +-----------------------------------+
                 |     FastAPI Backend (/api/v1)     |
                 |  - Auth, RBAC & Tenant Isolation  |
                 |  - REST APIs + SSE Progress       |
                 |  - Rate Limiter & Audit Logger    |
                 |  - Resume Parser (PyMuPDF/docx)   |
                 +-----+-----------+-----------+-----+
                       |           |           |
         +-------------+           |           +----------------+
         v                         v                            v
+------------------+     +-------------------+       +---------------------+
|  PostgreSQL 16   |     |  Redis 7 + Celery |       | S3 / MinIO Storage  |
|  - Relational DB |     |  - Async Workers  |       | - Private Buckets   |
|  - Full-Text GIN |     |  - Rate Limits    |       | - SSE Encryption    |
|  - Alembic Migr. |     |  - Task Progress  |       | - Presigned URLs    |
+------------------+     +---------+---------+       +---------------------+
                                   |
                   +---------------+---------------+
                   v                               v
         +-------------------+           +--------------------+
         |  LLM Provider Bus |           | Playwright Chromium|
         |  - Grok (default) |           | - HTML/CSS -> PDF  |
         |  - OpenAI         |           | - US Letter ATS    |
         |  - Anthropic      |           +--------------------+
         |  - DevTest (local)|
         +-------------------+
```

## 2. Monorepo Layout

- `apps/web`: Next.js App Router dashboard (`React`, `TypeScript`, `Tailwind CSS`, `TanStack Query`, `React Hook Form`, `Zod`).
- `apps/extension`: Chrome Manifest V3 extension powered by WXT (`Side Panel`, `Background Service Worker`, `Content Scripts`, modular `Site Adapters`, `Upload Adapters`).
- `services/api`: FastAPI backend organized cleanly into `api/`, `auth/`, `models/`, `schemas/`, `repositories/`, `services/`, `workflows/`, `providers/`, `storage/`, `workers/`, and `core/`.
- `packages/shared-types`: Shared TypeScript interfaces and Zod validation schemas synchronized with backend schemas.
- `packages/ui`: Shared UI helpers and design primitives.
- `packages/resume-templates`: Canonical ATS-friendly HTML/CSS resume templates shared across preview and Playwright PDF rendering.
- `infrastructure/`: Dockerfiles and AWS ECS/RDS/ElastiCache/S3 deployment blueprints.
- `docs/`: Specifications, architecture, schema, API, security, testing, compatibility, and progress tracking.

## 3. Backend Layer Separation

1. **`api/v1/` (HTTP Boundary)**: Request parsing, auth dependency injection, response serialization, HTTP error mapping, and SSE streaming. Zero domain or database query logic.
2. **`services/` (Application Services)**: Account/profile lifecycle, primary resume parsing & activation, job ingestion & deduplication, application lifecycle, prompt/template versioning, interview prep package generation.
3. **`workflows/tailoring.py` (8-Stage AI Engine)**: Deterministic state machine orchestrating validation, JD analysis, matching, strategy, generation, deterministic validation + repair, PDF rendering, and cloud storage persistence.
4. **`providers/` (LLM Abstraction)**: Uniform `LLMProvider` contract supporting Grok (`xAI`), OpenAI, Anthropic, and a clearly marked local `DevelopmentTestLLMProvider` when external keys are absent.
5. **`storage/` (Object Storage Abstraction)**: `StorageProvider` interface with `S3StorageProvider` (AWS S3 & MinIO) and `LocalFilesystemStorageProvider` (offline dev/test).
6. **`repositories/` (Data Access)**: Account- and user-scoped SQLAlchemy 2.x queries enforcing tenant boundaries on every read and write.
7. **`workers/` (Background Processing)**: Celery worker tasks with Redis broker, exponential backoff retries, idempotency protection, cancellation checks, and persistent task progress.

## 4. Storage Key Topology

All files are keyed strictly by immutable UUIDs:

```text
accounts/{account_id}/profiles/{profile_id}/primary-resumes/{resume_version_id}/original.{ext}
accounts/{account_id}/profiles/{profile_id}/primary-resumes/{resume_version_id}/structured.json
accounts/{account_id}/profiles/{profile_id}/applications/{application_id}/job-description.json
accounts/{account_id}/profiles/{profile_id}/applications/{application_id}/resumes/{tailored_resume_id}/resume.pdf
accounts/{account_id}/profiles/{profile_id}/applications/{application_id}/resumes/{tailored_resume_id}/resume.json
accounts/{account_id}/profiles/{profile_id}/applications/{application_id}/resumes/{tailored_resume_id}/generation-report.json
```

## 5. Prompt Precedence & Injection Defense

Precedence order (highest to lowest):
1. Per-generation custom instructions (appended within bounded user-preference tags)
2. Profile default prompt template
3. Account default prompt template
4. Global system default prompt template

Security guardrails:
- System factual integrity rules are immutable and always placed in the system message.
- Job descriptions and uploaded resume text are treated strictly as untrusted data inside delimited `<untrusted_job_description>` and `<verified_candidate_profile>` blocks, scrubbed of prompt-injection control sequences.
- Deterministic Stage 6 validation verifies identity, employer names, official titles, employment dates, metrics, skills, and cross-profile isolation before any PDF is rendered.
