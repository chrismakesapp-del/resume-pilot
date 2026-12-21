import React, { useCallback, useEffect, useRef, useState } from "react";
import type {
  Account,
  ApplicationSummary,
  ExtractedJobPayload,
  GenerationTask,
  JobPosting,
  Profile,
  PromptTemplateItem,
  User,
} from "@resumepilot/shared-types";
import { STATUS_META, formatShortDate } from "@resumepilot/ui";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  X,
  ExternalLink,
  Eye,
  FileText,
  History,
  Loader2,
  LogOut,
  RefreshCw,
  Search,
  Sparkles,
  Upload,
} from "lucide-react";
import {
  extensionApi,
  getExtensionPrefs,
  getSessionAuth,
  saveExtensionPrefs,
} from "../../src/lib/api";
import type { UploadExecutionResult } from "../../src/adapters/types";
import { sendExtensionMessage } from "../../src/lib/extension-context";
import { ensurePageAccess, getActiveBrowserTab, sendPageMessage } from "../../src/lib/page-access";
import { applySelectedJobText } from "../../src/lib/job-selection";
import {
  modelChoicesForProvider,
  providerDisplayName,
  type ModelChoice,
} from "../../src/lib/ai-models";

type TabMode = "tailor" | "history";

function emptyExtractedJob(): ExtractedJobPayload {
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

function formatWorkMode(value?: string | null): string {
  const mode = (value || "").toLowerCase();
  if (mode === "remote") return "Remote";
  if (mode === "hybrid") return "Hybrid";
  if (mode === "onsite" || mode === "on-site" || mode === "on_site") return "Onsite";
  return "";
}

function workModeTone(value?: string | null): string {
  const mode = (value || "").toLowerCase();
  if (mode === "remote") return "bg-sky-50 text-sky-800 border-sky-200";
  if (mode === "hybrid") return "bg-amber-50 text-amber-800 border-amber-200";
  if (mode === "onsite" || mode === "on-site" || mode === "on_site") return "bg-slate-100 text-slate-800 border-slate-200";
  return "bg-slate-50 text-slate-500 border-slate-200";
}

function JobChip({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: string;
}) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${tone}`}>
      <span className="uppercase tracking-wide opacity-70">{label}</span>
      <span>{value}</span>
    </span>
  );
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [apiBaseUrl, setApiBaseUrl] = useState("http://localhost:8000/api/v1");
  const [webBaseUrl, setWebBaseUrl] = useState("http://localhost:3000");

  const [accounts, setAccounts] = useState<Account[]>([]);
  const [selectedAccountId, setSelectedAccountId] = useState<string>("");
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [selectedProfileId, setSelectedProfileId] = useState<string>("");
  const [prompts, setPrompts] = useState<PromptTemplateItem[]>([]);
  const [selectedPromptId, setSelectedPromptId] = useState<string>("");

  const [tab, setTab] = useState<TabMode>("tailor");
  const [historyQuery, setHistoryQuery] = useState("");
  const [jdOpen, setJdOpen] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [extractedJob, setExtractedJob] = useState<ExtractedJobPayload | null>(null);
  const jdTextareaRef = useRef<HTMLTextAreaElement | null>(null);
  const jdSelectionRef = useRef("");
  const [savedJob, setSavedJob] = useState<JobPosting | null>(null);
  const [activeTask, setActiveTask] = useState<GenerationTask | null>(null);
  const [tailoredDetail, setTailoredDetail] = useState<Record<string, any> | null>(null);
  const [previewHtml, setPreviewHtml] = useState<string | null>(null);
  const [uploadStatus, setUploadStatus] = useState<UploadExecutionResult | null>(null);
  const [applications, setApplications] = useState<ApplicationSummary[]>([]);
  const [aiSummary, setAiSummary] = useState<string>("");
  const [selectedProvider, setSelectedProvider] = useState<string>("");
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [modelChoices, setModelChoices] = useState<ModelChoice[]>([]);
  const [savingModel, setSavingModel] = useState(false);

  const [busy, setBusy] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const selectedProfile = profiles.find((p) => p.id === selectedProfileId) || null;
  const visibleApplications = applications.filter((app) => {
    const query = historyQuery.trim().toLowerCase();
    if (!query) return true;
    return [app.job_title, app.company_name, app.profile_name, app.location, app.salary_range]
      .filter(Boolean)
      .some((value) => String(value).toLowerCase().includes(query));
  });

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(null), 4000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  useEffect(() => {
    if (!error) return;
    const timer = window.setTimeout(() => setError(null), 8000);
    return () => window.clearTimeout(timer);
  }, [error]);

  function applyAiSettings(aiSettings: {
    selected_provider: string;
    selected_model: string;
    chatgpt?: { models?: Array<{ slug?: string; display_name?: string }> };
    available_providers?: Array<{ id: string; name?: string; models?: string[] }>;
  }) {
    setSelectedProvider(aiSettings.selected_provider);
    setSelectedModel(aiSettings.selected_model);
    setModelChoices(modelChoicesForProvider(aiSettings));
    setAiSummary(`${providerDisplayName(aiSettings)} / ${aiSettings.selected_model}`);
  }

  const loadWorkspaceData = useCallback(async () => {
    const prefs = await getExtensionPrefs();
    setApiBaseUrl(prefs.apiBaseUrl);
    setWebBaseUrl(prefs.webBaseUrl);

    const accList = await extensionApi.listAccounts();
    setAccounts(accList);
    const chosenAcc =
      (prefs.lastAccountId && accList.find((a) => a.id === prefs.lastAccountId)?.id) ||
      accList[0]?.id ||
      "";
    setSelectedAccountId(chosenAcc);

    if (chosenAcc) {
      const [profList, promptList, appsRes, aiSettings] = await Promise.all([
        extensionApi.listProfiles(chosenAcc),
        extensionApi.listPrompts(chosenAcc),
        extensionApi.listApplications(chosenAcc),
        extensionApi.getAiSettings(chosenAcc),
      ]);
      setProfiles(profList);
      setPrompts(promptList);
      setApplications(appsRes.items);
      applyAiSettings(aiSettings);

      const chosenProf =
        (prefs.lastProfileId && profList.find((p) => p.id === prefs.lastProfileId)?.id) ||
        profList.find((p) => p.is_default)?.id ||
        profList[0]?.id ||
        "";
      setSelectedProfileId(chosenProf);
    }

    // Resume persisted in-flight or completed generation task across panel close/reopen
    if (prefs.activeTaskId) {
      try {
        const task = await extensionApi.getGenerationTask(prefs.activeTaskId);
        setActiveTask(task);
        if (task.status === "completed" && task.tailored_resume_id) {
          const detail = await extensionApi.getTailoredResume(task.tailored_resume_id);
          setTailoredDetail(detail);
        }
      } catch {
        await saveExtensionPrefs({ activeTaskId: null });
      }
    }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const prefs = await getExtensionPrefs();
        setApiBaseUrl(prefs.apiBaseUrl);
        setWebBaseUrl(prefs.webBaseUrl);
        const auth = await getSessionAuth();
        if (auth?.user) {
          setUser(auth.user);
          await loadWorkspaceData()
            .then(() => setError(null))
            .catch(async (err) => {
              const stillSignedIn = await getSessionAuth();
              if (!stillSignedIn) setUser(null);
              setError(err.message);
            });
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
    })();
  }, [loadWorkspaceData]);

  const syncWorkspace = useCallback(
    async (announce = false) => {
      const auth = await getSessionAuth();
      if (!auth?.user) {
        setUser(null);
        return;
      }
      setUser(auth.user);
      setSyncing(true);
      try {
        await loadWorkspaceData();
        setError(null);
        if (announce) setNotice("Synced with the dashboard.");
      } catch (err) {
        const stillSignedIn = await getSessionAuth();
        if (!stillSignedIn) setUser(null);
        setError(err instanceof Error ? err.message : String(err));
      } finally {
        setSyncing(false);
      }
    },
    [loadWorkspaceData]
  );

  useEffect(() => {
    if (!user) return;
    const onVisible = () => {
      if (document.visibilityState === "visible" && !busy) {
        void syncWorkspace(false);
      }
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [user, busy, syncWorkspace]);

  // Poll persisted task while running
  useEffect(() => {
    if (!activeTask) return;
    if (["completed", "failed", "cancelled"].includes(activeTask.status)) return;
    const timer = setInterval(async () => {
      try {
        const fresh = await extensionApi.getGenerationTask(activeTask.id);
        setActiveTask(fresh);
        if (fresh.status === "completed" && fresh.tailored_resume_id) {
          const detail = await extensionApi.getTailoredResume(fresh.tailored_resume_id);
          setTailoredDetail(detail);
          if (selectedAccountId) {
            const appsRes = await extensionApi.listApplications(selectedAccountId);
            setApplications(appsRes.items);
          }
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [activeTask, selectedAccountId]);

  async function handleAccountChange(newAccountId: string) {
    setSelectedAccountId(newAccountId);
    await saveExtensionPrefs({ lastAccountId: newAccountId });
    const [profList, promptList, appsRes, aiSettings] = await Promise.all([
      extensionApi.listProfiles(newAccountId),
      extensionApi.listPrompts(newAccountId),
      extensionApi.listApplications(newAccountId),
      extensionApi.getAiSettings(newAccountId),
    ]);
    setProfiles(profList);
    setPrompts(promptList);
    setApplications(appsRes.items);
    applyAiSettings(aiSettings);
    const defaultProf = profList.find((p) => p.is_default)?.id || profList[0]?.id || "";
    setSelectedProfileId(defaultProf);
    await saveExtensionPrefs({ lastProfileId: defaultProf });
  }

  async function handleModelChange(nextModel: string) {
    if (!selectedAccountId || !selectedProvider || nextModel === selectedModel) {
      setSelectedModel(nextModel);
      return;
    }
    const previousModel = selectedModel;
    setSelectedModel(nextModel);
    setSavingModel(true);
    setError(null);
    try {
      await extensionApi.updateAiSettings({
        account_id: selectedAccountId,
        llm_provider: selectedProvider,
        llm_model: nextModel,
      });
      const aiSettings = await extensionApi.getAiSettings(selectedAccountId);
      applyAiSettings(aiSettings);
      setNotice(`Using ${nextModel} for tailoring.`);
    } catch (err) {
      setSelectedModel(previousModel);
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSavingModel(false);
    }
  }

  async function handleProfileChange(newProfileId: string) {
    setSelectedProfileId(newProfileId);
    await saveExtensionPrefs({ lastProfileId: newProfileId });
    // Clear previous profile's preview & upload state so profiles never mix
    setTailoredDetail(null);
    setActiveTask(null);
    setUploadStatus(null);
    await saveExtensionPrefs({ activeTaskId: null });
  }

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy("Signing in...");
    try {
      await saveExtensionPrefs({ apiBaseUrl, webBaseUrl });
      const res = await extensionApi.login(email, password);
      setUser(res.user);
      setPassword("");
      await loadWorkspaceData();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  function captureJdSelection() {
    const target = jdTextareaRef.current;
    if (!target) return;
    const selected = target.value.slice(target.selectionStart, target.selectionEnd).trim();
    if (selected) {
      jdSelectionRef.current = selected;
    }
  }

  async function handleExtractFromTab() {
    setError(null);
    setNotice(null);
    captureJdSelection();
    setBusy("Extracting job description...");
    try {
      const activeTab = await ensurePageAccess(await getActiveBrowserTab());
      const response = await sendPageMessage<{
        ok?: boolean;
        job?: ExtractedJobPayload;
        selectedText?: string;
        error?: string;
      }>(activeTab.id, {
        type: "EXTRACT_JOB_FROM_PAGE",
      });
      if (!response?.ok || !response.job) {
        throw new Error(
          response?.error ||
            "Could not communicate with page content script. Reload the job posting tab or paste the JD manually."
        );
      }

      const selectedText = (jdSelectionRef.current || response.selectedText || "").trim();
      let nextJob: ExtractedJobPayload = response.job;
      if (selectedText) {
        let extractedFromSelection: ExtractedJobPayload | null = null;
        const looksLikeJdExcerpt =
          selectedText.includes("\n") || selectedText.length > 80 || /[.!?]/.test(selectedText);
        if (looksLikeJdExcerpt) {
          extractedFromSelection = await extensionApi.extractJob({
            url: activeTab.url,
            raw_text: selectedText,
            page_title: selectedText.split("\n")[0] || "",
            source_platform: response.job.source_platform,
          });
        }
        nextJob = applySelectedJobText(extractedJob || response.job, selectedText, extractedFromSelection);
        jdSelectionRef.current = "";
        setNotice("Updated the job details from the selected text.");
      }

      setExtractedJob(nextJob);
      setJdOpen(false);
      const extractedText = (nextJob.cleaned_description || "").toLowerCase();
      const looksLikeChallengeOnly =
        (extractedText.includes("quick security check") || extractedText.includes("confirm you're human")) &&
        !extractedText.includes("the role") &&
        extractedText.length < 800;
      if (looksLikeChallengeOnly) {
        throw new Error("This page is showing a browser security check instead of the job description. Complete the check, then extract again.");
      }
      if (selectedAccountId) {
        const stored = await extensionApi.saveJob(selectedAccountId, nextJob);
        setSavedJob(stored);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function handleGenerateResume() {
    if (!selectedAccountId || !selectedProfileId) {
      setError("Select a profile before generating.");
      return;
    }
    if (!extractedJob || extractedJob.cleaned_description.trim().length < 20) {
      setError("Extract or paste a job description first.");
      return;
    }
    setError(null);
    setNotice(null);
    setUploadStatus(null);
    setBusy("Starting AI tailoring workflow...");
    try {
      const jobRecord = await extensionApi.saveJob(selectedAccountId, extractedJob);
      setSavedJob(jobRecord);

      const task = await extensionApi.startGeneration({
        account_id: selectedAccountId,
        profile_id: selectedProfileId,
        job_posting_id: jobRecord.id,
        prompt_template_id: selectedPromptId || null,
      });
      setActiveTask(task);
      await saveExtensionPrefs({ activeTaskId: task.id });
      if (task.status === "completed" && task.tailored_resume_id) {
        const detail = await extensionApi.getTailoredResume(task.tailored_resume_id);
        setTailoredDetail(detail);
        const appsRes = await extensionApi.listApplications(selectedAccountId);
        setApplications(appsRes.items);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function fetchPdfFromBackground(): Promise<{ bytes: number[]; filename: string }> {
    if (!tailoredDetail?.id) throw new Error("No tailored resume available.");
    const versionId = tailoredDetail.selected_version?.id;
    const res = await sendExtensionMessage<{
      ok?: boolean;
      error?: string;
      bytes: number[];
      filename: string;
    }>({
      type: "FETCH_RESUME_PDF_BYTES",
      payload: { tailoredResumeId: tailoredDetail.id, versionId },
    });
    if (!res?.ok) throw new Error(res?.error || "Failed to download authorized PDF.");
    return { bytes: res.bytes, filename: res.filename };
  }

  async function handleDownloadPdf() {
    setError(null);
    setBusy("Downloading PDF...");
    try {
      const { bytes, filename } = await fetchPdfFromBackground();
      const dl = await sendExtensionMessage<{ ok?: boolean; error?: string }>({
        type: "DOWNLOAD_RESUME_PDF",
        payload: { bytes, filename },
      });
      if (!dl?.ok) throw new Error(dl?.error || "Chrome download failed.");
      setNotice(`Downloaded ${filename}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function handleUploadToApplication() {
    if (!tailoredDetail?.selected_version?.id || !activeTask?.application_id) {
      setError("Generate a tailored resume first.");
      return;
    }
    setError(null);
    setNotice(null);
    setBusy("Uploading tailored PDF to application form...");
    try {
      const { bytes, filename } = await fetchPdfFromBackground();
      const activeTab = await ensurePageAccess(await getActiveBrowserTab());

      const response = await sendPageMessage<{
        ok?: boolean;
        result?: UploadExecutionResult;
        pageUrl?: string;
        error?: string;
      }>(activeTab.id, {
        type: "UPLOAD_RESUME_TO_PAGE",
        payload: { bytes, filename },
      });
      if (!response?.ok) {
        throw new Error(response?.error || "Unable to access application form on this tab.");
      }

      const result = response.result as UploadExecutionResult;
      setUploadStatus(result);

      await extensionApi.recordUploadEvent(activeTask.application_id, {
        tailored_resume_version_id: tailoredDetail.selected_version.id,
        target_url: response.pageUrl || activeTab.url || "",
        platform: result.platform,
        adapter_name: result.adapterName,
        status: result.status,
        verification_method: result.verificationMethod,
        details_json: result.details,
      });

      if (result.status !== "verified") {
        // Automatic manual fallback convenience: offer download + field highlight
        await sendPageMessage(activeTab.id, { type: "HIGHLIGHT_RESUME_FIELD" }).catch(() => {});
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function handleConfirmSubmission() {
    if (!activeTask?.application_id || !tailoredDetail?.selected_version?.id) return;
    setBusy("Confirming application submission...");
    try {
      const activeTab = await getActiveBrowserTab().catch(() => null);
      await extensionApi.confirmSubmission(activeTask.application_id, {
        tailored_resume_version_id: tailoredDetail.selected_version.id,
        application_url: activeTab?.url,
        note: "Confirmed submitted via ResumePilot Chrome Side Panel.",
      });
      setNotice("Application marked as Applied with locked resume version.");
      if (selectedAccountId) {
        const appsRes = await extensionApi.listApplications(selectedAccountId);
        setApplications(appsRes.items);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function handlePreviewResume() {
    if (!tailoredDetail?.id) return;
    setBusy("Loading preview...");
    try {
      const html = await extensionApi.getPreviewHtml(
        tailoredDetail.id,
        tailoredDetail.selected_version?.id
      );
      setPreviewHtml(html);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  if (!user) {
    return (
      <div className="p-4 min-h-screen flex flex-col justify-center bg-slate-50">
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-4">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold">
              RP
            </div>
            <div>
              <h1 className="text-base font-semibold text-slate-900">ResumePilot AI</h1>
              <p className="text-xs text-slate-500">Sign in to your workspace</p>
            </div>
          </div>

          {error && (
            <div className="p-2.5 text-xs rounded-lg bg-rose-50 text-rose-700 border border-rose-200 flex items-start gap-2">
              <span className="flex-1">{error}</span>
              <button type="button" onClick={() => setError(null)} className="shrink-0" title="Dismiss">
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          <form onSubmit={handleLogin} className="space-y-3">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                placeholder="you@example.com"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Password</label>
              <input
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                placeholder="••••••••"
              />
            </div>
            <details className="text-xs text-slate-500">
              <summary className="cursor-pointer hover:text-slate-700">Server Configuration</summary>
              <div className="mt-2 space-y-2">
                <input
                  value={apiBaseUrl}
                  onChange={(e) => setApiBaseUrl(e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
                  placeholder="API URL"
                />
                <input
                  value={webBaseUrl}
                  onChange={(e) => setWebBaseUrl(e.target.value)}
                  className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
                  placeholder="Web Dashboard URL"
                />
              </div>
            </details>
            <button
              type="submit"
              disabled={!!busy}
              className="w-full rounded-lg bg-indigo-600 text-white py-2 text-sm font-medium hover:bg-indigo-700 disabled:opacity-60"
            >
              {busy || "Sign In"}
            </button>
          </form>

          <a
            href={`${webBaseUrl}/register`}
            target="_blank"
            rel="noreferrer"
            className="block text-center text-xs text-indigo-600 hover:underline"
          >
            Need an account? Register on Web Dashboard
          </a>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 px-3 py-2.5 flex items-center justify-between sticky top-0 z-10">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-md bg-indigo-600 text-white flex items-center justify-center text-xs font-bold">
            RP
          </div>
          <div>
            <div className="text-sm font-semibold leading-tight">ResumePilot AI</div>
            <div className="text-[11px] text-slate-500">{user.email}</div>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={() => void syncWorkspace(true)}
            disabled={syncing || !!busy}
            title="Sync profiles, prompts, and AI settings from the dashboard"
            className="p-1.5 rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-900 disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${syncing ? "animate-spin" : ""}`} />
          </button>
          <a
            href={webBaseUrl}
            target="_blank"
            rel="noreferrer"
            title="Open Web Dashboard"
            className="p-1.5 rounded-md text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          >
            <ExternalLink className="w-4 h-4" />
          </a>
          <button
            onClick={async () => {
              await extensionApi.logout();
              setUser(null);
            }}
            title="Sign Out"
            className="p-1.5 rounded-md text-slate-500 hover:bg-slate-100 hover:text-rose-600"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </header>

      <section className="bg-white border-b border-slate-200 px-3 py-2.5">
        <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 space-y-2">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">Applying as</div>
              <div className="text-sm font-semibold text-slate-900 truncate">
                {selectedProfile?.full_name || "Select a profile"}
              </div>
              <div className="text-[11px] text-slate-500 truncate">
                {[selectedProfile?.location, selectedProfile?.email].filter(Boolean).join(" · ") || selectedProfile?.label}
              </div>
            </div>
            {selectedProfile?.active_primary_resume?.active_version ? (
              <span className="shrink-0 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 border border-emerald-200">
                Resume ready
              </span>
            ) : (
              <a
                href={`${webBaseUrl}/profiles/${selectedProfile?.id || ""}`}
                target="_blank"
                rel="noreferrer"
                className="shrink-0 rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800 border border-amber-200"
              >
                Upload resume
              </a>
            )}
          </div>
          <div className={accounts.length > 1 ? "grid grid-cols-2 gap-2" : ""}>
            {accounts.length > 1 && (
              <select
                value={selectedAccountId}
                onChange={(e) => handleAccountChange(e.target.value)}
                className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
              >
                {accounts.map((acc) => (
                  <option key={acc.id} value={acc.id}>
                    {acc.name}
                  </option>
                ))}
              </select>
            )}
            <select
              value={selectedProfileId}
              onChange={(e) => handleProfileChange(e.target.value)}
              className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
            >
              {profiles.map((prof) => (
                <option key={prof.id} value={prof.id}>
                  {prof.label} — {prof.full_name}
                </option>
              ))}
            </select>
          </div>
          {selectedProfile?.active_primary_resume?.active_version && (
            <div className="text-[11px] text-slate-500 truncate" title={selectedProfile.active_primary_resume.active_version.original_filename}>
              Primary resume: {selectedProfile.active_primary_resume.active_version.original_filename}
            </div>
          )}
        </div>
      </section>

      <nav className="grid grid-cols-2 bg-white border-b border-slate-200 text-xs font-medium">
        <button
          onClick={() => setTab("tailor")}
          className={`py-2 flex items-center justify-center gap-1.5 border-b-2 ${
            tab === "tailor"
              ? "border-indigo-600 text-indigo-600"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          <Sparkles className="w-3.5 h-3.5" /> Tailor
        </button>
        <button
          onClick={() => setTab("history")}
          className={`py-2 flex items-center justify-center gap-1.5 border-b-2 ${
            tab === "history"
              ? "border-indigo-600 text-indigo-600"
              : "border-transparent text-slate-500 hover:text-slate-700"
          }`}
        >
          <History className="w-3.5 h-3.5" /> Applications ({applications.length})
        </button>
      </nav>

      {/* Main Content */}
      <main className="p-3 space-y-3 flex-1 overflow-y-auto">
        {error && (
          <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span className="flex-1">{error}</span>
            <button
              type="button"
              onClick={() => setError(null)}
              className="shrink-0 text-rose-500 hover:text-rose-800"
              title="Dismiss"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
        {notice && (
          <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span className="flex-1">{notice}</span>
            <button
              type="button"
              onClick={() => setNotice(null)}
              className="shrink-0 text-emerald-600 hover:text-emerald-900"
              title="Dismiss"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}

        {tab === "tailor" ? (
          <>
            <div className="bg-white rounded-xl border border-slate-200 p-3 space-y-2.5">
              <div className="flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                  This job
                </h2>
                <button
                  onMouseDown={captureJdSelection}
                  onClick={handleExtractFromTab}
                  disabled={!!busy}
                  className="inline-flex items-center gap-1 rounded-md bg-slate-900 text-white px-2.5 py-1 text-xs font-medium hover:bg-slate-800 disabled:opacity-60"
                >
                  <RefreshCw className="w-3 h-3" /> Extract Page
                </button>
              </div>

              <p className="text-[11px] text-slate-500">
                Extract the open posting, or highlight the exact JD text and extract again.
              </p>

              {savedJob?.is_duplicate && (savedJob.existing_applications?.length || 0) > 0 && (
                <div className="p-2 rounded-md bg-amber-50 border border-amber-200 text-[11px] text-amber-800">
                  You already confirmed an application for this job
                  ({savedJob.existing_applications?.length || 0}). A new resume version will be created
                  without replacing the submitted one.
                </div>
              )}

              {extractedJob ? (
                <div className="rounded-xl border border-slate-200 bg-gradient-to-br from-white to-indigo-50/60 p-3 shadow-sm">
                  <div className="text-[15px] font-semibold leading-snug text-slate-900 break-words">
                    {extractedJob.original_title || "Role not detected"}
                  </div>
                  <div className="mt-0.5 text-xs font-semibold text-indigo-700 break-words">
                    {extractedJob.company_name || "Company not detected"}
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    <JobChip
                      label="Setup"
                      value={formatWorkMode(extractedJob.work_mode) || "Not posted"}
                      tone={workModeTone(extractedJob.work_mode)}
                    />
                    <JobChip
                      label="Location"
                      value={extractedJob.location || "Not posted"}
                      tone="bg-violet-50 text-violet-900 border-violet-200"
                    />
                    <JobChip
                      label="Pay"
                      value={extractedJob.salary_range || "Not posted"}
                      tone="bg-emerald-50 text-emerald-900 border-emerald-200"
                    />
                  </div>
                  {extractedJob.original_url && (
                    <a
                      href={extractedJob.original_url}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-2 inline-flex items-center gap-1 text-[11px] font-medium text-indigo-600 hover:underline"
                    >
                      Open posting <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              ) : (
                <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-3 py-4 text-center text-[11px] text-slate-500">
                  Extract a job posting to see the role, company, pay, and work setup.
                </div>
              )}

              {extractedJob && (
                <button
                  type="button"
                  onClick={() => setJdOpen((open) => !open)}
                  className="text-[11px] font-semibold text-indigo-600 hover:underline"
                >
                  {jdOpen ? "Hide job description" : "View job description"}
                </button>
              )}

              {(!extractedJob || jdOpen) && (
                <textarea
                  ref={jdTextareaRef}
                  rows={5}
                  value={extractedJob?.cleaned_description || ""}
                  onSelect={(e) => {
                    const target = e.currentTarget;
                    const selected = target.value.slice(target.selectionStart, target.selectionEnd).trim();
                    if (selected) {
                      jdSelectionRef.current = selected;
                    } else if (document.activeElement === target) {
                      jdSelectionRef.current = "";
                    }
                  }}
                  onChange={(e) =>
                    setExtractedJob((prev) => ({
                      ...(prev || emptyExtractedJob()),
                      raw_description: e.target.value,
                      cleaned_description: e.target.value,
                    }))
                  }
                  placeholder="Extract the open job posting, or paste the complete job description here..."
                  className="w-full rounded-md border border-slate-300 p-2 text-xs leading-relaxed"
                />
              )}
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-3 space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-700">
                  Resume
                </h2>
                <button
                  type="button"
                  onClick={() => setSettingsOpen((open) => !open)}
                  className="text-[11px] font-medium text-slate-500 hover:text-slate-800"
                >
                  {settingsOpen ? "Hide settings" : "Model & prompt"}
                </button>
              </div>
              {aiSummary && (
                <p className="text-[11px] text-slate-500">{aiSummary}</p>
              )}
              {settingsOpen && (
                <div className="space-y-2">
                  <label className="block text-[10px] font-semibold uppercase tracking-wide text-slate-500">
                    Model
                  </label>
                  <select
                    value={selectedModel}
                    disabled={!selectedAccountId || savingModel || modelChoices.length === 0}
                    onChange={(e) => handleModelChange(e.target.value)}
                    className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
                  >
                    {modelChoices.map((choice) => (
                      <option key={choice.slug} value={choice.slug}>
                        {choice.label}
                      </option>
                    ))}
                  </select>
                  <select
                    value={selectedPromptId}
                    onChange={(e) => setSelectedPromptId(e.target.value)}
                    className="w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
                  >
                    <option value="">Default Prompt (Profile → Account → Global)</option>
                    {prompts.map((p) => (
                      <option key={p.id} value={p.id}>
                        [{p.scope}] {p.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
              <button
                onClick={handleGenerateResume}
                disabled={!!busy || !selectedProfile?.active_primary_resume?.active_version}
                className="w-full rounded-lg bg-indigo-600 text-white py-2 text-xs font-semibold hover:bg-indigo-700 disabled:opacity-50 flex items-center justify-center gap-1.5"
              >
                {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                {busy || "Generate Tailored Resume"}
              </button>
            </div>

            {/* Step 3: Generation Progress & Output */}
            {activeTask && (
              <div className="bg-white rounded-xl border border-slate-200 p-3 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-800">
                    {activeTask.status === "completed"
                      ? "Tailored resume ready"
                      : activeTask.status === "failed"
                        ? "Generation failed"
                        : activeTask.current_stage}
                  </span>
                  <span className="text-xs font-mono text-indigo-600">
                    {activeTask.progress_percent}%
                  </span>
                </div>
                <div className="w-full bg-slate-200 rounded-full h-1.5 overflow-hidden">
                  <div
                    className={`h-1.5 transition-all ${
                      activeTask.status === "failed"
                        ? "bg-rose-500"
                        : activeTask.status === "completed"
                          ? "bg-emerald-500"
                          : "bg-indigo-600"
                    }`}
                    style={{ width: `${activeTask.progress_percent}%` }}
                  />
                </div>
                {activeTask.error_message && (
                  <p className="text-xs text-rose-600">{activeTask.error_message}</p>
                )}

                {tailoredDetail?.selected_version && (
                  <div className="space-y-2.5 pt-1 border-t border-slate-100">
                    <div className="flex items-center justify-between">
                      <div>
                        <div className="text-xs font-semibold text-slate-900 truncate" title={tailoredDetail.selected_version.download_filename}>
                          v{tailoredDetail.selected_version.version_number}
                          {tailoredDetail.company_name ? ` · ${tailoredDetail.company_name}` : ""}
                        </div>
                        <div className="text-[11px] text-slate-500 truncate" title={tailoredDetail.selected_version.download_filename}>
                          {tailoredDetail.selected_version.download_filename}
                        </div>
                        <div className="mt-1 inline-flex items-center rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-semibold text-indigo-700">
                          Match estimate {tailoredDetail.selected_version.match_score ?? "—"}%
                        </div>
                      </div>
                    </div>

                    {tailoredDetail.report?.unsupported_gaps?.length > 0 && (
                      <div className="p-2 rounded bg-amber-50 border border-amber-200 text-[11px] text-amber-900">
                        <strong>Qualification Gaps (not fabricated):</strong>{" "}
                        {tailoredDetail.report.unsupported_gaps.join(", ")}
                      </div>
                    )}

                    <div className="grid grid-cols-2 gap-2">
                      <button
                        onClick={handlePreviewResume}
                        className="rounded-md border border-slate-300 bg-white py-1.5 text-xs font-medium hover:bg-slate-50 flex items-center justify-center gap-1"
                      >
                        <Eye className="w-3.5 h-3.5" /> Preview
                      </button>
                      <button
                        onClick={handleDownloadPdf}
                        className="rounded-md border border-slate-300 bg-white py-1.5 text-xs font-medium hover:bg-slate-50 flex items-center justify-center gap-1"
                      >
                        <Download className="w-3.5 h-3.5" /> Download PDF
                      </button>
                    </div>

                    <button
                      onClick={handleUploadToApplication}
                      disabled={!!busy}
                      className="w-full rounded-lg bg-emerald-600 text-white py-2 text-xs font-semibold hover:bg-emerald-700 flex items-center justify-center gap-1.5"
                    >
                      <Upload className="w-3.5 h-3.5" /> Upload to Application
                    </button>

                    {uploadStatus && (
                      <div
                        className={`p-2 rounded-md text-[11px] border ${
                          uploadStatus.status === "verified"
                            ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                            : "bg-amber-50 border-amber-200 text-amber-900"
                        }`}
                      >
                        <div className="font-semibold uppercase text-[10px]">
                          Upload Status: {uploadStatus.status.replace("_", " ")}
                        </div>
                        <p className="mt-0.5">{uploadStatus.message}</p>
                        {uploadStatus.status !== "verified" && (
                          <button
                            onClick={handleDownloadPdf}
                            className="mt-1.5 underline font-semibold text-indigo-700"
                          >
                            Download PDF for manual upload
                          </button>
                        )}
                      </div>
                    )}

                    <button
                      onClick={handleConfirmSubmission}
                      className="w-full rounded-md border border-indigo-200 bg-indigo-50 text-indigo-700 py-1.5 text-xs font-semibold hover:bg-indigo-100"
                    >
                      Confirm Application Submitted
                    </button>
                  </div>
                )}
              </div>
            )}

            {previewHtml && (
              <div className="bg-white rounded-xl border border-slate-200 p-2 space-y-2">
                <div className="flex items-center justify-between px-1">
                  <span className="text-xs font-semibold">Resume Preview</span>
                  <button
                    onClick={() => setPreviewHtml(null)}
                    className="text-xs text-slate-500 hover:text-slate-900"
                  >
                    Close
                  </button>
                </div>
                <iframe
                  title="Tailored Resume Preview"
                  srcDoc={previewHtml}
                  sandbox="allow-same-origin"
                  className="w-full h-96 border border-slate-200 rounded"
                />
              </div>
            )}
          </>
        ) : (
          <div className="space-y-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                value={historyQuery}
                onChange={(e) => setHistoryQuery(e.target.value)}
                placeholder="Search role or company"
                className="w-full rounded-lg border border-slate-300 bg-white pl-8 pr-2.5 py-1.5 text-xs"
              />
            </div>
            {applications.length === 0 ? (
              <div className="bg-white rounded-xl border border-slate-200 p-6 text-center text-xs text-slate-500">
                <FileText className="w-6 h-6 mx-auto mb-2 text-slate-400" />
                Confirmed applications appear here after you click Confirm Application Submitted.
              </div>
            ) : visibleApplications.length === 0 ? (
              <div className="bg-white rounded-xl border border-slate-200 p-4 text-center text-xs text-slate-500">
                No applications match that search.
              </div>
            ) : (
              visibleApplications.map((app) => {
                const meta = STATUS_META[app.status] || STATUS_META.saved;
                return (
                  <a
                    key={app.id}
                    href={`${webBaseUrl}/applications/${app.id}`}
                    target="_blank"
                    rel="noreferrer"
                    className="block bg-white rounded-xl border border-slate-200 p-3 hover:border-indigo-300 transition"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-xs font-semibold text-slate-900 leading-snug">
                          {app.job_title}
                        </div>
                        <div className="text-[11px] font-medium text-indigo-700">{app.company_name}</div>
                      </div>
                      <span className={`shrink-0 px-2 py-0.5 rounded-full text-[10px] font-medium ${meta.colorClass}`}>
                        {meta.label}
                      </span>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {app.work_mode && (
                        <JobChip label="Setup" value={formatWorkMode(app.work_mode) || app.work_mode} tone={workModeTone(app.work_mode)} />
                      )}
                      {app.location && (
                        <JobChip label="Location" value={app.location} tone="bg-violet-50 text-violet-900 border-violet-200" />
                      )}
                      {app.salary_range && (
                        <JobChip label="Pay" value={app.salary_range} tone="bg-emerald-50 text-emerald-900 border-emerald-200" />
                      )}
                    </div>
                    <div className="mt-2 flex items-center justify-between text-[10px] text-slate-500">
                      <span>{app.profile_name}</span>
                      <span>
                        {app.match_score != null ? `Est. ${app.match_score}%` : "—"} •{" "}
                        {formatShortDate(app.applied_at || app.updated_at)}
                      </span>
                    </div>
                  </a>
                );
              })
            )}
          </div>
        )}
      </main>
    </div>
  );
}
