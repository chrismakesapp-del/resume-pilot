"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Cpu, Eye, EyeOff, KeyRound } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { useWorkspace } from "@/components/providers";
import { webApi } from "@/lib/api";

const WELCOME_KEY = "rp_chatgpt_plan_welcome_seen";

function ChatGPTMark() {
  return (
    <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-black text-[10px] font-bold text-white">
      C
    </span>
  );
}

function AiSettingsView() {
  const qc = useQueryClient();
  const { activeAccount } = useWorkspace();
  const [provider, setProvider] = useState("chatgpt");
  const [model, setModel] = useState("gpt-4o");
  const [apiKey, setApiKey] = useState("");
  const [showKey, setShowKey] = useState(false);
  const [saved, setSaved] = useState(false);
  const [connectError, setConnectError] = useState<string | null>(null);
  const [waitingForChatGPT, setWaitingForChatGPT] = useState(false);
  const [showWelcome, setShowWelcome] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["ai-settings", activeAccount?.id],
    queryFn: () => webApi.getAiSettings(activeAccount!.id),
    enabled: !!activeAccount?.id,
    refetchInterval: waitingForChatGPT ? 2000 : false,
  });

  useEffect(() => {
    if (data) {
      setProvider(data.selected_provider);
      setModel(data.selected_model);
    }
  }, [data?.selected_provider, data?.selected_model]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const chatgpt = params.get("chatgpt");
    const error = params.get("chatgpt_error");
    if (chatgpt === "connected") {
      setWaitingForChatGPT(false);
      if (!localStorage.getItem(WELCOME_KEY)) setShowWelcome(true);
      qc.invalidateQueries({ queryKey: ["ai-settings", activeAccount?.id] });
      window.history.replaceState({}, "", "/settings/ai");
    } else if (chatgpt === "error") {
      setWaitingForChatGPT(false);
      setConnectError(error || "ChatGPT sign-in did not complete.");
      window.history.replaceState({}, "", "/settings/ai");
    }
  }, [activeAccount?.id, qc]);

  useEffect(() => {
    if (!waitingForChatGPT || !data?.chatgpt?.connected) return;
    setWaitingForChatGPT(false);
    if (data.chatgpt.plan_usage_enabled && !localStorage.getItem(WELCOME_KEY)) {
      setShowWelcome(true);
    }
  }, [data, waitingForChatGPT]);

  const saveMut = useMutation({
    mutationFn: (clearApiKey = false) =>
      webApi.updateAiSettings({
        account_id: activeAccount!.id,
        llm_provider: provider,
        llm_model: model,
        api_key: apiKey.trim() || undefined,
        clear_api_key: clearApiKey,
      }),
    onSuccess: (_result, clearApiKey) => {
      setSaved(true);
      if (clearApiKey) {
        setApiKey("");
        setShowKey(false);
      }
      qc.invalidateQueries({ queryKey: ["ai-settings", activeAccount?.id] });
    },
    onError: (err: Error) => setConnectError(err.message),
  });

  const revealMut = useMutation({
    mutationFn: () => webApi.getSavedAiKey(activeAccount!.id, provider),
    onSuccess: (result) => {
      setApiKey(result.api_key);
      setShowKey(true);
      setConnectError(null);
    },
    onError: (err: Error) => setConnectError(err.message),
  });

  const connectMut = useMutation({
    mutationFn: (requestPlanUsage = true) =>
      webApi.connectChatGPT({
        account_id: activeAccount!.id,
        reconnect: Boolean(data?.chatgpt?.client_registered),
        request_plan_usage: requestPlanUsage,
      }),
    onSuccess: (result) => {
      setConnectError(null);
      setWaitingForChatGPT(true);
      const popup = window.open(result.authorize_url, "chatgpt-signin", "width=520,height=740");
      if (!popup) window.location.href = result.authorize_url;
    },
    onError: (err: Error) => setConnectError(err.message),
  });

  const disconnectMut = useMutation({
    mutationFn: () => webApi.disconnectChatGPT(activeAccount!.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["ai-settings", activeAccount?.id] });
    },
    onError: (err: Error) => setConnectError(err.message),
  });

  if (!activeAccount) return <p className="text-sm text-slate-500">Loading your workspace...</p>;
  if (isLoading) return <p className="text-sm text-slate-500">Loading AI provider settings...</p>;

  const providers: Array<Record<string, any>> = data?.available_providers || [];
  const activeProvObj = providers.find((p) => p.id === provider);
  const chatgpt = data?.chatgpt || {};
  const usageUrl = chatgpt.usage_url || "https://chatgpt.com/settings/usage";
  const chatgptModels: Array<{ slug: string; display_name?: string }> = chatgpt.models || [];
  const modelOptions =
    provider === "chatgpt" && chatgptModels.length
      ? chatgptModels.map((item) => item.slug)
      : activeProvObj?.models || [model];
  const usesApiKey = activeProvObj?.auth === "api_key";

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold">AI Providers</h1>
        <p className="text-sm text-slate-500">
          Choose how ResumePilot AI should tailor resumes. ChatGPT uses your signed-in plan. API providers
          store your secret key privately for your user only.
        </p>
      </div>

      {saved && (
        <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 text-xs text-emerald-700 dark:text-emerald-300 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" /> AI provider settings saved.
        </div>
      )}

      {connectError && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300">
          {connectError}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {providers.map((p) => (
          <button
            key={p.id}
            type="button"
            onClick={() => {
              setProvider(p.id);
              setModel(p.models?.[0] || "");
              setApiKey("");
              setShowKey(false);
              setSaved(false);
              setConnectError(null);
            }}
            className={`text-left p-4 rounded-xl border transition ${
              provider === p.id
                ? "border-indigo-500 bg-indigo-50/50 dark:bg-indigo-950/30"
                : "border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-sm flex items-center gap-1.5">
                {p.auth === "chatgpt" ? <ChatGPTMark /> : p.auth === "api_key" ? <KeyRound className="w-4 h-4 text-indigo-500" /> : <Cpu className="w-4 h-4 text-indigo-500" />}
                {p.name}
              </span>
              <span
                className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                  p.configured
                    ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                    : "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300"
                }`}
              >
                {p.id === "chatgpt"
                  ? p.configured
                    ? "Plan Connected"
                    : "Sign in required"
                  : p.has_user_key
                    ? `Key saved ••••${p.key_hint || ""}`
                    : "Key needed"}
              </span>
            </div>
            <div className="text-xs text-slate-500 mt-1.5">
              {p.auth === "chatgpt"
                ? "Use your ChatGPT account and plan usage."
                : p.auth === "api_key"
                  ? "Enter a secret key. It stays private to your user."
                  : `Models: ${(p.models || []).join(", ")}`}
            </div>
          </button>
        ))}
      </div>

      {provider === "chatgpt" && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
          <div>
            <h2 className="text-sm font-semibold">Access your ChatGPT account</h2>
            <p className="text-xs text-slate-500 mt-1">
              Sign in with ChatGPT so ResumePilot AI can use your plan. Tokens stay on this computer and are never
              exposed to the browser.
            </p>
          </div>

          {!chatgpt.connected ? (
            <button
              type="button"
              data-oai-siwc-button=""
              onClick={() => connectMut.mutate(true)}
              disabled={connectMut.isPending}
              className="inline-flex items-center gap-2 rounded-lg bg-black text-white px-4 py-2 text-sm font-semibold hover:bg-slate-800 disabled:opacity-60"
            >
              <ChatGPTMark />
              {connectMut.isPending || waitingForChatGPT ? "Waiting for ChatGPT..." : "Continue with ChatGPT"}
            </button>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold">{chatgpt.email || "ChatGPT account"}</div>
                  <div className="text-xs text-slate-500">Connected</div>
                </div>
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                  Connected
                </span>
              </div>
              {chatgpt.plan_usage_enabled ? (
                <div className="flex flex-wrap items-center gap-3 text-xs">
                  <span className="inline-flex items-center gap-1.5 font-semibold text-slate-700 dark:text-slate-200">
                    <ChatGPTMark /> Using ChatGPT plan
                  </span>
                  <a href={usageUrl} target="_blank" rel="noreferrer" className="font-semibold text-indigo-600 hover:underline">
                    Manage usage
                  </a>
                </div>
              ) : (
                <div className="space-y-2">
                  <p className="text-xs text-amber-700 dark:text-amber-300">
                    ChatGPT is connected, but plan usage is not enabled yet.
                  </p>
                  <button
                    type="button"
                    data-oai-siwc-button=""
                    onClick={() => connectMut.mutate(true)}
                    className="inline-flex items-center gap-2 rounded-lg bg-black text-white px-4 py-2 text-sm font-semibold hover:bg-slate-800"
                  >
                    <ChatGPTMark /> Enable ChatGPT plan usage
                  </button>
                </div>
              )}
              <button
                type="button"
                onClick={() => disconnectMut.mutate()}
                disabled={disconnectMut.isPending}
                className="text-xs font-semibold text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
              >
                {disconnectMut.isPending ? "Disconnecting..." : "Disconnect ChatGPT"}
              </button>
            </div>
          )}
        </div>
      )}

      {usesApiKey && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <div>
            <h2 className="text-sm font-semibold">{activeProvObj?.name}</h2>
            <p className="text-xs text-slate-500 mt-1">
              Paste your secret key. ResumePilot AI encrypts it and stores it privately for your user.
            </p>
          </div>
          {activeProvObj?.has_user_key && (
            <p className="text-xs text-emerald-700 dark:text-emerald-300">
              A key is already saved for this provider{activeProvObj.key_hint ? ` (••••${activeProvObj.key_hint})` : ""}.
              You can show it, replace it, or remove it.
            </p>
          )}
          <label className="block text-xs font-semibold">Secret API key</label>
          <div className="flex gap-2">
            <input
              type={showKey ? "text" : "password"}
              autoComplete="off"
              value={apiKey}
              onChange={(e) => {
                setApiKey(e.target.value);
                setSaved(false);
              }}
              placeholder={activeProvObj?.has_user_key ? "Enter a new key to replace the saved one" : "Paste your API key"}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            />
            <button
              type="button"
              onClick={() => setShowKey((value) => !value)}
              className="shrink-0 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-semibold inline-flex items-center gap-1.5"
            >
              {showKey ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              {showKey ? "Hide" : "Show"}
            </button>
          </div>
          <div className="flex flex-wrap gap-3">
            {activeProvObj?.has_user_key && (
              <button
                type="button"
                onClick={() => revealMut.mutate()}
                disabled={revealMut.isPending}
                className="text-xs font-semibold text-indigo-600 hover:underline"
              >
                {revealMut.isPending ? "Loading saved key..." : "Show saved key"}
              </button>
            )}
            {activeProvObj?.has_user_key && (
              <button
                type="button"
                onClick={() => saveMut.mutate(true)}
                disabled={saveMut.isPending}
                className="text-xs font-semibold text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
              >
                Remove saved key
              </button>
            )}
          </div>
        </div>
      )}

      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
        <label className="block text-xs font-semibold">Selected Model</label>
        <select
          value={model}
          onChange={(e) => setModel(e.target.value)}
          className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
        >
          {modelOptions.map((m: string) => {
            const label = chatgptModels.find((item) => item.slug === m)?.display_name || m;
            return (
              <option key={m} value={m}>
                {label}
              </option>
            );
          })}
        </select>
        <button
          onClick={() => saveMut.mutate(false)}
          disabled={saveMut.isPending || (usesApiKey && !activeProvObj?.configured && !apiKey.trim())}
          className="rounded-lg bg-indigo-600 text-white px-4 py-2 text-sm font-semibold hover:bg-indigo-700 disabled:opacity-50"
        >
          {saveMut.isPending ? "Saving..." : "Save AI Provider Settings"}
        </button>
      </div>

      {showWelcome && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white dark:bg-slate-900 p-6 space-y-4 shadow-xl">
            <div className="flex justify-center">
              <ChatGPTMark />
            </div>
            <h2 className="text-lg font-bold text-center">You&apos;re using your ChatGPT plan</h2>
            <p className="text-sm text-slate-500 text-center">
              Eligible resume tailoring in ResumePilot AI uses your ChatGPT plan. You can review usage and app limits in ChatGPT settings.
            </p>
            <div className="flex justify-center gap-3">
              <a
                href={usageUrl}
                target="_blank"
                rel="noreferrer"
                className="rounded-lg border border-slate-300 dark:border-slate-700 px-4 py-2 text-sm font-semibold"
              >
                Manage usage
              </a>
              <button
                type="button"
                onClick={() => {
                  localStorage.setItem(WELCOME_KEY, "1");
                  setShowWelcome(false);
                }}
                className="rounded-lg bg-black text-white px-4 py-2 text-sm font-semibold"
              >
                Got it
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function AiSettingsPage() {
  return (
    <AppShell>
      <AiSettingsView />
    </AppShell>
  );
}
