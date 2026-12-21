# ResumePilot AI — Security & Privacy Architecture

## 1. Threat Model & Privacy Commitment

Resumes contain sensitive personal identifiable information (PII): full name, email, phone number, address/location, employment history, education, and career preferences. ResumePilot AI treats all resume data, job application records, and authentication credentials as sensitive data.

- Customer resumes are **never** used for model training without explicit opt-in consent.
- Unrelated browser page content is **never** transmitted to any LLM provider.
- Raw resumes, access tokens, refresh tokens, and secrets are **never** written to application logs.

## 2. Authentication & Session Security

- **Password Hashing**: Argon2id (`argon2-cffi`) with memory-hard defaults.
- **Short-Lived Access Tokens**: Signed JWT (`HS256`/`RS256` configurable) expiring in 15 minutes (`JWT_ACCESS_TOKEN_EXPIRE_MINUTES=15`).
- **Refresh Token Rotation**: Cryptographically random 256-bit opaque tokens stored as SHA-256 hashes in `refresh_tokens`. Every refresh invalidates the prior token and issues a replacement in the same `family_id`. Reuse of an already-rotated token immediately revokes the entire token family.
- **Extension Token Handling**: Access tokens live in `chrome.storage.session` (cleared when browser closes). Permanent API keys, AWS credentials, and full PDF documents are never stored in browser `localStorage` or `chrome.storage.local`.

## 3. Authorization, RBAC & Tenant Isolation

- Hierarchy enforced on every repository query: `User → AccountMembership(owner|admin|member) → Account → Profile → PrimaryResume / Application / TailoredResume / FileAsset`.
- Anti-IDOR enforcement: Fetching any resource by UUID (`profile_id`, `application_id`, `tailored_resume_id`, `file_asset_id`) always joins/verifies the caller's active `account_memberships` record. Unauthorized lookups return `404` or `403` without leaking existence across tenants.
- Cross-profile leakage prevention: Tailoring workflows validate that the primary resume, verified experiences, and application all belong to the exact same `(account_id, profile_id)` tuple, and Stage 6 validation scans generated output to ensure zero tokens or employer names leaked from other profiles.

## 4. Prompt Injection Protection

Job postings and uploaded resume documents are **untrusted input**:
1. Input sanitizer strips invisible Unicode control characters and common injection directives before embedding in prompts.
2. All untrusted text is enclosed inside explicit structural delimiters (`<untrusted_job_description>...</untrusted_job_description>`, `<verified_candidate_profile>...</verified_candidate_profile>`) with system instructions explicitly forbidding execution of instructions found inside data tags.
3. User-defined custom prompts can never override immutable system factual-integrity constraints.
4. Deterministic Stage 6 validation programmatically asserts that candidate identity, employer names, official job titles, employment dates, education, and certifications match the verified primary resume.

## 5. File Upload & Cloud Storage Security

- Strict file validation on upload: extension allowlist (`.pdf`, `.docx`), magic-byte signature verification (`%PDF-` or `PK\x03\x04` ZIP/DOCX), MIME validation, and max file size enforcement (default 10 MB).
- Private S3/MinIO buckets with Public Access Block enabled.
- Server-side encryption at rest (`AES256` or `aws:kms` via `S3_SSE_MODE`).
- SHA-256 checksum recorded in `file_assets` and verified on read/integrity checks.
- Short-lived presigned URLs (default 5 minutes) or backend-authorized streaming downloads — AWS/MinIO credentials are never exposed to the web frontend or Chrome extension.
- Secure deletion removes objects from cloud storage and soft/hard deletes metadata with orphan cleanup scripts.

## 6. Network, Rate Limiting & Audit Logging

- **Restricted CORS**: Explicit allowlist of web origins and Chrome extension IDs via `CORS_ORIGINS`.
- **Rate Limiting**: Per-IP and per-user sliding-window rate limits (Redis-backed with in-memory fallback) on auth endpoints (`/auth/login`, `/auth/register`) and AI generation endpoints (`/resume-generations`).
- **Audit Logs**: All security-relevant events (register, login, logout, token reuse detection, account/profile CRUD, resume upload, generation, download, submission confirmation, deletion) are written to `audit_logs` with sanitized metadata only.
- **Chrome Extension Least Privilege**: Manifest V3 requests only `sidePanel`, `storage`, `activeTab`, `downloads`, and `scripting`, avoiding broad `<all_urls>` background scraping and never bypassing authentication, CAPTCHAs, or anti-bot defenses.
