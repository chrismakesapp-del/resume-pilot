# ResumePilot AI — REST API Specification (`/api/v1`)

All endpoints are versioned under `/api/v1`. OpenAPI 3.1 documentation is automatically served at `/docs` and `/openapi.json`.

## Conventions

- **Authentication**: `Authorization: Bearer <short-lived-jwt>` (15 min default). Refresh via `/api/v1/auth/refresh` with automatic rotation and family revocation on token reuse.
- **Error Envelope**:
  ```json
  {
    "error": {
      "code": "RESOURCE_NOT_FOUND",
      "message": "Profile not found in authorized account.",
      "details": null
    }
  }
  ```
- **Pagination**: `limit` (default 25, max 100) and `offset` (default 0) with `{ "items": [...], "total": 42, "limit": 25, "offset": 0 }`.
- **Idempotency**: `POST /api/v1/resume-generations` supports `Idempotency-Key` header or `idempotency_key` body field.

## Endpoints

### Authentication (`/api/v1/auth`)
- `POST /auth/register` — Register user, issue verification token, create default personal account, return access + refresh tokens.
- `POST /auth/login` — Authenticate with email/password, return access + refresh tokens.
- `POST /auth/refresh` — Rotate refresh token and issue fresh access + refresh token pair.
- `POST /auth/logout` — Revoke active refresh token family.
- `GET /auth/me` — Current user profile and active sessions.
- `PATCH /auth/me` — Update user display name or password.
- `DELETE /auth/me` — Securely delete user account and cascade owned data.
- `POST /auth/verify-email` — Verify email with token.
- `POST /auth/password-reset/request` — Request password reset token.
- `POST /auth/password-reset/confirm` — Confirm password reset.
- `GET /auth/sessions` — List active refresh token sessions.
- `DELETE /auth/sessions/{session_id}` — Revoke specific session.

### Accounts (`/api/v1/accounts`)
- `GET /accounts` — Return the signed-in user's account (auto-created if missing).
- `POST /accounts` — Recovery-only creation when a user has no account; otherwise `409 ACCOUNT_ALREADY_EXISTS`.
- `GET /accounts/{id}` — Retrieve account details and summary stats.
- `PATCH /accounts/{id}` — Rename or update settings/retention. The user's sole account cannot be archived.
- `DELETE /accounts/{id}` — Forbidden for the user's sole account; delete the user from settings instead.
- `GET /accounts/{id}/dashboard` — Dashboard KPIs, status distribution, upcoming interviews, recent generations, and activity feed.

### Profiles (`/api/v1/accounts/{id}/profiles` & `/api/v1/profiles`)
- `GET /accounts/{id}/profiles` — List profiles in account (optionally include archived).
- `POST /accounts/{id}/profiles` — Create a professional profile.
- `GET /profiles/{id}` — Retrieve full profile details including active primary resume metadata and verified supplementary experiences.
- `PATCH /profiles/{id}` — Edit profile fields, default prompt/template, preferred length, filename format, default flag, archive state.
- `POST /profiles/{id}/duplicate` — Duplicate profile cleanly within the same account.
- `DELETE /profiles/{id}` — Delete profile and purge its cloud assets.
- `GET /profiles/{id}/verified-experiences` — List confirmed supplementary experiences.
- `POST /profiles/{id}/verified-experiences` — Add confirmed supplementary experience.
- `DELETE /profiles/{id}/verified-experiences/{exp_id}` — Delete supplementary experience.

### Primary Resumes (`/api/v1/profiles/{id}/primary-resumes` & `/api/v1/primary-resumes`)
- `POST /profiles/{id}/primary-resumes` — Upload PDF or DOCX, store original in cloud storage, parse into structured JSON, create new version.
- `GET /profiles/{id}/primary-resumes` — List primary resumes and active version for profile.
- `GET /primary-resumes/{id}/versions` — List immutable version history for primary resume.
- `PATCH /primary-resumes/{id}/versions/{version_id}` — Review, edit, and confirm extracted structured resume (creates confirmed snapshot).
- `POST /primary-resumes/{id}/activate` — Activate a specific version as the active primary resume.

### Job Postings (`/api/v1/jobs`)
- `POST /jobs/extract` — Server-side extraction & optional AI-assisted fallback for raw HTML/text or metadata.
- `POST /jobs` — Create or match existing job posting (performs duplicate detection by external ID, canonical URL, and content hash; returns `is_duplicate` and `existing_applications`).
- `GET /jobs/search` — Full-text search across job postings within an account.
- `GET /jobs/{id}` — Retrieve job posting and all JD version snapshots.

### Resume Generation & Tailored Resumes (`/api/v1/resume-generations` & `/api/v1/tailored-resumes`)
- `POST /resume-generations` — Enqueue 8-stage AI resume tailoring task (idempotent).
- `GET /resume-generations/{id}` — Poll task status, stage, progress percent, token usage, cost, and linked tailored resume version.
- `GET /resume-generations/{id}/events` — Server-Sent Events (SSE) progress stream.
- `POST /resume-generations/{id}/cancel` — Request cancellation of in-flight generation task.
- `GET /tailored-resumes` — List tailored resumes with account/profile/search filters.
- `GET /tailored-resumes/{id}` — Retrieve tailored resume, all versions, generation report, match score, evidence map, gaps, and primary resume diff.
- `GET /tailored-resumes/{id}/download` — Stream authorized PDF bytes (or presigned URL if `?mode=presigned`) with sanitized download filename.
- `GET /tailored-resumes/{id}/preview-html` — Render exact HTML template preview for the selected version.
- `POST /tailored-resumes/{id}/versions` — Save manual edits as a new immutable version and render fresh PDF.

### Applications & Interview Prep (`/api/v1/applications`)
- `GET /applications` — Search and filter applications (company, title, candidate, account, profile, JD keywords, skills, URL, status, date range, resume version).
- `POST /applications` — Create application record linked to profile and job posting.
- `GET /applications/{id}` — Detailed application view with job posting, JD snapshot, tailored resume versions, upload events, status history, interviews.
- `PATCH /applications/{id}` — Update status, notes, recruiter info, interview date, application URL.
- `GET /applications/{id}/history` — Chronological status history & upload events.
- `POST /applications/{id}/upload-events` — Record browser extension upload verification or manual fallback event.
- `POST /applications/{id}/confirm-submission` — Confirm exact submitted resume version and transition status to `applied`.
- `GET /applications/{id}/interview-prep` — Full interview preparation workspace payload (side-by-side JD, confirmed submitted resume, all versions, primary resume version, match report, gaps, verified interview topics).
- `GET /applications/{id}/interview-prep/package` — Downloadable JSON/Markdown/HTML interview preparation bundle.
- `POST /applications/{id}/interviews` — Schedule/record an interview round.

### Prompts, Templates & Settings (`/api/v1/prompts`, `/api/v1/templates`, `/api/v1/settings`)
- `GET /prompts`, `POST /prompts`, `PATCH /prompts/{id}`, `DELETE /prompts/{id}`, `POST /prompts/{id}/versions`, `GET /prompts/{id}/versions`
- `GET /templates`, `POST /templates`, `PATCH /templates/{id}`, `DELETE /templates/{id}`, `POST /templates/{id}/versions`, `GET /templates/{id}/versions`
- `GET /settings/ai`, `PATCH /settings/ai` — Inspect and configure LLM provider (`grok`, `openai`, `anthropic`, `dev_test`) and model selection per account.
- `GET /settings/storage` — Inspect storage provider status, bucket, encryption, and retention settings.
