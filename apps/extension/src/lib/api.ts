import type {
  Account,
  ApplicationSummary,
  AuthTokenResponse,
  ExtractedJobPayload,
  GenerationTask,
  JobPosting,
  Profile,
  PromptTemplateItem,
  User,
} from "@resumepilot/shared-types";

const DEFAULT_API_BASE = "http://localhost:8000/api/v1";
const DEFAULT_WEB_BASE = "http://localhost:3000";

export interface ExtensionPrefs {
  apiBaseUrl: string;
  webBaseUrl: string;
  lastAccountId: string | null;
  lastProfileId: string | null;
  activeTaskId: string | null;
}

export interface SessionAuthState {
  accessToken: string;
  refreshToken: string;
  user: User;
}

const AUTH_STORAGE_KEY = "rp_auth";
let refreshInFlight: Promise<SessionAuthState | null> | null = null;

export async function getExtensionPrefs(): Promise<ExtensionPrefs> {
  const stored = await chrome.storage.local.get([
    "apiBaseUrl",
    "webBaseUrl",
    "lastAccountId",
    "lastProfileId",
    "activeTaskId",
  ]);
  return {
    apiBaseUrl: (stored.apiBaseUrl as string) || DEFAULT_API_BASE,
    webBaseUrl: (stored.webBaseUrl as string) || DEFAULT_WEB_BASE,
    lastAccountId: (stored.lastAccountId as string) || null,
    lastProfileId: (stored.lastProfileId as string) || null,
    activeTaskId: (stored.activeTaskId as string) || null,
  };
}

export async function saveExtensionPrefs(patch: Partial<ExtensionPrefs>): Promise<void> {
  await chrome.storage.local.set(patch);
}

/**
 * Persist the signed-in session in chrome.storage.local so closing or reloading
 * the side panel does not force another login. chrome.storage.session is kept
 * only as a one-time migration source from earlier builds.
 */
export async function getSessionAuth(): Promise<SessionAuthState | null> {
  const local = await chrome.storage.local.get([AUTH_STORAGE_KEY]);
  if (local[AUTH_STORAGE_KEY]) {
    return local[AUTH_STORAGE_KEY] as SessionAuthState;
  }
  const session = await chrome.storage.session.get([AUTH_STORAGE_KEY]);
  const legacy = (session[AUTH_STORAGE_KEY] as SessionAuthState) || null;
  if (legacy) {
    await chrome.storage.local.set({ [AUTH_STORAGE_KEY]: legacy });
    await chrome.storage.session.remove([AUTH_STORAGE_KEY]);
  }
  return legacy;
}

export async function setSessionAuth(state: SessionAuthState | null): Promise<void> {
  if (state === null) {
    await chrome.storage.local.remove([AUTH_STORAGE_KEY]);
    await chrome.storage.session.remove([AUTH_STORAGE_KEY]);
  } else {
    await chrome.storage.local.set({ [AUTH_STORAGE_KEY]: state });
    await chrome.storage.session.remove([AUTH_STORAGE_KEY]);
  }
}

async function refreshSessionAuth(): Promise<SessionAuthState | null> {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      const auth = await getSessionAuth();
      if (!auth?.refreshToken) return null;
      const prefs = await getExtensionPrefs();
      const refResp = await fetch(`${prefs.apiBaseUrl}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: auth.refreshToken }),
      });
      if (!refResp.ok) {
        await setSessionAuth(null);
        return null;
      }
      const refreshed: AuthTokenResponse = await refResp.json();
      const next = {
        accessToken: refreshed.access_token,
        refreshToken: refreshed.refresh_token,
        user: refreshed.user,
      };
      await setSessionAuth(next);
      return next;
    })().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

async function apiRequest<T>(path: string, init: RequestInit = {}, retryRefresh = true): Promise<T> {
  const prefs = await getExtensionPrefs();
  const auth = await getSessionAuth();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (auth?.accessToken) {
    headers.set("Authorization", `Bearer ${auth.accessToken}`);
  }

  const resp = await fetch(`${prefs.apiBaseUrl}${path}`, { ...init, headers });

  if (resp.status === 401 && retryRefresh && auth?.refreshToken) {
    const refreshed = await refreshSessionAuth();
    if (refreshed) {
      return apiRequest<T>(path, init, false);
    }
  }

  if (!resp.ok) {
    const errBody = await resp.json().catch(() => null);
    const msg =
      errBody?.error?.message ||
      (typeof errBody?.detail === "string" ? errBody.detail : null) ||
      `API request failed (${resp.status})`;
    throw new Error(msg);
  }

  return resp.json() as Promise<T>;
}

export const extensionApi = {
  async login(email: string, password: string): Promise<AuthTokenResponse> {
    const data = await apiRequest<AuthTokenResponse>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ email, password, device_info: "ResumePilot Chrome Extension" }),
      },
      false
    );
    await setSessionAuth({
      accessToken: data.access_token,
      refreshToken: data.refresh_token,
      user: data.user,
    });
    return data;
  },

  async logout(): Promise<void> {
    const auth = await getSessionAuth();
    if (auth?.refreshToken) {
      await apiRequest("/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: auth.refreshToken }),
      }).catch(() => {});
    }
    await setSessionAuth(null);
    await saveExtensionPrefs({ activeTaskId: null });
  },

  listAccounts(): Promise<Account[]> {
    return apiRequest<Account[]>("/accounts");
  },

  listProfiles(accountId: string): Promise<Profile[]> {
    return apiRequest<Profile[]>(`/accounts/${accountId}/profiles`);
  },

  getAiSettings(accountId: string): Promise<{
    selected_provider: string;
    selected_model: string;
    chatgpt?: { models?: Array<{ slug?: string; display_name?: string }> };
    available_providers?: Array<{ id: string; name?: string; models?: string[] }>;
  }> {
    return apiRequest(`/settings/ai?account_id=${encodeURIComponent(accountId)}`);
  },

  updateAiSettings(body: {
    account_id: string;
    llm_provider: string;
    llm_model: string;
  }): Promise<{ status: string; ai: { llm_provider: string; llm_model: string } }> {
    return apiRequest("/settings/ai", {
      method: "PATCH",
      body: JSON.stringify(body),
    });
  },

  listPrompts(accountId: string, profileId?: string): Promise<PromptTemplateItem[]> {
    const qs = new URLSearchParams({ account_id: accountId });
    if (profileId) qs.set("profile_id", profileId);
    return apiRequest<PromptTemplateItem[]>(`/prompts?${qs.toString()}`);
  },

  extractJob(body: {
    url?: string | null;
    raw_text?: string | null;
    raw_html?: string | null;
    page_title?: string | null;
    source_platform?: string | null;
  }): Promise<ExtractedJobPayload> {
    return apiRequest<ExtractedJobPayload>("/jobs/extract", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  saveJob(accountId: string, job: ExtractedJobPayload): Promise<JobPosting> {
    return apiRequest<JobPosting>("/jobs", {
      method: "POST",
      body: JSON.stringify({ account_id: accountId, ...job }),
    });
  },

  startGeneration(body: {
    account_id: string;
    profile_id: string;
    job_posting_id: string;
    prompt_template_id?: string | null;
    custom_instructions?: string;
    idempotency_key?: string;
  }): Promise<GenerationTask> {
    return apiRequest<GenerationTask>("/resume-generations", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  getGenerationTask(taskId: string): Promise<GenerationTask> {
    return apiRequest<GenerationTask>(`/resume-generations/${taskId}`);
  },

  cancelGenerationTask(taskId: string): Promise<GenerationTask> {
    return apiRequest<GenerationTask>(`/resume-generations/${taskId}/cancel`, { method: "POST" });
  },

  getTailoredResume(tailoredResumeId: string): Promise<Record<string, any>> {
    return apiRequest<Record<string, any>>(`/tailored-resumes/${tailoredResumeId}`);
  },

  async getPreviewHtml(tailoredResumeId: string, versionId?: string): Promise<string> {
    const prefs = await getExtensionPrefs();
    const auth = await getSessionAuth();
    const qs = versionId ? `?version_id=${encodeURIComponent(versionId)}` : "";
    const resp = await fetch(
      `${prefs.apiBaseUrl}/tailored-resumes/${tailoredResumeId}/preview-html${qs}`,
      {
        headers: auth?.accessToken ? { Authorization: `Bearer ${auth.accessToken}` } : {},
      }
    );
    if (!resp.ok) throw new Error("Failed to load HTML preview.");
    return resp.text();
  },

  listApplications(accountId: string, profileId?: string): Promise<{ items: ApplicationSummary[]; total: number }> {
    const qs = new URLSearchParams({ account_id: accountId, limit: "20" });
    if (profileId) qs.set("profile_id", profileId);
    return apiRequest(`/applications?${qs.toString()}`);
  },

  recordUploadEvent(
    applicationId: string,
    payload: {
      tailored_resume_version_id: string;
      target_url: string;
      platform: string;
      adapter_name: string;
      status: "verified" | "failed" | "manual_fallback";
      verification_method?: string;
      details_json?: Record<string, unknown>;
    }
  ): Promise<unknown> {
    return apiRequest(`/applications/${applicationId}/upload-events`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  confirmSubmission(
    applicationId: string,
    payload: { tailored_resume_version_id: string; application_url?: string; note?: string }
  ): Promise<unknown> {
    return apiRequest(`/applications/${applicationId}/confirm-submission`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
};
