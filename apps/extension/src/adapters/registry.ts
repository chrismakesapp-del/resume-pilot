import type { ExtractedJobPayload } from "@resumepilot/shared-types";
import { ALL_JOB_ADAPTERS, GenericCareerAdapter } from "./sites";
import type { JobExtractionAdapter } from "./types";
import {
  canonicalizeJobUrl,
  chooseJobDescription,
  companyFromDescription,
  companyFromHostname,
  companyFromPageBrand,
  extractEmbeddedPageData,
  extractJsonLdJobPosting,
  fetchAdpEmployerName,
  firstJobHeading,
  firstReliableCompany,
  firstText,
  inferSalary,
  isSectionHeading,
  isUnreliableCompanyName,
  looksLikePortalChrome,
  normalizeTitle,
  parseCompanyAndTitle,
  parseJobHeaderFromDescription,
  preferDescriptionCompany,
  readMetaContent,
  refineJobDescriptionText,
  resolveWorkEnvironment,
  sha256Hex,
  sliceJobDescriptionSection,
  stripCompanyFromTitle,
} from "./utils";

export function selectJobAdapter(url: URL, doc: Document): JobExtractionAdapter {
  for (const adapter of ALL_JOB_ADAPTERS) {
    if (adapter.matches(url, doc)) {
      return adapter;
    }
  }
  return GenericCareerAdapter;
}

/**
 * Multi-tier deterministic extraction pipeline:
 * 1. Inspect structured JobPosting JSON-LD
 * 2. Apply site-specific DOM adapter
 * 3. Merge semantic metadata & visible cleaned content
 * 4. Compute canonical URL & SHA-256 content hash
 */
export async function extractJobFromPage(
  doc: Document,
  rawUrl: string
): Promise<ExtractedJobPayload> {
  const url = new URL(rawUrl);
  const adapter = selectJobAdapter(url, doc);

  const jsonLd = extractJsonLdJobPosting(doc);
  const siteData = adapter.extract(url, doc);
  const pageData = extractEmbeddedPageData(doc);
  const parsedPageTitle = parseCompanyAndTitle(
    readMetaContent(doc, ['meta[property="og:title"]', 'meta[name="title"]']) || doc.title
  );
  const brandedCompany = await fetchAdpEmployerName(url);

  const companyName = (
    firstReliableCompany(
      [
        jsonLd?.company_name,
        brandedCompany,
        siteData.company_name,
        companyFromPageBrand(doc),
        firstText(doc, ["#LayoutLogoName", '[itemprop="hiringOrganization"]', ".company-name"]),
        String(pageData?.moduleName || ""),
        readMetaContent(doc, ['meta[property="og:site_name"]']),
        parsedPageTitle.company,
        companyFromHostname(url),
      ],
      url
    ) || "Unknown Company"
  ).trim();

  const candidateTitles = [
    jsonLd?.original_title,
    siteData.original_title,
    String(pageData?.jobTitle || ""),
    firstJobHeading(doc),
    parsedPageTitle.title,
    doc.title,
  ];
  const rawTitle = (
    candidateTitles.find((value) => {
      const text = (value || "").replace(/\s+/g, " ").trim();
      return Boolean(text) && !isSectionHeading(text) && text.toLowerCase() !== "candidate portal";
    }) || "Job Posting"
  ).trim();
  const originalTitle = stripCompanyFromTitle(rawTitle.replace(/^\s*\[[^\]]+\]\s*/, ""), companyName);

  const jsonLdDescription = jsonLd?.cleaned_description || "";
  const siteDescription = siteData.cleaned_description || "";
  const chosen = chooseJobDescription(jsonLdDescription, siteDescription, siteData.extraction_method);
  const preferSiteDescription = chosen.source === "site";

  let cleanedDescription = chosen.text || refineJobDescriptionText(siteDescription || jsonLdDescription);
  if (looksLikePortalChrome(cleanedDescription) && cleanedDescription.toLowerCase().includes("job description")) {
    cleanedDescription = refineJobDescriptionText(sliceJobDescriptionSection(cleanedDescription) || cleanedDescription);
  }
  const headerFromDescription = parseJobHeaderFromDescription(cleanedDescription);
  const descriptionCompany = companyFromDescription(cleanedDescription);
  const jsonLdCompany = (jsonLd?.company_name || "").trim();
  const resolvedCompany = preferDescriptionCompany(
    firstReliableCompany(
      [companyName, brandedCompany, headerFromDescription.company, descriptionCompany],
      url
    ) || companyName,
    jsonLdCompany && !isUnreliableCompanyName(jsonLdCompany, url) ? "" : descriptionCompany,
    cleanedDescription
  );
  const resolvedTitle = stripCompanyFromTitle(
    isSectionHeading(originalTitle) ||
      originalTitle.toLowerCase() === "candidate portal" ||
      originalTitle.toLowerCase() === resolvedCompany.toLowerCase()
      ? headerFromDescription.title || originalTitle
      : originalTitle,
    resolvedCompany
  );
  const normalizedTitle = normalizeTitle(resolvedTitle);

  const rawDescription =
    (preferSiteDescription ? siteData.raw_description : jsonLd?.raw_description) ||
    siteData.raw_description ||
    jsonLd?.raw_description ||
    cleanedDescription;

  const extractionMethod =
    chosen.source === "json_ld" && jsonLdDescription
      ? "json_ld"
      : siteData.extraction_method || "semantic_generic";

  const extractionConfidence =
    extractionMethod === "json_ld"
      ? 0.96
      : siteData.extraction_confidence || (cleanedDescription.length > 150 ? 0.72 : 0.4);

  const canonicalUrl = canonicalizeJobUrl(rawUrl);
  const hashBlob = `${resolvedCompany.toLowerCase()}|${normalizedTitle.toLowerCase()}|${cleanedDescription.toLowerCase()}`;
  const contentHash = await sha256Hex(hashBlob);
  const headerLocation =
    jsonLd?.location ||
    siteData.location ||
    firstText(doc, [
      ".preview-location",
      '[data-automation-id="locations"]',
      ".job-location",
      ".job__location",
      ".location",
      '[itemprop="jobLocation"]',
      '[data-testid="inlineHeader-companyLocation"]',
    ]) ||
    null;
  const workEnvironment = resolveWorkEnvironment(
    headerLocation,
    readMetaContent(doc, ['meta[property="og:title"]', 'meta[name="title"]']) || doc.title,
    resolvedTitle,
    cleanedDescription,
    siteDescription,
    rawUrl
  );

  return {
    company_name: resolvedCompany,
    original_title: resolvedTitle,
    normalized_title: normalizedTitle,
    location: workEnvironment.location || headerLocation,
    salary_range:
      jsonLd?.salary_range ||
      siteData.salary_range ||
      inferSalary(cleanedDescription) ||
      inferSalary(siteDescription) ||
      inferSalary(jsonLdDescription) ||
      null,
    employment_type: jsonLd?.employment_type || siteData.employment_type || null,
    work_mode: workEnvironment.work_mode || jsonLd?.work_mode || siteData.work_mode || null,
    source_platform: adapter.platform,
    original_url: rawUrl,
    canonical_url: canonicalUrl,
    external_job_id: jsonLd?.external_job_id || siteData.external_job_id || null,
    raw_description: rawDescription,
    cleaned_description: cleanedDescription,
    extraction_method: extractionMethod,
    extraction_confidence: extractionConfidence,
    content_hash: contentHash,
  };
}
