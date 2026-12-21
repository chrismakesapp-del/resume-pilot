import type { ExtractedJobPayload } from "@resumepilot/shared-types";
import { normalizeTitle, parseCompanyAndTitle } from "../adapters/utils";

const ROLE_HINT =
  /\b(engineer|developer|manager|director|analyst|scientist|designer|architect|specialist|intern|internship|lead|officer|consultant|recruiter|coordinator|administrator|programmer|technician)\b/i;

function emptyJob(): ExtractedJobPayload {
  return {
    company_name: "",
    original_title: "",
    normalized_title: "",
    source_platform: "manual",
    raw_description: "",
    cleaned_description: "",
    extraction_method: "manual",
    extraction_confidence: 1,
  };
}

export function applySelectedJobText(
  current: ExtractedJobPayload | null,
  selectedText: string,
  extractedFromSelection?: Partial<ExtractedJobPayload> | null
): ExtractedJobPayload {
  const base = current || emptyJob();
  const text = (selectedText || "").replace(/\u00a0/g, " ").trim();
  if (!text) return base;

  const lines = text
    .split("\n")
    .map((line) => line.replace(/\s+/g, " ").trim())
    .filter(Boolean);
  const compact = lines.join(" ");
  const looksLikeJdExcerpt = lines.length > 2 || compact.length > 80 || /[.!?]/.test(compact);
  const shortSelection = !looksLikeJdExcerpt;

  if (shortSelection) {
    const parsed = parseCompanyAndTitle(compact);
    if (parsed.company && parsed.title) {
      return {
        ...base,
        company_name: parsed.company,
        original_title: parsed.title,
        normalized_title: normalizeTitle(parsed.title),
        extraction_method: "selected_text",
        extraction_confidence: 1,
      };
    }
    if (ROLE_HINT.test(compact) || (parsed.title && parsed.title === compact && ROLE_HINT.test(parsed.title))) {
      return {
        ...base,
        original_title: parsed.title || compact,
        normalized_title: normalizeTitle(parsed.title || compact),
        extraction_method: "selected_text",
        extraction_confidence: 1,
      };
    }
    return {
      ...base,
      company_name: compact,
      extraction_method: "selected_text",
      extraction_confidence: 1,
    };
  }

  const extracted = extractedFromSelection || {};
  const nextTitle = (extracted.original_title || "").trim();
  const nextCompany = (extracted.company_name || "").trim();
  const genericTitle =
    !nextTitle ||
    nextTitle.length > 90 ||
    nextTitle.toLowerCase() === "software engineer" ||
    nextTitle.toLowerCase() === "job posting";
  const unknownCompany = !nextCompany || nextCompany.toLowerCase() === "unknown company";
  const resolvedTitle = genericTitle ? base.original_title || nextTitle : nextTitle;
  const resolvedCompany = unknownCompany ? base.company_name : nextCompany;

  return {
    ...base,
    ...extracted,
    company_name: resolvedCompany,
    original_title: resolvedTitle,
    normalized_title: normalizeTitle(resolvedTitle),
    raw_description: extracted.raw_description || text,
    cleaned_description: extracted.cleaned_description || text,
    location: extracted.location || base.location || null,
    salary_range: extracted.salary_range || base.salary_range || null,
    work_mode: extracted.work_mode || base.work_mode || null,
    employment_type: extracted.employment_type || base.employment_type || null,
    extraction_method: "selected_text",
    extraction_confidence: 1,
  };
}
