import type {
  Account,
  ApplicationSummary,
  AuthTokenResponse,
  GenerationTask,
  JobPosting,
  PrimaryResume,
  PrimaryResumeVersion,
  Profile,
  PromptTemplateItem,
  ResumeTemplateItem,
  StructuredResume,
  User,
} from "@resumepilot/shared-types";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

const ACCESS_KEY = "rp_access_token";
const REFRESH_KEY = "rp_refresh_token";
const ACCOUNT_KEY = "rp_active_account_id";

let refreshInFlight: Promise<boolean> | null = null;

function migrateLegacySessionTokens(): void {
  if (typeof window === "undefined") return;
  const legacyAccess = sessionStorage.getItem(ACCESS_KEY);
  const legacyRefresh = sessionStorage.getItem(REFRESH_KEY);
  if (legacyAccess && !localStorage.getItem(ACCESS_KEY)) {
    localStorage.setItem(ACCESS_KEY, legacyAccess);
  }
  if (legacyRefresh && !localStorage.getItem(REFRESH_KEY)) {
    localStorage.setItem(REFRESH_KEY, legacyRefresh);
  }
  if (legacyAccess || legacyRefresh) {
    sessionStorage.removeItem(ACCESS_KEY);
    sessionStorage.removeItem(REFRESH_KEY);
  }
}

export function getStoredAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  migrateLegacySessionTokens();
  return localStorage.getItem(ACCESS_KEY);
}

export function getStoredRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  migrateLegacySessionTokens();
  return localStorage.getItem(REFRESH_KEY);
}

export function setSessionTokens(accessToken: string | null, refreshToken: string | null): void {
  if (typeof window === "undefined") return;
  if (accessToken) localStorage.setItem(ACCESS_KEY, accessToken);
  else localStorage.removeItem(ACCESS_KEY);

  if (refreshToken) localStorage.setItem(REFRESH_KEY, refreshToken);
  else localStorage.removeItem(REFRESH_KEY);

  sessionStorage.removeItem(ACCESS_KEY);
  sessionStorage.removeItem(REFRESH_KEY);
}

async function refreshSessionTokens(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      const refreshToken = getStoredRefreshToken();
      if (!refreshToken) return false;
      const refResp = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!refResp.ok) {
        setSessionTokens(null, null);
        return false;
      }
      const refreshed: AuthTokenResponse = await refResp.json();
      setSessionTokens(refreshed.access_token, refreshed.refresh_token);
      return true;
    })().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

export async function restoreSessionIfNeeded(): Promise<boolean> {
  if (getStoredAccessToken()) return true;
  if (!getStoredRefreshToken()) return false;
  return refreshSessionTokens();
}

export function getStoredAccountId(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(ACCOUNT_KEY);
}

export function setStoredAccountId(id: string | null): void {
  if (typeof window === "undefined") return;
  if (id) localStorage.setItem(ACCOUNT_KEY, id);
  else localStorage.removeItem(ACCOUNT_KEY);
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
  retryRefresh = true
): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const token = getStoredAccessToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const resp = await fetch(`${API_BASE_URL}${path}`, { ...init, headers });

  if (resp.status === 401 && retryRefresh && typeof window !== "undefined") {
    const refreshed = await refreshSessionTokens();
    if (refreshed) {
      return apiFetch<T>(path, init, false);
    }
  }

  if (!resp.ok) {
    const err = await resp.json().catch(() => null);
    throw new Error(err?.error?.message || `Request failed (${resp.status})`);
  }

  const contentType = resp.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return resp.json() as Promise<T>;
  }
  return (await resp.text()) as unknown as T;
}

export const webApi = {
  register: (body: { email: string; password: string; full_name: string; account_name?: string }) =>
    apiFetch<AuthTokenResponse>("/auth/register", { method: "POST", body: JSON.stringify(body) }, false),
  login: (body: { email: string; password: string }) =>
    apiFetch<AuthTokenResponse>("/auth/login", { method: "POST", body: JSON.stringify(body) }, false),
  logout: () =>
    apiFetch("/auth/logout", {
      method: "POST",
      body: JSON.stringify({
        refresh_token: typeof window !== "undefined" ? getStoredRefreshToken() : null,
      }),
    }),
  me: () => apiFetch<User>("/auth/me"),
  updateMe: (body: { full_name?: string; current_password?: string; new_password?: string }) =>
    apiFetch<User>("/auth/me", { method: "PATCH", body: JSON.stringify(body) }),
  deleteMe: () => apiFetch("/auth/me", { method: "DELETE" }),
  listSessions: () => apiFetch<Array<{ id: string; device_info: string | null; ip_address: string | null; created_at: string; expires_at: string }>>("/auth/sessions"),
  revokeSession: (sessionId: string) => apiFetch(`/auth/sessions/${sessionId}`, { method: "DELETE" }),

  // Accounts
  listAccounts: (includeArchived = false) =>
    apiFetch<Account[]>(`/accounts?include_archived=${includeArchived}`),
  createAccount: (body: { name: string; retention_days?: number }) =>
    apiFetch<Account>("/accounts", { method: "POST", body: JSON.stringify(body) }),
  updateAccount: (
    id: string,
    body: { name?: string; is_archived?: boolean; retention_days?: number }
  ) =>
    apiFetch<Account>(`/accounts/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteAccount: (id: string) => apiFetch(`/accounts/${id}`, { method: "DELETE" }),
  dashboard: (accountId: string) => apiFetch<Record<string, any>>(`/accounts/${accountId}/dashboard`),

  // Profiles & Primary Resumes
  listProfiles: (accountId: string, includeArchived = false) =>
    apiFetch<Profile[]>(`/accounts/${accountId}/profiles?include_archived=${includeArchived}`),
  createProfile: (accountId: string, body: Record<string, unknown>) =>
    apiFetch<Profile>(`/accounts/${accountId}/profiles`, { method: "POST", body: JSON.stringify(body) }),
  getProfile: (id: string) => apiFetch<Profile>(`/profiles/${id}`),
  updateProfile: (id: string, body: Record<string, unknown>) =>
    apiFetch<Profile>(`/profiles/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  duplicateProfile: (id: string) => apiFetch<Profile>(`/profiles/${id}/duplicate`, { method: "POST" }),
  deleteProfile: (id: string) => apiFetch(`/profiles/${id}`, { method: "DELETE" }),
  addVerifiedExperience: (profileId: string, body: Record<string, unknown>) =>
    apiFetch(`/profiles/${profileId}/verified-experiences`, { method: "POST", body: JSON.stringify(body) }),
  deleteVerifiedExperience: (profileId: string, expId: string) =>
    apiFetch(`/profiles/${profileId}/verified-experiences/${expId}`, { method: "DELETE" }),

  uploadPrimaryResume: (profileId: string, file: File, title = "Primary Resume") => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("title", title);
    return apiFetch<PrimaryResume>(`/profiles/${profileId}/primary-resumes`, { method: "POST", body: fd });
  },
  listPrimaryResumeVersions: (primaryResumeId: string) =>
    apiFetch<PrimaryResumeVersion[]>(`/primary-resumes/${primaryResumeId}/versions`),
  confirmPrimaryResumeVersion: (primaryResumeId: string, versionId: string, structured: StructuredResume) =>
    apiFetch<PrimaryResumeVersion>(`/primary-resumes/${primaryResumeId}/versions/${versionId}`, {
      method: "PATCH",
      body: JSON.stringify({ structured_resume: structured, is_confirmed: true }),
    }),
  activatePrimaryResumeVersion: (primaryResumeId: string, versionId: string) =>
    apiFetch<PrimaryResume>(`/primary-resumes/${primaryResumeId}/activate`, {
      method: "POST",
      body: JSON.stringify({ version_id: versionId }),
    }),
  deletePrimaryResumeVersion: (primaryResumeId: string, versionId: string) =>
    apiFetch(`/primary-resumes/${primaryResumeId}/versions/${versionId}`, { method: "DELETE" }),
  deleteOlderPrimaryResumeVersions: (primaryResumeId: string) =>
    apiFetch(`/primary-resumes/${primaryResumeId}/versions`, { method: "DELETE" }),

  // Jobs & Tailoring
  extractJob: (body: Record<string, unknown>) =>
    apiFetch<Record<string, any>>("/jobs/extract", { method: "POST", body: JSON.stringify(body) }),
  createJob: (body: Record<string, unknown>) =>
    apiFetch<JobPosting>("/jobs", { method: "POST", body: JSON.stringify(body) }),
  startGeneration: (body: Record<string, unknown>) =>
    apiFetch<GenerationTask>("/resume-generations", { method: "POST", body: JSON.stringify(body) }),
  getGeneration: (id: string) => apiFetch<GenerationTask>(`/resume-generations/${id}`),
  listTailoredResumes: (accountId: string, q = "", profileId = "") => {
    const qs = new URLSearchParams({ account_id: accountId });
    if (q) qs.set("q", q);
    if (profileId) qs.set("profile_id", profileId);
    return apiFetch<{ items: Array<Record<string, any>> }>(`/tailored-resumes?${qs.toString()}`);
  },
  getTailoredResume: (id: string, versionId?: string) =>
    apiFetch<Record<string, any>>(`/tailored-resumes/${id}${versionId ? `?version_id=${versionId}` : ""}`),
  createManualResumeVersion: (id: string, body: { structured_resume: StructuredResume; change_note?: string; page_length?: "2-page" | "3-page" }) =>
    apiFetch(`/tailored-resumes/${id}/versions`, { method: "POST", body: JSON.stringify(body) }),
  deleteTailoredResumeVersion: (id: string, versionId: string) =>
    apiFetch<{ deleted_resume?: boolean }>(`/tailored-resumes/${id}/versions/${versionId}`, { method: "DELETE" }),
  deleteOlderTailoredResumeVersions: (id: string) =>
    apiFetch(`/tailored-resumes/${id}/versions`, { method: "DELETE" }),
  getPreviewHtml: (id: string, versionId?: string) =>
    apiFetch<string>(`/tailored-resumes/${id}/preview-html${versionId ? `?version_id=${versionId}` : ""}`),
  downloadResumeBlob: async (id: string, versionId?: string): Promise<{ blob: Blob; filename: string }> => {
    const token = getStoredAccessToken();
    const qs = versionId ? `?version_id=${encodeURIComponent(versionId)}` : "";
    const resp = await fetch(`${API_BASE_URL}/tailored-resumes/${id}/download${qs}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error("Failed to download PDF");
    const filename = resp.headers.get("X-Resume-Filename") || "tailored_resume.pdf";
    return { blob: await resp.blob(), filename };
  },

  // Applications & Interview Prep
  listApplications: (params: Record<string, string | undefined>) => {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v) qs.set(k, v);
    }
    return apiFetch<{ items: ApplicationSummary[]; total: number }>(`/applications?${qs.toString()}`);
  },
  getApplication: (id: string) => apiFetch<Record<string, any>>(`/applications/${id}`),
  updateApplication: (id: string, body: Record<string, unknown>) =>
    apiFetch(`/applications/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  confirmSubmission: (id: string, body: { tailored_resume_version_id: string; note?: string }) =>
    apiFetch(`/applications/${id}/confirm-submission`, { method: "POST", body: JSON.stringify(body) }),
  getInterviewPrep: (id: string) => apiFetch<Record<string, any>>(`/applications/${id}/interview-prep`),
  scheduleInterview: (id: string, body: { round_name: string; scheduled_at?: string; interviewer_info?: string; notes?: string }) =>
    apiFetch(`/applications/${id}/interviews`, { method: "POST", body: JSON.stringify(body) }),
  downloadInterviewPrepPackage: async (id: string, format: "markdown" | "json" = "markdown") => {
    const token = getStoredAccessToken();
    const resp = await fetch(`${API_BASE_URL}/applications/${id}/interview-prep/package?format=${format}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error("Failed to download interview prep package");
    return resp.blob();
  },

  // Prompts, Templates & Settings
  listPrompts: (accountId: string) => apiFetch<PromptTemplateItem[]>(`/prompts?account_id=${accountId}`),
  createPrompt: (body: Record<string, unknown>) => apiFetch("/prompts", { method: "POST", body: JSON.stringify(body) }),
  createPromptVersion: (id: string, prompt_text: string) =>
    apiFetch(`/prompts/${id}/versions`, { method: "POST", body: JSON.stringify({ prompt_text }) }),
  deletePrompt: (id: string) => apiFetch(`/prompts/${id}`, { method: "DELETE" }),

  listTemplates: (accountId: string) => apiFetch<ResumeTemplateItem[]>(`/templates?account_id=${accountId}`),
  createTemplate: (body: Record<string, unknown>) => apiFetch("/templates", { method: "POST", body: JSON.stringify(body) }),
  deleteTemplate: (id: string) => apiFetch(`/templates/${id}`, { method: "DELETE" }),

  getAiSettings: (accountId: string) => apiFetch<Record<string, any>>(`/settings/ai?account_id=${accountId}`),
  getSavedAiKey: (accountId: string, provider: string) =>
    apiFetch<{ provider: string; api_key: string }>(
      `/settings/ai/key?account_id=${accountId}&provider=${encodeURIComponent(provider)}`
    ),
  updateAiSettings: (body: {
    account_id: string;
    llm_provider: string;
    llm_model: string;
    api_key?: string;
    clear_api_key?: boolean;
  }) => apiFetch("/settings/ai", { method: "PATCH", body: JSON.stringify(body) }),
  getChatGPTConnection: (accountId: string) =>
    apiFetch<Record<string, any>>(`/chatgpt/connection?account_id=${accountId}`),
  connectChatGPT: (body: { account_id: string; reconnect?: boolean; request_plan_usage?: boolean }) =>
    apiFetch<{ authorize_url: string; redirect_uri: string }>("/chatgpt/connect", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  disconnectChatGPT: (accountId: string) =>
    apiFetch<Record<string, any>>("/chatgpt/disconnect", {
      method: "POST",
      body: JSON.stringify({ account_id: accountId }),
    }),
  getStorageSettings: (accountId: string) => apiFetch<Record<string, any>>(`/settings/storage?account_id=${accountId}`),
};
