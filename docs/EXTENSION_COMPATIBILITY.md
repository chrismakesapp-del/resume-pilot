# ResumePilot AI — Chrome Extension Compatibility Matrix

## 1. Architecture Overview

The Chrome extension (`apps/extension`) uses **WXT** with **Chrome Manifest V3**, a persistent **Side Panel**, a **Background Service Worker**, and a modular **Content Script** with independent extraction and upload adapters.

Host access is requested at runtime for the active job-page origin. The side panel pings the content script and injects it if needed, which is required because Manifest V3 does not grant `https://*/*` automatically. API calls to `localhost:8000` use explicit host permissions.

The side panel resolves the active tab with `lastFocusedWindow` and the `"tabs"` permission. Side-panel button clicks do not grant `activeTab`, and without `"tabs"` or host access Chrome hides `tab.url`, which previously surfaced as a false "No active browser tab found" error.

## 2. Supported Job Boards & ATS Platforms

| Platform | Detection Pattern | Extraction Strategy | Resume Upload Support | Known Constraints / Fallback |
|---|---|---|---|---|
| **LinkedIn Jobs** | `linkedin.com/jobs/*` | JSON-LD → `.jobs-description__content` / `.show-more-less-html__markup` → SPA MutationObserver | Easy Apply `input[type="file"]` (resume-labeled) | Easy Apply modal renders dynamically; if modal is closed or blocks programmatic assignment, manual fallback highlights upload button & downloads PDF. |
| **Greenhouse** | `boards.greenhouse.io/*`, `job-boards.greenhouse.io/*`, embedded `#grnhse_iframe` | JSON-LD → `#content` / `.job__description` / `.app-title` | `#resume` / `input[type="file"][id*="resume"]` (explicitly excludes `#cover_letter`) | Cross-origin embedded iframes require opening the direct Greenhouse URL or using manual fallback. |
| **Lever** | `jobs.lever.co/*` | JSON-LD → `.posting-headline` + `.section-wrapper` | `input[type="file"][name="resume"]` / `.application-upload` | Standard file input accepts `DataTransfer` assignment + `change` event cleanly. |
| **Ashby** | `jobs.ashbyhq.com/*` | JSON-LD → `[class*="ashby-job-posting"]` / semantic `<main>` | Resume-scoped `input[type="file"]` inside `[class*="resume"]` / label match | React synthetic file handlers verified via DOM filename pill check; manual fallback if custom dropzone requires trusted click. |
| **Workday** | `*.myworkdayjobs.com/*` | JSON-LD → `[data-automation-id="jobPostingDescription"]` + `[data-automation-id="jobPostingHeader"]` | `[data-automation-id="file-upload-input-ref"]` + drag-and-drop dropzone | Multi-step Workday portals sometimes require user click on "Select files" before input mounts; manual fallback highlights the dropzone. |
| **SmartRecruiters** | `jobs.smartrecruiters.com/*` | JSON-LD → `.job-sections` / `[itemprop="description"]` | Resume-scoped `input[type="file"]` or dropzone | Shadow DOM / custom upload widgets fall back gracefully with clear guidance. |
| **Indeed** | `indeed.com/viewjob*`, `indeed.com/jobs*` | JSON-LD → `#jobDescriptionText` + `[data-testid="jobsearch-JobInfoHeader-title"]` | Indeed Apply resume file input when present | External redirects navigate to employer ATS where that ATS adapter takes over. |
| **iCIMS** | `*.icims.com/*` | JSON-LD → `.iCIMS_JobContent` + same-origin iframe `#icims_content_iframe` | Resume-labeled `input[type="file"]` in document or same-origin iframe | Cross-origin iCIMS frames trigger guided manual fallback. |
| **Generic Career Pages** | Any other `http(s)://*` page | 1. JSON-LD `JobPosting` → 2. OpenGraph/meta + semantic `<main>/<article>` → 3. Cleaned visible text → 4. Optional backend AI extraction → 5. Manual paste | Heuristic resume-only `input[type="file"]` scoring (strictly rejects cover letter, photo, ID, transcript) | Never uploads to ambiguous inputs; triggers manual fallback if confidence is below threshold. |

## 3. Anti-Bot, Auth & Safety Rules

- Never bypasses login walls, CAPTCHAs, Cloudflare challenges, or anti-bot protections.
- Never silently uploads a resume from another profile or into a cover letter / ID upload input.
- Never automatically clicks "Submit Application".
- Always verifies DOM acceptance after `DataTransfer` assignment and logs honest verification status (`verified`, `failed`, or `manual_fallback`) to `/api/v1/applications/{id}/upload-events`.
