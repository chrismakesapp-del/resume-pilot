# ResumePilot AI — Testing Strategy & Verification

## 1. Test Pyramid

| Layer | Framework | Scope |
|---|---|---|
| Backend Unit & Integration | `pytest` + `FastAPI TestClient` | Auth, refresh token rotation, RBAC, tenant isolation, anti-IDOR, PDF/DOCX parsing, 8-stage tailoring workflow, factual validator, prompt injection defense, Playwright PDF rendering, storage provider, search, duplicate detection, interview prep, full 25-step acceptance scenario |
| Web Frontend Unit & Typecheck | `vitest` + `tsc --noEmit` + `next build` | API client, Zod schemas, Kanban/Table state utilities, diff helpers, strict TypeScript build |
| Browser Extension Tests | `vitest` (jsdom) + `wxt build` | Site extraction adapters (LinkedIn, Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Indeed, iCIMS, Generic), JSON-LD extraction, SPA DOM noise stripping, resume upload detector (rejecting cover letter/ID fields), `DataTransfer` injection & verification |
| End-to-End Verification | Playwright + live API & Web | Automated browser smoke & end-to-end flows |

## 2. Running All Tests Locally

### Backend (FastAPI / Python)
```bash
cd services/api
.venv/Scripts/pytest -v
```

### Shared Packages & Web App
```bash
npm run typecheck
npm run test --workspace=@resumepilot/web
npm run build --workspace=@resumepilot/web
```

### Chrome Extension
```bash
npm run test --workspace=@resumepilot/extension
npm run build --workspace=@resumepilot/extension
```

## 3. Acceptance Criteria Verification Matrix

The automated backend integration test suite (`services/api/tests/test_acceptance_e2e.py`) executes the complete 25-step acceptance flow:
1. User registers and logs in.
2. User creates an isolated account.
3. User creates two distinct professional profiles.
4. Each profile uploads a different real PDF/DOCX primary resume and confirms structured data.
5. Job posting extraction + duplicate detection runs cleanly.
6. Selecting Profile A generates a factual tailored resume passing all Stage 6 validations.
7. Playwright/PDF renderer produces a valid, text-searchable ATS-friendly PDF.
8. PDF, JSON, JD snapshot, and reports are persisted to storage with SHA-256 integrity.
9. Preview HTML and download PDF succeed with sanitized `CandidateName_CompanyName_JobTitle_YYYY-MM-DD_v01.pdf` filename.
10. Upload event tracking records verified / manual-fallback status without falsely marking Applied.
11. Confirming submission transitions status to `applied` and locks `submitted_resume_version_id`.
12. Searching by company returns the exact submitted resume and original JD.
13. Profile B remains completely isolated — zero data leakage across profiles or across accounts.
14. Regenerating a resume creates `v02` without overwriting the confirmed submitted `v01`.
15. Persisted state survives fresh database sessions and API restarts.

## 4. Test Fixtures Policy
All test resumes, candidate names, emails, companies, and job descriptions are 100% synthetic (e.g., `Alex Rivera`, `Jordan Chen`, `Nimbus Robotics`, `Helios Data Systems`). No real personal information is ever committed.
