"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { useWorkspace } from "@/components/providers";
import { webApi } from "@/lib/api";

function PromptsView() {
  const qc = useQueryClient();
  const { activeAccount } = useWorkspace();
  const [name, setName] = useState("");
  const [promptText, setPromptText] = useState("");
  const [isDefault, setIsDefault] = useState(false);

  const { data: prompts = [], isLoading } = useQuery({
    queryKey: ["prompts", activeAccount?.id],
    queryFn: () => webApi.listPrompts(activeAccount!.id),
    enabled: !!activeAccount?.id,
  });

  const createMut = useMutation({
    mutationFn: () =>
      webApi.createPrompt({
        scope: "account",
        account_id: activeAccount!.id,
        name,
        prompt_text: promptText,
        is_default: isDefault,
      }),
    onSuccess: () => {
      setName("");
      setPromptText("");
      setIsDefault(false);
      qc.invalidateQueries({ queryKey: ["prompts", activeAccount?.id] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => webApi.deletePrompt(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["prompts", activeAccount?.id] }),
  });

  if (!activeAccount) return <p className="text-sm text-slate-500">Select an account first.</p>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Tailoring Prompt Templates</h1>
        <p className="text-sm text-slate-500">
          Tailoring uses the selected prompt, the job description, and the primary resume. Profile and
          account defaults apply when no prompt is chosen.
        </p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (name.trim() && promptText.trim().length >= 20) createMut.mutate();
        }}
        className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3"
      >
        <h2 className="text-sm font-semibold">Create Custom Account Prompt Template</h2>
        <input
          required
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Prompt Template Name (e.g., Staff Distributed Systems Focus)"
          className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
        />
        <textarea
          required
          rows={4}
          value={promptText}
          onChange={(e) => setPromptText(e.target.value)}
          placeholder="Tailoring instructions (minimum 20 characters)..."
          className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent p-3 text-sm"
        />
        <div className="flex items-center justify-between">
          <label className="inline-flex items-center gap-2 text-xs">
            <input type="checkbox" checked={isDefault} onChange={(e) => setIsDefault(e.target.checked)} />
            Set as default prompt for this account
          </label>
          <button
            type="submit"
            disabled={createMut.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 text-white px-4 py-2 text-xs font-semibold hover:bg-indigo-700"
          >
            <Plus className="w-4 h-4" /> Create Prompt
          </button>
        </div>
      </form>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading prompts...</p>
      ) : (
        <div className="space-y-3">
          {prompts.map((p) => (
            <div
              key={p.id}
              className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-2"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <h3 className="font-semibold text-sm">{p.name}</h3>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase bg-slate-100 dark:bg-slate-800">
                    {p.scope} • v{p.active_version_number}
                  </span>
                  {p.is_default && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300">
                      Default
                    </span>
                  )}
                </div>
                {p.scope !== "global" && (
                  <button
                    onClick={() => deleteMut.mutate(p.id)}
                    className="p-1.5 text-slate-400 hover:text-rose-600"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                )}
              </div>
              <pre className="whitespace-pre-wrap font-sans text-xs text-slate-600 dark:text-slate-400 bg-slate-50 dark:bg-slate-950 p-3 rounded-lg">
                {p.prompt_text}
              </pre>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function PromptsPage() {
  return (
    <AppShell>
      <PromptsView />
    </AppShell>
  );
}
