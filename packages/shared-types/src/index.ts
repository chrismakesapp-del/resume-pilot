import { z } from "zod";

export const ApplicationStatusSchema = z.enum([
  "saved",
  "resume_generated",
  "resume_uploaded",
  "applied",
  "interview_scheduled",
  "interviewing",
  "offer_received",
  "rejected",
  "withdrawn",
  "archived",
]);

export type ApplicationStatus = z.infer<typeof ApplicationStatusSchema>;

export const APPLICATION_STATUS_LIST: ApplicationStatus[] = [
  "saved",
  "resume_generated",
  "resume_uploaded",
  "applied",
  "interview_scheduled",
  "interviewing",
  "offer_received",
  "rejected",
  "withdrawn",
  "archived",
];

export const ResumeIdentitySchema = z.object({
  full_name: z.string().min(1),
  email: z.string().nullable().optional(),
  phone: z.string().nullable().optional(),
  location: z.string().nullable().optional(),
  linkedin_url: z.string().nullable().optional(),
  github_url: z.string().nullable().optional(),
  portfolio_url: z.string().nullable().optional(),
});

export const SkillCategorySchema = z.object({
  category: z.string().min(1),
  skills: z.array(z.string()).default([]),
});

export const ResumeProjectSchema = z.object({
  name: z.string().min(1),
  description: z.string().nullable().optional(),
  technologies: z.array(z.string()).default([]),
  url: z.string().nullable().optional(),
  bullets: z.array(z.string()).default([]),
});

export const ExperienceEntrySchema = z.object({
  company: z.string().min(1),
  title: z.string().min(1),
  location: z.string().nullable().optional(),
  start_date: z.string().min(1),
  end_date: z.string().nullable().optional(),
  summary: z.string().nullable().optional(),
  bullets: z.array(z.string()).default([]),
  projects: z.array(ResumeProjectSchema).default([]),
});

export const EducationEntrySchema = z.object({
  institution: z.string().min(1),
  degree: z.string().min(1),
  field_of_study: z.string().nullable().optional(),
  location: z.string().nullable().optional(),
  graduation_date: z.string().nullable().optional(),
  details: z.string().nullable().optional(),
});

export const CertificationEntrySchema = z.object({
  name: z.string().min(1),
  issuer: z.string().nullable().optional(),
  date: z.string().nullable().optional(),
});

export const AdditionalSectionSchema = z.object({
  title: z.string().min(1),
  items: z.array(z.string()).default([]),
});

export const StructuredResumeSchema = z.object({
  identity: ResumeIdentitySchema,
  headline: z.string().nullable().optional(),
  summary: z.string().nullable().optional(),
  skill_categories: z.array(SkillCategorySchema).default([]),
  experience: z.array(ExperienceEntrySchema).default([]),
  projects: z.array(ResumeProjectSchema).default([]),
  education: z.array(EducationEntrySchema).default([]),
  certifications: z.array(CertificationEntrySchema).default([]),
  additional_sections: z.array(AdditionalSectionSchema).default([]),
});

export type StructuredResume = z.infer<typeof StructuredResumeSchema>;

export interface User {
  id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
  is_active: boolean;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
  default_account_id?: string | null;
}

export interface Account {
  id: string;
  name: string;
  slug: string;
  is_archived: boolean;
  retention_days: number;
  settings_json: Record<string, unknown>;
  role: string;
  created_at: string;
  updated_at: string;
}

export interface PrimaryResumeVersion {
  id: string;
  primary_resume_id: string;
  version_number: number;
  original_filename: string;
  parse_status: string;
  is_confirmed: boolean;
  content_sha256: string;
  structured_json: StructuredResume;
  raw_text?: string | null;
  created_at: string;
}

export interface PrimaryResume {
  id: string;
  account_id: string;
  profile_id: string;
  title: string;
  active_version_id?: string | null;
  is_active: boolean;
  active_version?: PrimaryResumeVersion | null;
  created_at: string;
  updated_at: string;
}

export interface VerifiedExperience {
  id: string;
  account_id: string;
  profile_id: string;
  category: string;
  title: string;
  organization?: string | null;
  date_range?: string | null;
  description: string;
  skills_json: string[];
  is_verified: boolean;
  created_at: string;
}

export interface Profile {
  id: string;
  account_id: string;
  label: string;
  full_name: string;
  email: string;
  phone?: string | null;
  location?: string | null;
  linkedin_url?: string | null;
  github_url?: string | null;
  portfolio_url?: string | null;
  headline?: string | null;
  summary?: string | null;
  technical_skills_json?: Array<{ category: string; skills: string[] } | string>;
  target_roles_json: string[];
  default_prompt_id?: string | null;
  default_template_id?: string | null;
  preferred_length: "2-page" | "3-page" | string;
  filename_pattern: string;
  is_default: boolean;
  is_archived: boolean;
  active_primary_resume?: PrimaryResume | null;
  verified_experiences: VerifiedExperience[];
  created_at: string;
  updated_at: string;
}

export interface ExtractedJobPayload {
  company_name: string;
  original_title: string;
  normalized_title: string;
  location?: string | null;
  salary_range?: string | null;
  employment_type?: string | null;
  work_mode?: string | null;
  source_platform: string;
  original_url?: string | null;
  canonical_url?: string | null;
  external_job_id?: string | null;
  raw_description: string;
  cleaned_description: string;
  extraction_method: string;
  extraction_confidence: number;
  content_hash?: string;
}

export interface JobPosting extends ExtractedJobPayload {
  id: string;
  account_id: string;
  latest_version_id?: string | null;
  is_duplicate?: boolean;
  existing_applications?: Array<{
    application_id: string;
    profile_id: string;
    profile_name: string;
    status: ApplicationStatus;
    match_score?: number | null;
    created_at: string;
  }>;
  created_at: string;
  updated_at: string;
}

export interface GenerationTask {
  id: string;
  account_id: string;
  profile_id: string;
  application_id: string;
  tailored_resume_id?: string | null;
  tailored_resume_version_id?: string | null;
  status:
    | "queued"
    | "analyzing_jd"
    | "matching_resume"
    | "tailoring"
    | "validating"
    | "rendering_pdf"
    | "saving_to_cloud"
    | "completed"
    | "failed"
    | "cancelled";
  current_stage: string;
  progress_percent: number;
  cancel_requested: boolean;
  provider_name: string;
  model_name: string;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  error_message?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ApplicationSummary {
  id: string;
  account_id: string;
  profile_id: string;
  profile_name: string;
  profile_label: string;
  job_posting_id: string;
  company_name: string;
  job_title: string;
  location?: string | null;
  salary_range?: string | null;
  work_mode?: string | null;
  source_platform: string;
  job_url?: string | null;
  application_url?: string | null;
  status: ApplicationStatus;
  match_score?: number | null;
  active_tailored_resume_id?: string | null;
  uploaded_resume_version_id?: string | null;
  submitted_resume_version_id?: string | null;
  resume_versions_count: number;
  applied_at?: string | null;
  interview_at?: string | null;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PromptTemplateItem {
  id: string;
  scope: "global" | "account" | "profile";
  account_id?: string | null;
  profile_id?: string | null;
  name: string;
  description?: string | null;
  is_default: boolean;
  active_version_id?: string | null;
  active_version_number: number;
  prompt_text: string;
  created_at: string;
  updated_at: string;
}

export interface ResumeTemplateItem {
  id: string;
  scope: "global" | "account";
  account_id?: string | null;
  slug: string;
  name: string;
  description?: string | null;
  is_default: boolean;
  active_version_id?: string | null;
  active_version_number: number;
  html_template: string;
  css_styles: string;
  page_config: Record<string, unknown>;
}
