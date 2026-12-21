import type { ExtractedJobPayload } from "@resumepilot/shared-types";
import type { JobExtractionAdapter } from "./types";
import {
  companyFromDescription,
  companyFromPageBrand,
  extractCleanedElementText,
  extractEmbeddedPageData,
  findJobDescriptionElement,
  firstJobHeading,
  firstReliableCompany,
  firstText,
  inferEmploymentType,
  inferSalary,
  inferWorkMode,
  isSectionHeading,
  parseCompanyAndTitle,
  parseJobHeaderFromDescription,
  readMetaContent,
  refineJobDescriptionText,
  sliceJobDescriptionSection,
} from "./utils";

export const LinkedInAdapter: JobExtractionAdapter = {
  id: "linkedin_adapter",
  platform: "linkedin",
  matches: (url) => /(?:^|\.)linkedin\.com$/i.test(url.hostname) && url.pathname.includes("/jobs"),
  resumeInputSelectors: [
    'input[type="file"][id*="jobs-document-upload"]',
    'input[type="file"][name*="file"]',
  ],
  extract(url, doc) {
    const title = firstText(doc, [
      ".job-details-jobs-unified-top-card__job-title h1",
      ".job-details-jobs-unified-top-card__job-title",
      ".jobs-unified-top-card__job-title",
      "h1",
    ]);
    const company = firstText(doc, [
      ".job-details-jobs-unified-top-card__company-name a",
      ".job-details-jobs-unified-top-card__company-name",
      ".jobs-unified-top-card__company-name",
    ]);
    const location = firstText(doc, [
      ".job-details-jobs-unified-top-card__primary-description-container",
      ".jobs-unified-top-card__bullet",
    ]);
    const descEl =
      doc.querySelector(".jobs-description__content") ||
      doc.querySelector(".jobs-box__html-content") ||
      doc.querySelector("#job-details");
    const cleaned = extractCleanedElementText(descEl);
    const idMatch = url.searchParams.get("currentJobId") || url.pathname.match(/\/view\/(\d+)/)?.[1] || null;
    return {
      company_name: company || undefined,
      original_title: title || undefined,
      location: location || null,
      external_job_id: idMatch,
      raw_description: descEl?.innerHTML || cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(`${location} ${cleaned}`),
      extraction_method: "site_adapter_linkedin",
      extraction_confidence: cleaned.length > 100 ? 0.92 : 0.65,
    };
  },
};

export const GreenhouseAdapter: JobExtractionAdapter = {
  id: "greenhouse_adapter",
  platform: "greenhouse",
  matches: (url) => /greenhouse\.io$/i.test(url.hostname),
  resumeInputSelectors: [
    'input#resume[type="file"]',
    'input[type="file"][name*="resume"]',
    'input[type="file"][id*="resume"]',
  ],
  extract(url, doc) {
    const title = firstText(doc, ["h1.app-title", ".job__title h1", "h1"]);
    const company = firstReliableCompany(
      [firstText(doc, [".company-name", ".job__company"]), readMetaContent(doc, ['meta[property="og:site_name"]'])],
      url
    );
    const location = firstText(doc, [".location", ".job__location"]);
    const descEl =
      doc.querySelector("#content") ||
      doc.querySelector(".job__description") ||
      doc.querySelector("main");
    const cleaned = extractCleanedElementText(descEl);
    const jobId = url.pathname.match(/\/jobs\/(\d+)/)?.[1] || url.searchParams.get("gh_jid") || null;
    return {
      company_name: company.replace(/^at\s+/i, "").trim() || undefined,
      original_title: title || undefined,
      location: location || null,
      external_job_id: jobId,
      raw_description: descEl?.innerHTML || cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(`${location} ${cleaned}`),
      extraction_method: "site_adapter_greenhouse",
      extraction_confidence: cleaned.length > 100 ? 0.94 : 0.65,
    };
  },
};

export const LeverAdapter: JobExtractionAdapter = {
  id: "lever_adapter",
  platform: "lever",
  matches: (url) => /lever\.co$/i.test(url.hostname),
  resumeInputSelectors: ['input[type="file"][name="resume"]', 'input.application-file-input[type="file"]'],
  extract(url, doc) {
    const title = firstText(doc, [".posting-headline h2", "h1", "h2"]);
    const segments = url.pathname.split("/").filter(Boolean);
    const company = firstReliableCompany(
      [readMetaContent(doc, ['meta[property="og:site_name"]']), firstText(doc, [".main-header-logo img", ".posting-headline .company"])],
      url
    );
    const location = firstText(doc, [".posting-categories .location", ".sort-by-time"]);
    const sections = Array.from(doc.querySelectorAll(".section-wrapper .section"));
    const cleaned = sections.length
      ? sections.map((s) => extractCleanedElementText(s)).join("\n\n")
      : extractCleanedElementText(doc.querySelector(".content") || doc.querySelector("main"));
    return {
      company_name: company || undefined,
      original_title: title || undefined,
      location: location || null,
      external_job_id: segments[1] || null,
      raw_description: cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(`${location} ${cleaned}`),
      extraction_method: "site_adapter_lever",
      extraction_confidence: cleaned.length > 100 ? 0.93 : 0.65,
    };
  },
};

export const AshbyAdapter: JobExtractionAdapter = {
  id: "ashby_adapter",
  platform: "ashby",
  matches: (url) => /ashbyhq\.com$/i.test(url.hostname),
  resumeInputSelectors: ['input[type="file"][id*="resume"]', 'input[type="file"][name*="resume"]'],
  extract(url, doc) {
    const title = firstText(doc, ['h1[class*="ashby-job-posting"]', "h1"]);
    const segments = url.pathname.split("/").filter(Boolean);
    const company = firstReliableCompany(
      [readMetaContent(doc, ['meta[property="og:site_name"]']), firstText(doc, ['[class*="company-name"]'])],
      url
    );
    const descEl =
      doc.querySelector('[class*="ashby-job-posting-brief-description"]') ||
      doc.querySelector('[class*="ashby-job-posting"]') ||
      doc.querySelector("main");
    const cleaned = extractCleanedElementText(descEl);
    return {
      company_name: company || undefined,
      original_title: title || undefined,
      external_job_id: segments[1] || null,
      raw_description: descEl?.innerHTML || cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(cleaned),
      extraction_method: "site_adapter_ashby",
      extraction_confidence: cleaned.length > 100 ? 0.91 : 0.65,
    };
  },
};

export const WorkdayAdapter: JobExtractionAdapter = {
  id: "workday_adapter",
  platform: "workday",
  matches: (url) => /myworkdayjobs\.com$|workday\.com$/i.test(url.hostname),
  resumeInputSelectors: ['input[data-automation-id="file-upload-input-ref"]', 'input[type="file"]'],
  extract(url, doc) {
    const title = firstText(doc, ['[data-automation-id="jobPostingHeader"]', "h2", "h1"]);
    const company = firstReliableCompany(
      [
        firstText(doc, ['[data-automation-id="jobPostingCompany"]', '[data-automation-id="company"]']),
        readMetaContent(doc, ['meta[property="og:site_name"]']),
      ],
      url
    );
    const location = firstText(doc, ['[data-automation-id="locations"]']);
    const descEl = doc.querySelector('[data-automation-id="jobPostingDescription"]') || doc.querySelector("main");
    const cleaned = extractCleanedElementText(descEl);
    const jobId = firstText(doc, ['[data-automation-id="requisitionId"]']) || url.pathname.split("/").pop() || null;
    return {
      company_name: company || undefined,
      original_title: title || undefined,
      location: location || null,
      external_job_id: jobId,
      raw_description: descEl?.innerHTML || cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(`${location} ${cleaned}`),
      extraction_method: "site_adapter_workday",
      extraction_confidence: cleaned.length > 100 ? 0.9 : 0.65,
    };
  },
};

export const SmartRecruitersAdapter: JobExtractionAdapter = {
  id: "smartrecruiters_adapter",
  platform: "smartrecruiters",
  matches: (url) => /smartrecruiters\.com$/i.test(url.hostname),
  resumeInputSelectors: ['input[type="file"][id*="resume"]', 'input[type="file"][name*="resume"]'],
  extract(url, doc) {
    const title = firstText(doc, ["h1.job-title", "h1"]);
    const company = firstReliableCompany(
      [
        firstText(doc, [".company-title", '[itemprop="hiringOrganization"]', ".header-logo"]),
        readMetaContent(doc, ['meta[property="og:site_name"]']),
      ],
      url
    );
    const location = firstText(doc, [".job-location", '[itemprop="jobLocation"]']);
    const descEl = doc.querySelector(".job-sections") || doc.querySelector('[itemprop="description"]') || doc.querySelector("main");
    const cleaned = extractCleanedElementText(descEl);
    return {
      company_name: company || undefined,
      original_title: title || undefined,
      location: location || null,
      external_job_id: url.pathname.split("/").filter(Boolean)[1] || null,
      raw_description: descEl?.innerHTML || cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(`${location} ${cleaned}`),
      extraction_method: "site_adapter_smartrecruiters",
      extraction_confidence: cleaned.length > 100 ? 0.9 : 0.65,
    };
  },
};

export const IndeedAdapter: JobExtractionAdapter = {
  id: "indeed_adapter",
  platform: "indeed",
  matches: (url) => /(?:^|\.)indeed\.com$/i.test(url.hostname),
  extract(url, doc) {
    const title = firstText(doc, ['[data-testid="jobsearch-JobInfoHeader-title"]', "h1.jobsearch-JobInfoHeader-title", "h1"]);
    const company = firstText(doc, ['[data-testid="inlineHeader-companyName"]', '[data-company-name="true"]']);
    const location = firstText(doc, ['[data-testid="inlineHeader-companyLocation"]']);
    const descEl = doc.querySelector("#jobDescriptionText") || doc.querySelector("main");
    const cleaned = extractCleanedElementText(descEl);
    return {
      company_name: company || undefined,
      original_title: title || undefined,
      location: location || null,
      external_job_id: url.searchParams.get("jk") || url.searchParams.get("vjk") || null,
      raw_description: descEl?.innerHTML || cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(`${location} ${cleaned}`),
      extraction_method: "site_adapter_indeed",
      extraction_confidence: cleaned.length > 100 ? 0.91 : 0.65,
    };
  },
};

export const IcimsAdapter: JobExtractionAdapter = {
  id: "icims_adapter",
  platform: "icims",
  matches: (url) => /icims\.com$/i.test(url.hostname),
  extract(url, doc) {
    let targetDoc = doc;
    const iframe = doc.querySelector<HTMLIFrameElement>("#icims_content_iframe");
    try {
      if (iframe?.contentDocument) targetDoc = iframe.contentDocument;
    } catch {
      // Cross-origin frame
    }
    const title = firstText(targetDoc, [".iCIMS_Header h1", "h1"]);
    const company = firstReliableCompany(
      [
        firstText(targetDoc, [".iCIMS_CompanyName", ".iCIMS_Logo img", '[itemprop="hiringOrganization"]']),
        targetDoc.querySelector(".iCIMS_Logo img")?.getAttribute("alt") || "",
      ],
      url
    );
    const descEl = targetDoc.querySelector(".iCIMS_JobContent") || targetDoc.querySelector("main");
    const cleaned = extractCleanedElementText(descEl);
    return {
      company_name: company || undefined,
      original_title: title || undefined,
      external_job_id: url.pathname.match(/\/jobs\/(\d+)/)?.[1] || null,
      raw_description: descEl?.innerHTML || cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(cleaned),
      extraction_method: "site_adapter_icims",
      extraction_confidence: cleaned.length > 100 ? 0.88 : 0.6,
    };
  },
};

export const PaylocityAdapter: JobExtractionAdapter = {
  id: "paylocity_adapter",
  platform: "paylocity",
  matches: (url) => /paylocity\.com$/i.test(url.hostname),
  extract(url, doc) {
    const pageData = extractEmbeddedPageData(doc);
    const parsedTitle = parseCompanyAndTitle(readMetaContent(doc, ['meta[property="og:title"]']) || doc.title);
    const title =
      firstText(doc, [".job-preview-title span", ".job-preview-title", ".breadcrumb-title"]) ||
      String(pageData?.jobTitle || "") ||
      parsedTitle.title ||
      "";
    const company = firstReliableCompany(
      [
        firstText(doc, ["#LayoutLogoName", ".branding-company-name"]),
        String(pageData?.moduleName || ""),
        parsedTitle.company,
      ],
      url
    );
    const location = firstText(doc, [".preview-location"]);
    const descEl = doc.querySelector(".job-preview-details") || doc.querySelector(".job-preview") || doc.querySelector('[role="main"]');
    const cleaned = extractCleanedElementText(descEl);
    const jobId = url.pathname.match(/\/Details\/(\d+)/i)?.[1] || null;
    return {
      company_name: company || undefined,
      original_title: title || undefined,
      location: location || null,
      external_job_id: jobId,
      raw_description: descEl?.innerHTML || cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(`${location} ${cleaned}`),
      extraction_method: "site_adapter_paylocity",
      extraction_confidence: cleaned.length > 100 ? 0.93 : 0.65,
    };
  },
};

export const GenericCareerAdapter: JobExtractionAdapter = {
  id: "generic_career_adapter",
  platform: "generic",
  matches: () => true,
  extract(url, doc) {
    const pageData = extractEmbeddedPageData(doc);
    const ogSite = readMetaContent(doc, ['meta[property="og:site_name"]']);
    const ogTitle = readMetaContent(doc, ['meta[property="og:title"]']);
    const parsedTitle = parseCompanyAndTitle(ogTitle || doc.title);
    const headingTitle = firstText(doc, [
      ".job-preview-title span",
      ".job-preview-title",
      '[data-automation-id="jobPostingHeader"]',
      "main h1",
      "article h1",
      "h1",
    ]);
    const visibleTitle = headingTitle && !isSectionHeading(headingTitle) ? headingTitle : firstJobHeading(doc);
    const found = findJobDescriptionElement(doc);
    const descEl = found.element;
    const cleaned = refineJobDescriptionText(extractCleanedElementText(descEl));
    const title = visibleTitle || String(pageData?.jobTitle || "") || parsedTitle.title || "Job Posting";
    const company = firstReliableCompany(
      [
        firstText(doc, ["#LayoutLogoName", '[itemprop="hiringOrganization"]', ".company-name"]),
        String(pageData?.moduleName || ""),
        ogSite,
        parsedTitle.company,
      ],
      url
    );
    const location = firstText(doc, [
      ".preview-location",
      '[data-automation-id="locations"]',
      ".job-location",
      ".job__location",
      ".location",
      '[itemprop="jobLocation"]',
      '[data-testid="inlineHeader-companyLocation"]',
    ]);
    const result: Partial<ExtractedJobPayload> = {
      company_name: company || undefined,
      original_title: title,
      location: location || null,
      raw_description: cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(`${location} ${cleaned}`),
      extraction_method: found.dedicated ? "job_description_element" : "semantic_generic",
      extraction_confidence: cleaned.length > 150 ? (found.dedicated ? 0.9 : 0.72) : 0.45,
    };
    return result;
  },
};

export const JobDivaAdapter: JobExtractionAdapter = {
  id: "jobdiva_adapter",
  platform: "jobdiva",
  matches: (url) => /jobdiva\.com$/i.test(url.hostname),
  extract(url, doc) {
    const pageText = extractCleanedElementText(doc.body);
    const sliced = sliceJobDescriptionSection(pageText);
    const header = parseJobHeaderFromDescription(sliced);
    const title = header.title || firstJobHeading(doc);
    const company = firstReliableCompany([header.company], url);
    const cleaned = sliced || pageText;
    const jobId = url.hash.match(/\/jobs\/(\d+)/i)?.[1] || url.searchParams.get("jobid") || null;
    return {
      company_name: company || undefined,
      original_title: title || undefined,
      location: sliced.split("\n").map((line) => line.trim()).find((line) => /\bremote\b|\bunited states\b/i.test(line)) || null,
      external_job_id: jobId,
      raw_description: cleaned,
      cleaned_description: cleaned,
      salary_range: inferSalary(cleaned),
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(cleaned),
      extraction_method: "site_adapter_jobdiva",
      extraction_confidence: cleaned.length > 150 ? 0.9 : 0.55,
    };
  },
};

export const AdpAdapter: JobExtractionAdapter = {
  id: "adp_adapter",
  platform: "adp",
  matches: (url) => /(^|\.)adp\.com$/i.test(url.hostname),
  extract(url, doc) {
    const title = firstText(doc, [".job-description-title", "h2", "h1"]);
    const descEl =
      doc.querySelector(".job-description-data") ||
      doc.querySelector(".job-description-content") ||
      doc.querySelector(".job-description-container");
    const cleaned = refineJobDescriptionText(extractCleanedElementText(descEl));
    const location = firstText(doc, [".job-description-location", ".job-description-location-item"]);
    const salary = firstText(doc, [".job-description-salary", ".job-description-salary-details"]);
    const company = firstReliableCompany(
      [companyFromPageBrand(doc), companyFromDescription(cleaned), companyFromDescription(extractCleanedElementText(descEl))],
      url
    );
    return {
      company_name: company || undefined,
      original_title: title || undefined,
      location: location || null,
      salary_range: inferSalary(salary) || inferSalary(cleaned),
      external_job_id: url.searchParams.get("jobId"),
      raw_description: descEl ? extractCleanedElementText(descEl) : cleaned,
      cleaned_description: cleaned,
      employment_type: inferEmploymentType(cleaned),
      work_mode: inferWorkMode(`${location} ${cleaned}`),
      extraction_method: "site_adapter_adp",
      extraction_confidence: cleaned.length > 150 ? 0.93 : 0.6,
    };
  },
};

export const ALL_JOB_ADAPTERS: JobExtractionAdapter[] = [
  LinkedInAdapter,
  GreenhouseAdapter,
  LeverAdapter,
  AshbyAdapter,
  WorkdayAdapter,
  SmartRecruitersAdapter,
  IndeedAdapter,
  IcimsAdapter,
  PaylocityAdapter,
  JobDivaAdapter,
  AdpAdapter,
  GenericCareerAdapter,
];
