import type { ExtractedJobPayload } from "@resumepilot/shared-types";

const TRACKING_PARAMS = new Set([
  "utm_source",
  "utm_medium",
  "utm_campaign",
  "utm_term",
  "utm_content",
  "ref",
  "trk",
  "gh_src",
  "lever-source",
  "fbclid",
  "gclid",
]);

const NOISE_SELECTORS = [
  "nav",
  "footer",
  "aside",
  "script",
  "style",
  "noscript",
  "[role='navigation']",
  "[role='banner']",
  "[role='contentinfo']",
  "[role='dialog']",
  "[class*='cookie']",
  "[id*='cookie']",
  "[class*='Cookie']",
  "[class*='similar-jobs']",
  "[class*='related-jobs']",
  "[class*='recommended']",
  "[class*='advertisement']",
  "[data-testid*='recommended']",
  ".apply-button",
  ".apply-link-marker",
  ".preview-upper-apply-btn",
  ".preview-bottom-apply-btn",
  ".mobile-apply-btn",
  ".job-description-share",
  ".job-description-share-content",
  ".job-description-vsid-info",
  ".job-description-snackbar",
  ".job-description-apply-item",
  ".description-footer-container",
  ".footer-adp-logo-section",
  "#onetrust-banner-sdk",
  "#onetrust-consent-sdk",
];

const NOISE_LINES = new Set([
  "apply",
  "apply now",
  "save job",
  "share",
  "report this job",
  "similar jobs",
  "related jobs",
  "view all jobs",
  "all jobs",
  "sign in",
  "sign up",
  "back to jobs",
  "skip to content",
  "skip to site index",
]);

const DEDICATED_JD_SELECTORS = [
  ".job-description-data",
  '[data-automation-id="jobPostingDescription"]',
  "#jobDescriptionText",
  "#job-details",
  ".jobs-description__content",
  ".jobs-box__html-content",
  ".job-preview-details",
  '[itemprop="description"]',
  ".job__description",
  ".job-description",
  '[class*="JobDescription"]',
  '[class*="jobDescription"]',
  '[class*="jobDetailContent"]',
  ".job-sections",
  '[class*="ashby-job-posting-brief-description"]',
  '[class*="job-description"]',
];

const FALLBACK_JD_SELECTORS = ["article", "main", '[role="main"]'];

const ATS_OR_GENERIC_COMPANY_TOKENS = new Set([
  "recruiting",
  "jobs",
  "job",
  "careers",
  "career",
  "apply",
  "www",
  "boards",
  "board",
  "talent",
  "hire",
  "hiring",
  "ats",
  "portal",
  "candidate",
  "candidates",
  "paylocity",
  "greenhouse",
  "lever",
  "ashby",
  "ashbyhq",
  "workday",
  "myworkdayjobs",
  "smartrecruiters",
  "icims",
  "indeed",
  "linkedin",
  "jobdiva",
  "ultipro",
  "ukg",
  "adp",
  "workforcenow",
  "myjobs",
  "recruitment",
  "mascsr",
  "mdf",
  "successfactors",
  "taleo",
  "bamboohr",
  "jobvite",
  "dice",
  "rippling",
  "unknown",
  "company",
  "companylogo",
  "logo",
]);

const ATS_HOST_PATTERN =
  /(paylocity\.com|greenhouse\.io|lever\.co|ashbyhq\.com|myworkdayjobs\.com|workday\.com|smartrecruiters\.com|icims\.com|indeed\.com|linkedin\.com|jobdiva\.com|ultipro\.com|bamboohr\.com|jobvite\.com|taleo\.net|successfactors\.com|dice\.com|rippling\.com|adp\.com)$/i;

const GENERIC_COMPANY_LABELS = new Set([
  "company logo",
  "career center",
  "recruitment",
  "candidate portal",
  "job posting",
  "current openings",
]);

const ROLE_HINT =
  /\b(engineer|developer|manager|director|analyst|scientist|designer|architect|specialist|intern|internship|lead|officer|consultant|recruiter|coordinator|administrator|programmer|technician)\b/i;

const BLOCK_TAGS = new Set([
  "ADDRESS",
  "ARTICLE",
  "ASIDE",
  "BLOCKQUOTE",
  "BR",
  "DIV",
  "DL",
  "DT",
  "DD",
  "FIGCAPTION",
  "FIGURE",
  "FOOTER",
  "H1",
  "H2",
  "H3",
  "H4",
  "H5",
  "H6",
  "HEADER",
  "HR",
  "LI",
  "MAIN",
  "NAV",
  "OL",
  "P",
  "PRE",
  "SECTION",
  "TABLE",
  "TR",
  "UL",
]);

export function canonicalizeJobUrl(rawUrl: string): string {
  try {
    const parsed = new URL(rawUrl);
    for (const key of [...parsed.searchParams.keys()]) {
      if (TRACKING_PARAMS.has(key.toLowerCase())) {
        parsed.searchParams.delete(key);
      }
    }
    parsed.hash = "";
    return parsed.toString().replace(/\/$/, "");
  } catch {
    return rawUrl;
  }
}

export function normalizeTitle(title: string): string {
  return title
    .replace(/\s+/g, " ")
    .replace(/\s*[-–|]\s*(remote|hybrid|onsite|us|usa|full[- ]?time).*$/i, "")
    .trim();
}

export function cleanText(raw: string): string {
  return raw
    .replace(/\r\n/g, "\n")
    .split("\n")
    .map((line) => line.replace(/[ \t]+/g, " ").trim())
    .filter((line, idx, arr) => {
      if (!line) return idx > 0 && arr[idx - 1] !== "";
      return !NOISE_LINES.has(line.toLowerCase());
    })
    .join("\n")
    .trim();
}

function collectBlockText(node: Node, parts: string[]): void {
  if (node.nodeType === Node.TEXT_NODE) {
    const text = node.textContent || "";
    if (text) parts.push(text);
    return;
  }
  if (node.nodeType !== Node.ELEMENT_NODE) return;
  const el = node as Element;
  const tag = el.tagName.toUpperCase();
  if (tag === "SCRIPT" || tag === "STYLE" || tag === "NOSCRIPT") return;
  if (tag === "BR") {
    parts.push("\n");
    return;
  }
  if (tag === "LI") parts.push("\n- ");
  else if (BLOCK_TAGS.has(tag)) parts.push("\n");
  for (const child of Array.from(el.childNodes)) {
    collectBlockText(child, parts);
  }
  if (BLOCK_TAGS.has(tag) && tag !== "BR") parts.push("\n");
}

export function extractCleanedElementText(el: Element | null): string {
  if (!el) return "";
  const clone = el.cloneNode(true) as Element;
  for (const sel of NOISE_SELECTORS) {
    clone.querySelectorAll(sel).forEach((node) => node.remove());
  }
  // Detached clones make innerText fall back to textContent in Chrome, which
  // concatenates adjacent paragraphs. Walk block nodes so JD structure survives.
  const parts: string[] = [];
  collectBlockText(clone, parts);
  return cleanText(parts.join(""));
}

export function findJobDescriptionElement(doc: Document): { element: Element | null; dedicated: boolean } {
  for (const sel of DEDICATED_JD_SELECTORS) {
    const el = doc.querySelector(sel);
    if (el && extractCleanedElementText(el).length >= 120) {
      return { element: el, dedicated: true };
    }
  }
  for (const sel of FALLBACK_JD_SELECTORS) {
    const el = doc.querySelector(sel);
    if (el && extractCleanedElementText(el).length >= 120) {
      return { element: el, dedicated: false };
    }
  }
  return { element: doc.body, dedicated: false };
}

function normalizeCompanyToken(value: string): string {
  return value.trim().toLowerCase().replace(/[^a-z0-9]+/g, "");
}

export function humanizeCompanySlug(slug: string): string {
  return slug
    .replace(/[-_]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function isAtsHost(host: string): boolean {
  return ATS_HOST_PATTERN.test(host.replace(/^www\./i, "").toLowerCase());
}

export function isUnreliableCompanyName(name: string | null | undefined, url?: URL): boolean {
  const cleaned = (name || "").replace(/\s+/g, " ").trim();
  if (!cleaned) return true;
  const token = normalizeCompanyToken(cleaned);
  if (!token || ATS_OR_GENERIC_COMPANY_TOKENS.has(token)) return true;
  if (GENERIC_COMPANY_LABELS.has(cleaned.toLowerCase())) return true;
  if (/^wd\d+$/i.test(cleaned) || /^\d+$/.test(cleaned)) return true;
  if (/\b(recruiting|careers|career site|career center|jobs)\b/i.test(cleaned)) return true;
  if (!url) return false;
  const host = url.hostname.replace(/^www\./i, "").toLowerCase();
  const hostLabels = host.split(".").filter(Boolean);
  if (isAtsHost(host) && hostLabels.some((label) => normalizeCompanyToken(label) === token)) {
    return true;
  }
  const pathSlug = url.pathname.split("/").filter(Boolean)[0] || "";
  if (isAtsHost(host) && normalizeCompanyToken(pathSlug) === token) {
    return true;
  }
  return false;
}

export function companyFromHostname(url: URL): string {
  const host = url.hostname.replace(/^www\./i, "").toLowerCase();
  if (isAtsHost(host)) {
    const slug = url.pathname.split("/").filter(Boolean)[0] || "";
    if (
      slug &&
      !ATS_OR_GENERIC_COMPANY_TOKENS.has(normalizeCompanyToken(slug)) &&
      !/^(jobs?|careers?|job|details|portal|embed|recruitment)$/i.test(slug) &&
      !/^[0-9a-f-]{8,}$/i.test(slug)
    ) {
      return humanizeCompanySlug(slug);
    }
    return "";
  }
  for (const label of host.split(".")) {
    if (!label || ATS_OR_GENERIC_COMPANY_TOKENS.has(normalizeCompanyToken(label))) continue;
    if (/^wd\d+$/i.test(label) || /^\d+$/.test(label) || label.length < 2) continue;
    return humanizeCompanySlug(label);
  }
  return "";
}

export function parseCompanyAndTitle(raw: string): { company?: string; title?: string } {
  const text = (raw || "").replace(/\s+/g, " ").trim();
  if (!text) return {};
  const atMatch = text.match(/^(.*?)\s+at\s+(.*)$/i);
  if (atMatch) {
    const left = atMatch[1].trim();
    const right = atMatch[2].trim();
    if (ROLE_HINT.test(left) && !ROLE_HINT.test(right)) {
      return { title: left, company: right };
    }
  }
  const parts = text.split(/\s+[-|–—]\s+/);
  if (parts.length >= 2) {
    const left = parts[0].trim();
    const right = parts.slice(1).join(" - ").trim();
    if (ROLE_HINT.test(right) && !ROLE_HINT.test(left)) {
      return { company: left, title: right };
    }
    if (ROLE_HINT.test(left) && !ROLE_HINT.test(right)) {
      return { title: left, company: right };
    }
  }
  return { title: text };
}

export function stripCompanyFromTitle(title: string, company: string): string {
  const cleanTitle = (title || "").replace(/\s+/g, " ").trim();
  const cleanCompany = (company || "").replace(/\s+/g, " ").trim();
  if (!cleanTitle || !cleanCompany) return cleanTitle;
  const escaped = cleanCompany.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return cleanTitle
    .replace(new RegExp(`^${escaped}\\s*[-|–—:]\\s*`, "i"), "")
    .replace(new RegExp(`\\s*[-|–—:]\\s*${escaped}$`, "i"), "")
    .replace(new RegExp(`\\s+at\\s+${escaped}$`, "i"), "")
    .trim() || cleanTitle;
}

export function readMetaContent(doc: Document, selectors: string[]): string {
  for (const sel of selectors) {
    const value = doc.querySelector(sel)?.getAttribute("content")?.replace(/\s+/g, " ").trim();
    if (value) return value;
  }
  return "";
}

export function extractEmbeddedPageData(doc: Document): Record<string, unknown> | null {
  for (const script of Array.from(doc.querySelectorAll("script"))) {
    const text = script.textContent || "";
    const match = text.match(/window\.pageData\s*=\s*(\{[\s\S]*?\});/);
    if (!match) continue;
    try {
      const parsed = JSON.parse(match[1]);
      if (parsed && typeof parsed === "object") return parsed as Record<string, unknown>;
    } catch {
      // Ignore malformed embedded page data
    }
  }
  return null;
}

const SECTION_HEADINGS = new Set([
  "the role",
  "role summary",
  "job description",
  "job details",
  "what you'll do",
  "what you’ll do",
  "what you bring",
  "what you'll bring",
  "what we’re looking for",
  "what we're looking for",
  "requirements",
  "qualifications",
  "responsibilities",
  "about the role",
  "about us",
  "overview",
  "eeo form",
  "description",
]);

const LOCATION_OR_EMPLOYMENT =
  /\b(remote|hybrid|onsite|on-site|full[- ]?time|part[- ]?time|contract|united states|usa)\b/i;

export function isSectionHeading(value: string): boolean {
  return SECTION_HEADINGS.has((value || "").replace(/\s+/g, " ").trim().toLowerCase());
}

export function looksLikePortalChrome(text: string): boolean {
  return descriptionNoiseScore(text) > 0 || looksLikeJobDivaChrome(text);
}

function looksLikeJobDivaChrome(text: string): boolean {
  const low = (text || "").toLowerCase();
  return (
    low.includes("quick security check") ||
    low.includes("confirm you're human") ||
    low.includes("couldn't verify your browser") ||
    low.includes("create job alert") ||
    (low.includes("job description") && (low.includes("eeo form") || low.includes("search jobs")))
  );
}

const PAGE_CHROME_MARKERS = [
  "skip to content",
  "skip to site index",
  "cookie consent",
  "manage cookie preferences",
  "strictly necessary cookies",
  "your privacy",
  "upgrade to turbo",
  "apply with autofill",
  "insider connection",
  "why this job is a match",
  "ask orion",
  "customize your resume",
  "similar jobs",
  "related jobs",
  "recommended jobs",
  "facebooklinkedin",
  "copy url",
  "unable to complete this application due to a disability",
  "powered by",
];

const TRAILING_CHROME_LINE =
  /^(cookie consent manager|your privacy\b|similar jobs|related jobs|recommended jobs|why this job is a match|apply with autofill|upgrade to turbo\b|ask orion|ai tools|customize your resume|manage cookie preferences|copyright\b|powered by\b|privacy\s*\|?\s*legal|to manage your preferences|#li-[\w-]+|back\s*apply|back$|apply$)\b/i;

const LEADING_CHROME_LINE =
  /^(skip to |sign in$|sign up$|back to jobs$|earn up to |jobs$|esc$|early applicant|apply with autofill$|report issue$|original job post$|facebook\s*linkedin|copy url$|share$|today$|requisition id\b|salary range\b)/i;

const DISABILITY_NOTICE =
  /unable to complete this application due to a disability/i;

const JD_BODY_START =
  /^(role summary|the role|job description|about the role|responsibilities|what you.?ll do|what you bring|requirements|qualifications)\b/i;

function isIconOnlyLine(line: string): boolean {
  return Boolean(line) && line.length <= 4 && !/[A-Za-z0-9]/.test(line);
}

function looksLikeJdBodyLine(line: string): boolean {
  const text = (line || "").replace(/\s+/g, " ").trim();
  if (!text) return false;
  return (
    text.length >= 80 ||
    isSectionHeading(text) ||
    /^[-*•]/.test(text) ||
    JD_BODY_START.test(text)
  );
}

function isPortalHeaderLine(line: string): boolean {
  const text = (line || "").replace(/\s+/g, " ").trim();
  if (!text) return true;
  if (LEADING_CHROME_LINE.test(text) || NOISE_LINES.has(text.toLowerCase()) || DISABILITY_NOTICE.test(text)) {
    return true;
  }
  if (/^(facebook|linkedin|email|x|copy url)$/i.test(text)) return true;
  if (/^today\s*requisition id\b/i.test(text)) return true;
  if (/^salary range\b/i.test(text)) return true;
  if (/^(remote|hybrid|on-?site).{0,40}$/i.test(text) && text.length <= 40) return true;
  return text.length <= 90 && !/[.!?]$/.test(text) && !JD_BODY_START.test(text);
}

export function descriptionNoiseScore(text: string): number {
  const low = (text || "").toLowerCase();
  return PAGE_CHROME_MARKERS.reduce((score, marker) => score + (low.includes(marker) ? 1 : 0), 0);
}

export function refineJobDescriptionText(raw: string): string {
  const lines = cleanText(raw || "").split("\n");
  if (!lines.length) return "";

  let start = lines.findIndex((line) => looksLikeJdBodyLine(line));
  if (start < 0) start = 0;
  while (start > 0) {
    const prev = (lines[start - 1] || "").trim();
    if (
      !prev ||
      isIconOnlyLine(prev) ||
      LEADING_CHROME_LINE.test(prev) ||
      NOISE_LINES.has(prev.toLowerCase()) ||
      DISABILITY_NOTICE.test(prev)
    ) {
      start -= 1;
      continue;
    }
    if (prev.length <= 90 && descriptionNoiseScore(prev) === 0) {
      start -= 1;
      continue;
    }
    break;
  }

  const bodyMarker = lines.findIndex((line) => JD_BODY_START.test((line || "").trim()));
  if (bodyMarker > 0) {
    const leading = lines.slice(0, bodyMarker);
    const sawPortalChrome = leading.some(
      (line) =>
        DISABILITY_NOTICE.test(line) ||
        LEADING_CHROME_LINE.test(line.trim()) ||
        descriptionNoiseScore(line) > 0 ||
        /^facebook/i.test(line.trim())
    );
    if (sawPortalChrome && leading.every((line) => isPortalHeaderLine(line))) {
      start = bodyMarker;
    }
  }

  const body = lines.slice(start);
  const end = body.findIndex((line, idx) => {
    if (idx === 0) return false;
    const text = line.trim();
    return TRAILING_CHROME_LINE.test(text) || /^when you visit our website, we may store cookies/i.test(text);
  });
  const sliced = (end >= 0 ? body.slice(0, end) : body)
    .map((line) => line.trimEnd())
    .filter((line, idx, arr) => {
      const text = line.trim();
      if (!text) return idx > 0 && arr[idx - 1].trim() !== "";
      if (isIconOnlyLine(text) || LEADING_CHROME_LINE.test(text) || NOISE_LINES.has(text.toLowerCase())) return false;
      if (DISABILITY_NOTICE.test(text) || TRAILING_CHROME_LINE.test(text)) return false;
      if (/^facebook\s*linkedin/i.test(text) || /^#li-[\w-]+$/i.test(text)) return false;
      return true;
    });
  return sliced.join("\n").trim();
}

function nonEmptyLineCount(text: string): number {
  return (text || "").split("\n").filter((line) => line.trim()).length;
}

export function chooseJobDescription(
  jsonLdDescription: string,
  siteDescription: string,
  siteMethod?: string | null
): { text: string; source: "json_ld" | "site" } {
  const jsonText = refineJobDescriptionText(jsonLdDescription);
  const siteText = refineJobDescriptionText(siteDescription);
  const jsonOk = jsonText.length >= 40;
  const siteOk = siteText.length >= 80;
  const dedicatedSite = /site_adapter_|job_description_element/.test(siteMethod || "");

  if (jsonOk && siteOk) {
    const jsonNoise = descriptionNoiseScore(jsonText);
    const siteNoise = descriptionNoiseScore(siteText);
    if (siteNoise > jsonNoise) return { text: jsonText, source: "json_ld" };
    const jsonFlattened = nonEmptyLineCount(jsonText) <= 2 && jsonText.length >= 180;
    if (
      dedicatedSite &&
      siteNoise === 0 &&
      jsonFlattened &&
      nonEmptyLineCount(siteText) > nonEmptyLineCount(jsonText)
    ) {
      return { text: siteText, source: "site" };
    }
    return { text: jsonText, source: "json_ld" };
  }
  if (jsonOk) return { text: jsonText, source: "json_ld" };
  return { text: siteText || jsonText, source: "site" };
}

export function sliceJobDescriptionSection(text: string): string {
  const lines = (text || "").split("\n");
  const start = lines.findIndex((line) => line.trim().toLowerCase() === "job description");
  const body = start >= 0 ? lines.slice(start + 1) : [...lines];
  const end = body.findIndex((line) => {
    const low = line.trim().toLowerCase();
    return (
      low === "eeo form" ||
      low === "ask swiftcv ai" ||
      low === "create job alert" ||
      /is committed to the development of a creative/i.test(line)
    );
  });
  return (end >= 0 ? body.slice(0, end) : body).join("\n").trim();
}

export function parseJobHeaderFromDescription(text: string): { title?: string; company?: string } {
  const lines = (text || "")
    .split("\n")
    .map((line) => line.replace(/\s+/g, " ").trim())
    .filter(Boolean);
  if (!lines.length) return {};
  const first = !isSectionHeading(lines[0]) ? lines[0] : undefined;
  const second = lines[1] || "";
  const secondLooksLikeCompany =
    Boolean(second) &&
    !isSectionHeading(second) &&
    !LOCATION_OR_EMPLOYMENT.test(second) &&
    second.length < 80 &&
    !/^(summary|requirements|qualifications|responsibilities|benefits)\b/i.test(second);
  if (first && secondLooksLikeCompany && !ROLE_HINT.test(first) && ROLE_HINT.test(second)) {
    return { title: second, company: first };
  }
  return {
    title: first,
    company: secondLooksLikeCompany ? second : undefined,
  };
}

export function firstJobHeading(doc: Document): string {
  for (const el of Array.from(doc.querySelectorAll("h1, h2, h3"))) {
    const text = (el.textContent || "").replace(/\s+/g, " ").trim();
    if (text && !isSectionHeading(text) && text.length <= 140) return text;
  }
  return "";
}

export function firstReliableCompany(candidates: Array<string | null | undefined>, url?: URL): string {
  for (const candidate of candidates) {
    const value = (candidate || "").replace(/\s+/g, " ").trim();
    if (value && !isUnreliableCompanyName(value, url)) return value;
  }
  return "";
}

const ABOUT_COMPANY_SKIP = new Set([
  "us",
  "the role",
  "the company",
  "the team",
  "this role",
  "this job",
  "the position",
]);

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function companyBareName(name: string): string {
  return name.replace(/,?\s+(?:Inc\.?|LLC|Ltd\.?|Corp\.?|Corporation|Company|Co\.?)$/i, "").trim();
}

export function companyMentionedIn(name: string, text: string): boolean {
  const bare = companyBareName(name || "");
  if (!bare) return false;
  return new RegExp(`\\b${escapeRegExp(bare)}\\b`, "i").test(text || "");
}

const OPENING_COMPANY_SKIP = /^(we|our|the|this|you|your|all|client|applicants?|candidates?|employees?)\b/i;
const LEGAL_COMPANY_SUFFIX = /\b(?:Inc\.?|LLC|Ltd\.?|Corp\.?|Corporation|Company|Co\.?)$/i;

function companyFromOpeningStatement(text: string): string {
  const lines = (text || "")
    .split("\n")
    .map((line) => line.replace(/\s+/g, " ").trim())
    .filter(Boolean)
    .slice(0, 6);
  for (const line of lines) {
    const match = line.match(/^(.{2,90}?)\s+(?:is|are)\b/i);
    if (!match) continue;
    const candidate = match[1].replace(/\s+\([^)]*\)\s*$/, "").replace(/[,\s]+$/, "").trim();
    if (!candidate || candidate.length > 70 || !/^[A-Z0-9]/.test(candidate)) continue;
    if (
      OPENING_COMPANY_SKIP.test(candidate) ||
      ROLE_HINT.test(candidate) ||
      isSectionHeading(candidate) ||
      /^(summary|requirements|qualifications|responsibilities|benefits|overview)$/i.test(candidate) ||
      isUnreliableCompanyName(candidate)
    ) {
      continue;
    }
    const mentions = (text.match(new RegExp(`\\b${escapeRegExp(companyBareName(candidate))}\\b`, "gi")) || []).length;
    const hiringLine = /\b(?:is|are)\s+(?:a|an|the|looking|seeking|hiring|currently)\b/i.test(line);
    if (LEGAL_COMPANY_SUFFIX.test(candidate) || mentions >= 2 || hiringLine) return candidate;
  }
  return "";
}

export function companyFromDescription(text: string): string {
  const lines = (text || "")
    .split("\n")
    .map((line) => line.replace(/\s+/g, " ").trim())
    .filter(Boolean);
  for (const line of lines) {
    const match = line.match(/^about\s+(.{2,60})$/i);
    if (!match) continue;
    const candidate = match[1].replace(/[:.]+$/, "").trim();
    if (!candidate || ABOUT_COMPANY_SKIP.has(candidate.toLowerCase())) continue;
    if (ROLE_HINT.test(candidate) || isUnreliableCompanyName(candidate)) continue;
    const mentions = (text.match(new RegExp(`\\b${escapeRegExp(candidate)}\\b`, "gi")) || []).length;
    if (mentions >= 2 || new RegExp(`\\b${escapeRegExp(candidate)}\\s+is\\b`, "i").test(text)) {
      return candidate;
    }
  }
  return companyFromOpeningStatement(text);
}

export function preferDescriptionCompany(current: string, stated: string, description: string): string {
  if (!stated || isUnreliableCompanyName(stated)) return current;
  if (!current || current === "Unknown Company" || isUnreliableCompanyName(current)) return stated;
  if (!companyMentionedIn(current, description) && companyMentionedIn(stated, description)) return stated;
  if (stated.length > current.length + 3 && companyMentionedIn(stated, description)) return stated;
  return current;
}

export function companyFromPageBrand(doc: Document): string {
  const images = Array.from(
    doc.querySelectorAll<HTMLImageElement>(
      "#imgLogo, img.header-logo, img[alt*='logo' i], header img, .logo img, [class*='logo'] img"
    )
  );
  for (const img of images) {
    const label = (img.getAttribute("alt") || img.getAttribute("title") || "").replace(/\s+/g, " ").trim();
    if (label && !isUnreliableCompanyName(label) && !/logo$/i.test(label)) return label.replace(/\s+logo$/i, "").trim();
  }
  return firstReliableCompany([
    firstText(doc, ["#LayoutLogoName", '[itemprop="hiringOrganization"]', ".company-name", ".company-title"]),
  ]);
}

export function companyFromWebsite(rawUrl: string): string {
  try {
    const host = new URL(rawUrl).hostname.replace(/^www\./i, "").toLowerCase();
    if (!host || isAtsHost(host) || /cookielaw|onetrust|adp\.com$/i.test(host)) return "";
    const label = host.split(".").filter(Boolean)[0] || "";
    if (!label || ATS_OR_GENERIC_COMPANY_TOKENS.has(normalizeCompanyToken(label))) return "";
    return humanizeCompanySlug(label);
  } catch {
    return "";
  }
}

const LOGO_FILE_SKIP = new Set([
  "logo",
  "wordmark",
  "company",
  "header",
  "light",
  "dark",
  "on",
  "brand",
  "img",
  "image",
  "rgb",
  "rgba",
  "cmyk",
  "cmy",
  "bw",
  "color",
  "colour",
  "full",
  "horizontal",
  "vertical",
  "stacked",
  "primary",
  "secondary",
  "positive",
  "negative",
  "transparent",
  "white",
  "black",
  "png",
  "svg",
  "jpg",
  "jpeg",
  "webp",
  "web",
  "retina",
  "icon",
  "mark",
  "lockup",
]);

function formatBrandToken(token: string): string {
  if (token.length <= 4 && token === token.toUpperCase()) return token;
  return token.charAt(0).toUpperCase() + token.slice(1).toLowerCase();
}

export function companyFromAssetName(name: string): string {
  const stem = (name || "").replace(/\.[a-z0-9]+$/i, "");
  const kept = stem
    .split(/[^A-Za-z0-9]+/)
    .filter((part) => part && part.length > 1 && !/^\d+$/.test(part) && !LOGO_FILE_SKIP.has(part.toLowerCase()));
  if (!kept.length) return "";
  if (kept.length === 1) return humanizeCompanySlug(kept[0]);
  const hyphenated = new RegExp(kept.map((part) => escapeRegExp(part)).join("[-_]"), "i").test(stem);
  return kept.map(formatBrandToken).join(hyphenated ? "-" : " ");
}

function companyFromWelcomeText(text: string): string {
  const match = (text || "").match(/\bjoin\s+([A-Z0-9][\w.&'’-]*(?:\s+[A-Z0-9][\w.&'’-]*){0,4})/);
  const candidate = (match?.[1] || "").replace(/[?.!,]+$/, "").trim();
  if (!candidate || /^(our|the|us|we)\b/i.test(candidate) || isUnreliableCompanyName(candidate)) return "";
  return candidate;
}

export function companyFromCareerCenterBranding(payload: unknown): string {
  const links = Array.isArray((payload as { contentLinks?: unknown[] } | null)?.contentLinks)
    ? ((payload as { contentLinks: Array<Record<string, any>> }).contentLinks)
    : [];
  let brandSite = "";
  let logoSite = "";
  let logoCompany = "";
  let welcomeCompany = "";
  for (const item of links) {
    const kind = item?.linkTypeCode?.codeValue;
    if (kind === "LINKS-BRND") {
      for (const link of item?.contentBody?.links || []) {
        const title = String(link?.title || "").replace(/\s+/g, " ").trim();
        const about = title.match(/^about\s+(.+)$/i);
        if (about?.[1] && !isUnreliableCompanyName(about[1])) return about[1].trim();
        const href = decodeURIComponent(String(link?.href || ""));
        brandSite = brandSite || companyFromWebsite(href);
      }
    }
    if (kind === "WELCOME-TXT") {
      welcomeCompany = welcomeCompany || companyFromWelcomeText(String(item?.linkTypeCode?.longName || ""));
    }
    if (kind === "IMG_LOGO") {
      const fromFile = companyFromAssetName(String(item?.linkTypeCode?.shortName || ""));
      if (fromFile && !isUnreliableCompanyName(fromFile)) logoCompany = logoCompany || fromFile;
      for (const link of item?.contentBody?.links || []) {
        const href = decodeURIComponent(String(link?.href || ""));
        logoSite = logoSite || companyFromWebsite(href);
      }
    }
  }
  return firstReliableCompany([welcomeCompany, logoCompany, logoSite, brandSite]);
}

export async function fetchAdpEmployerName(url: URL): Promise<string> {
  if (!isAtsHost(url.hostname) || !/(^|\.)adp\.com$/i.test(url.hostname)) return "";
  const cid = url.searchParams.get("cid");
  if (!cid || !/^[0-9a-f-]{36}$/i.test(cid) || typeof fetch !== "function") return "";
  const endpoint = new URL(
    "/mascsr/default/careercenter/public/events/staffing/v1/content-links/career-center",
    url.origin
  );
  endpoint.searchParams.set("cid", cid);
  const ccId = url.searchParams.get("ccId");
  if (ccId) endpoint.searchParams.set("ccId", ccId);
  endpoint.searchParams.set("lang", url.searchParams.get("lang") || "en_US");
  const controller = typeof AbortController === "function" ? new AbortController() : null;
  const timer = controller ? setTimeout(() => controller.abort(), 2500) : null;
  try {
    const response = await fetch(endpoint.toString(), controller ? { signal: controller.signal } : undefined);
    if (!response.ok) return "";
    return companyFromCareerCenterBranding(await response.json());
  } catch {
    return "";
  } finally {
    if (timer) clearTimeout(timer);
  }
}

export function firstText(doc: Document, selectors: string[]): string {
  for (const sel of selectors) {
    const el = doc.querySelector(sel);
    const txt = (el?.textContent || "").replace(/\s+/g, " ").trim();
    if (txt) return txt;
  }
  return "";
}

const MONEY_AMOUNT = String.raw`(?:CA|C|AU|A|US|NZ)?\$\s?\d{1,3}(?:,\d{3})+(?:\.\d{2})?|(?:CA|C|AU|A|US|NZ)?\$\s?\d+(?:\.\d+)?\s*[kK]`;
const SALARY_RANGE = new RegExp(
  `(?:${MONEY_AMOUNT})(?:\\s*(?:[-–—−]|to)\\s*(?:${MONEY_AMOUNT}))?(?:\\s*(?:USD|CAD|EUR|GBP))?`,
  "i"
);
const SALARY_RANGE_ONLY = new RegExp(
  `(?:${MONEY_AMOUNT})\\s*(?:[-–—−]|to)\\s*(?:${MONEY_AMOUNT})(?:\\s*(?:USD|CAD|EUR|GBP))?`,
  "i"
);

export function inferWorkMode(text: string): string | null {
  const value = text || "";
  if (/\bhybrid\b/i.test(value)) return "hybrid";
  if ((/\b(?:fully\s+)?remote\b|\btelecommute\b|\bwork from home\b|\bwfh\b/i.test(value) && !/\bnot remote\b/i.test(value))) {
    return "remote";
  }
  if (/\bon-?site\b|\bin[- ]office\b/i.test(value)) return "onsite";
  return null;
}

export function inferSalary(text: string): string | null {
  const value = text || "";
  const labeled = value.match(
    new RegExp(
      `(?:annual base salary(?: range)?|base salary(?: range)?|pay(?: range)?|salary(?: range)?|compensation)[\\s\\S]{0,140}?(${SALARY_RANGE.source})`,
      "i"
    )
  );
  if (labeled?.[1]) return labeled[1].replace(/\s+/g, " ").trim();
  const ranged = value.match(SALARY_RANGE_ONLY);
  if (ranged) return ranged[0].replace(/\s+/g, " ").trim();
  const single = value.match(new RegExp(MONEY_AMOUNT, "i"));
  return single ? single[0].replace(/\s+/g, " ").trim() : null;
}

function stripWorkplaceNoise(value: string): string {
  return value
    .replace(/\s*(?:job\s*)?id#?:?\s*[A-Z0-9._-]+\s*$/i, "")
    .replace(/\s+/g, " ")
    .trim();
}

const ROLE_LOCATION_NOISE =
  /\b(engineer|developer|manager|director|analyst|scientist|designer|architect|specialist|intern|lead|officer|consultant|finance|office of)\b/i;

function looksLikeWorkplaceLine(value: string): boolean {
  const text = value.trim();
  if (!text || text.length > 90) return false;
  if (inferWorkMode(text)) return true;
  if (/^(?:location|work location|office)\s*[:\-]/i.test(text)) return true;
  if (/^[A-Za-z .'-]+,\s*[A-Z]{2}(?:\s*,\s*(?:USA|US|United States))?$/.test(text)) return true;
  return /^(?:USA|US|United States|Canada|UK|United Kingdom)$/i.test(text);
}

function workplaceSnippet(value: string): string | null {
  const match = value.match(
    /\b((?:fully\s+)?(?:remote|hybrid|on-?site|onsite)(?:\s*[-–—•|,]\s*|\s*\()?[A-Za-z0-9 .,'()]{0,40})/i
  );
  return match?.[1]?.trim() || null;
}

export function parseWorkplaceLocation(raw: string | null | undefined): {
  work_mode: string | null;
  location: string | null;
} {
  const text = stripWorkplaceNoise(raw || "");
  if (!text) return { work_mode: null, location: null };
  const work_mode = inferWorkMode(text);
  let location = text
    .replace(/\bfully\s+/gi, "")
    .replace(/\b(?:remote|hybrid|on-?site|onsite|in[- ]office|telecommute|work from home|wfh)\b/gi, " ")
    .replace(/[()]/g, " ")
    .replace(/\b(?:full[- ]?time|part[- ]?time|contract|internship)\b/gi, " ")
    .replace(/\s*[-–—•|,/]\s*/g, ", ")
    .replace(/^[,\s]+|[,\s]+$/g, "")
    .replace(/\s+/g, " ")
    .trim();
  const country = location.match(/\b(USA|US|United States|Canada|United Kingdom|UK)\b/i);
  const city = location.match(/\b([A-Za-z .'-]+,\s*[A-Z]{2})\b/);
  if (city?.[1] || country?.[1]) {
    location = city?.[1] || country?.[1] || location;
  } else if (location && (location.length > 60 || ROLE_LOCATION_NOISE.test(location))) {
    location = "";
  }
  if (!location && !work_mode && text.length <= 60 && !ROLE_LOCATION_NOISE.test(text)) {
    location = text;
  }
  if (/^(?:usa|us)$/i.test(location)) location = location.toUpperCase();
  return { work_mode, location: location || null };
}

export function resolveWorkEnvironment(
  ...sources: Array<string | null | undefined>
): { work_mode: string | null; location: string | null } {
  let work_mode: string | null = null;
  let location: string | null = null;

  for (const source of sources) {
    if (!source) continue;
    const chunks = [
      source,
      workplaceSnippet(source),
      ...source.split(/\n|[|]/),
    ]
      .map((item) => (item || "").trim())
      .filter(Boolean);
    for (const chunk of chunks) {
      if (!looksLikeWorkplaceLine(chunk) && !workplaceSnippet(chunk)) continue;
      const parsed = parseWorkplaceLocation(looksLikeWorkplaceLine(chunk) ? chunk : workplaceSnippet(chunk));
      if (!work_mode && parsed.work_mode) work_mode = parsed.work_mode;
      if (
        !location &&
        parsed.location &&
        (parsed.work_mode ||
          /,\s*[A-Z]{2}\b/.test(parsed.location) ||
          /\b(?:USA|United States|Canada|UK|United Kingdom)\b/i.test(parsed.location))
      ) {
        location = parsed.location;
      }
    }
    if (work_mode && location) break;
  }

  if (!work_mode) {
    for (const source of sources) {
      const snippet = workplaceSnippet(source || "");
      const mode = inferWorkMode(snippet || "");
      if (mode) {
        work_mode = mode;
        break;
      }
    }
  }

  return { work_mode, location };
}

export function inferEmploymentType(text: string): string | null {
  const low = text.toLowerCase();
  if (/full[- ]?time/.test(low)) return "FULL_TIME";
  if (/part[- ]?time/.test(low)) return "PART_TIME";
  if (/\bcontract\b|\bcontractor\b/.test(low)) return "CONTRACT";
  if (/\bintern\b|\binternship\b/.test(low)) return "INTERN";
  return null;
}

function isJobPostingType(typeValue: unknown): boolean {
  const values = Array.isArray(typeValue) ? typeValue : [typeValue];
  return values.some((value) => String(value || "").replace(/^https?:\/\/schema\.org\//i, "") === "JobPosting");
}

function flattenJsonLdCandidates(parsed: unknown): unknown[] {
  if (Array.isArray(parsed)) return parsed.flatMap((item) => flattenJsonLdCandidates(item));
  if (parsed && typeof parsed === "object" && Array.isArray((parsed as { "@graph"?: unknown[] })["@graph"])) {
    return flattenJsonLdCandidates((parsed as { "@graph": unknown[] })["@graph"]);
  }
  return parsed ? [parsed] : [];
}

export function extractJsonLdJobPosting(doc: Document): Partial<ExtractedJobPayload> | null {
  const scripts = Array.from(doc.querySelectorAll('script[type="application/ld+json"]'));
  for (const script of scripts) {
    try {
      const parsed = JSON.parse(script.textContent || "");
      const candidates = flattenJsonLdCandidates(parsed);
      for (const rawItem of candidates) {
        const item = rawItem as Record<string, any>;
        if (item && typeof item === "object" && isJobPostingType(item["@type"])) {
          const descHtml = String(item.description || "");
          const div = doc.createElement("div");
          div.innerHTML = descHtml;
          const cleaned = extractCleanedElementText(div);
          const org = item.hiringOrganization;
          const company = typeof org === "string" ? org : String(org?.name || "");
          const loc = item.jobLocation;
          let location: string | null = null;
          if (loc?.address) {
            const parts = [loc.address.addressLocality, loc.address.addressRegion, loc.address.addressCountry].filter(
              Boolean
            );
            location = parts.join(", ") || null;
          }
          const salaryObj = item.baseSalary?.value;
          const salary =
            salaryObj?.minValue && salaryObj?.maxValue
              ? `$${Number(salaryObj.minValue).toLocaleString()} - $${Number(salaryObj.maxValue).toLocaleString()}`
              : salaryObj?.value
                ? `$${Number(salaryObj.value).toLocaleString()}`
                : inferSalary(cleaned);

          return {
            company_name: company || undefined,
            original_title: item.title ? String(item.title) : undefined,
            location,
            salary_range: salary,
            employment_type: Array.isArray(item.employmentType)
              ? String(item.employmentType[0])
              : item.employmentType
                ? String(item.employmentType)
                : inferEmploymentType(cleaned),
            work_mode: item.jobLocationType === "TELECOMMUTE" ? "remote" : inferWorkMode(cleaned),
            external_job_id: item.identifier?.value ? String(item.identifier.value) : null,
            raw_description: descHtml || cleaned,
            cleaned_description: cleaned,
            extraction_method: "json_ld",
            extraction_confidence: 0.96,
          };
        }
      }
    } catch {
      // Ignore malformed JSON-LD blocks
    }
  }
  return null;
}

export async function sha256Hex(input: string): Promise<string> {
  if (typeof crypto !== "undefined" && crypto.subtle) {
    const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(input));
    return Array.from(new Uint8Array(buf))
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");
  }
  // Deterministic fallback hash for environments without subtle crypto
  let h = 2166136261;
  for (let i = 0; i < input.length; i++) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0).toString(16).padStart(8, "0");
}
