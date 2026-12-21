"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, Eye, GitCompare, Save, Trash2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { webApi } from "@/lib/api";

function ResumeEditorView() {
  const params = useParams<{ id: string }>();
  const resumeId = params.id;
  const router = useRouter();
  const qc = useQueryClient();

  const [selectedVersionId, setSelectedVersionId] = useState<string | undefined>(undefined);
  const [activeTab, setActiveTab] = useState<"preview" | "editor" | "diff" | "analysis">("preview");
  const [editorJson, setEditorJson] = useState("");
  const [changeNote, setChangeNote] = useState("Manual refinement");
  const [notice, setNotice] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ["tailored-resume", resumeId, selectedVersionId],
    queryFn: () => webApi.getTailoredResume(resumeId, selectedVersionId),
    enabled: !!resumeId,
  });

  const activeVer = data?.selected_version;
  const { data: previewHtml } = useQuery({
    queryKey: ["tailored-resume-html", resumeId, activeVer?.id],
    queryFn: () => webApi.getPreviewHtml(resumeId, activeVer?.id),
    enabled: !!activeVer?.id,
  });

  useEffect(() => {
    if (activeVer?.structured_json) {
      setEditorJson(JSON.stringify(activeVer.structured_json, null, 2));
    }
  }, [activeVer]);

  const saveEditMut = useMutation({
    mutationFn: () => {
      const parsed = JSON.parse(editorJson);
      return webApi.createManualResumeVersion(resumeId, {
        structured_resume: parsed,
        change_note: changeNote,
      });
    },
    onSuccess: (created: any) => {
      setErrMsg(null);
      setNotice(`Saved manual edit as immutable v${created.version_number} and generated fresh PDF.`);
      setSelectedVersionId(created.id);
      qc.invalidateQueries({ queryKey: ["tailored-resume", resumeId] });
    },
    onError: (err) => setErrMsg((err as Error).message),
  });

  const deleteVersionMut = useMutation({
    mutationFn: (versionId: string) => webApi.deleteTailoredResumeVersion(resumeId, versionId),
    onSuccess: (result) => {
      setErrMsg(null);
      if (result?.deleted_resume) {
        router.push("/resumes");
        return;
      }
      setNotice("Deleted the selected resume version.");
      setSelectedVersionId(undefined);
      qc.invalidateQueries({ queryKey: ["tailored-resume", resumeId] });
    },
    onError: (err) => setErrMsg((err as Error).message),
  });

  const deleteOlderMut = useMutation({
    mutationFn: () => webApi.deleteOlderTailoredResumeVersions(resumeId),
    onSuccess: () => {
      setErrMsg(null);
      setNotice("Deleted older resume versions.");
      setSelectedVersionId(undefined);
      qc.invalidateQueries({ queryKey: ["tailored-resume", resumeId] });
    },
    onError: (err) => setErrMsg((err as Error).message),
  });

  async function handleDownload() {
    const { blob, filename } = await webApi.downloadResumeBlob(resumeId, activeVer?.id);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  if (isLoading || !data) return <p className="text-sm text-slate-500">Loading tailored resume...</p>;

  const versions: Array<Record<string, any>> = data.versions || [];
  const diff = data.diff;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">
            {data.company_name} — {data.job_title}
          </h1>
          <p className="text-sm text-slate-500">
            Candidate: {data.profile_name} • v{activeVer?.version_number}
            {activeVer?.download_filename ? (
              <span className="font-mono text-xs"> • {activeVer.download_filename}</span>
            ) : null}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={activeVer?.id || ""}
            onChange={(e) => setSelectedVersionId(e.target.value)}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs font-medium"
          >
            {versions.map((v) => (
              <option key={v.id} value={v.id}>
                v{v.version_number} ({v.source_type})
                {data.submitted_resume_version_id === v.id ? " — SUBMITTED" : ""}
              </option>
            ))}
          </select>
          <button
            onClick={handleDownload}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 text-white px-4 py-2 text-xs font-semibold hover:bg-indigo-700"
          >
            <Download className="w-4 h-4" /> Download PDF
          </button>
          {activeVer?.id && data.submitted_resume_version_id !== activeVer.id && (
            <button
              onClick={() => {
                if (window.confirm(`Delete tailored resume version v${activeVer.version_number}?`)) {
                  deleteVersionMut.mutate(activeVer.id);
                }
              }}
              disabled={deleteVersionMut.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-medium text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
            >
              <Trash2 className="w-3.5 h-3.5" /> Delete version
            </button>
          )}
          {versions.length > 1 && (
            <button
              onClick={() => {
                if (window.confirm("Delete older tailored resume versions and keep the current and submitted ones?")) {
                  deleteOlderMut.mutate();
                }
              }}
              disabled={deleteOlderMut.isPending}
              className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              {deleteOlderMut.isPending ? "Deleting..." : "Delete older versions"}
            </button>
          )}
          <Link
            href={`/applications/${data.application_id}`}
            className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            Open Application
          </Link>
        </div>
      </div>

      {notice && (
        <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 text-xs text-emerald-700 dark:text-emerald-300 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" /> {notice}
        </div>
      )}
      {errMsg && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300">
          {errMsg}
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-2 border-b border-slate-200 dark:border-slate-800 text-sm">
        {[
          { id: "preview", label: "ATS Preview", icon: Eye },
          { id: "editor", label: "Edit & Save New Version", icon: Save },
          { id: "diff", label: "Compare vs Primary Resume", icon: GitCompare },
          { id: "analysis", label: "Tailoring Notes", icon: CheckCircle2 },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => setActiveTab(id as any)}
            className={`inline-flex items-center gap-1.5 px-4 py-2.5 border-b-2 font-medium text-xs ${
              activeTab === id
                ? "border-indigo-600 text-indigo-600 dark:text-indigo-400"
                : "border-transparent text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
            }`}
          >
            <Icon className="w-3.5 h-3.5" /> {label}
          </button>
        ))}
      </div>

      {activeTab === "preview" && (
        <div className="bg-white rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden shadow-sm">
          {previewHtml ? (
            <iframe
              title="ATS Resume Preview"
              srcDoc={previewHtml}
              sandbox="allow-same-origin"
              className="w-full h-[900px] bg-white"
            />
          ) : (
            <p className="p-6 text-sm text-slate-500">Rendering preview...</p>
          )}
        </div>
      )}

      {activeTab === "editor" && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
          <p className="text-xs text-slate-500">
            Saving edits creates a brand-new immutable version (never overwrites previous or submitted versions)
            and regenerates a clean ATS-friendly PDF.
          </p>
          <input
            value={changeNote}
            onChange={(e) => setChangeNote(e.target.value)}
            placeholder="Change summary note"
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
          />
          <textarea
            rows={22}
            value={editorJson}
            onChange={(e) => setEditorJson(e.target.value)}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 p-3 font-mono text-xs"
          />
          <button
            onClick={() => saveEditMut.mutate()}
            disabled={saveEditMut.isPending}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 text-white px-4 py-2 text-sm font-semibold hover:bg-indigo-700"
          >
            <Save className="w-4 h-4" />
            {saveEditMut.isPending ? "Saving & Rendering PDF..." : "Save as New Immutable Version"}
          </button>
        </div>
      )}

      {activeTab === "diff" && diff && (
        <div className="space-y-4">
          <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
            <h2 className="text-sm font-semibold">Professional Summary Comparison</h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60">
                <div className="font-semibold text-slate-500 mb-1">Primary Resume</div>
                <p>{diff.summary.primary || "—"}</p>
              </div>
              <div className="p-3 rounded-lg bg-indigo-50/70 dark:bg-indigo-950/40">
                <div className="font-semibold text-indigo-700 dark:text-indigo-300 mb-1">Tailored Version</div>
                <p>{diff.summary.tailored || "—"}</p>
              </div>
            </div>
          </div>

          <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
            <h2 className="text-sm font-semibold">Experience Bullet Comparison</h2>
            {diff.experience.map((exp: any, idx: number) => (
              <div key={idx} className="space-y-2 border-t border-slate-100 dark:border-slate-800 pt-3 first:border-0 first:pt-0">
                <div className="text-sm font-semibold">
                  {exp.title} — {exp.company} <span className="text-xs font-normal text-slate-500">({exp.dates})</span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                  <ul className="list-disc pl-5 space-y-1 text-slate-600 dark:text-slate-400">
                    {exp.primary_bullets.map((b: string, i: number) => <li key={i}>{b}</li>)}
                  </ul>
                  <ul className="list-disc pl-5 space-y-1 text-slate-900 dark:text-slate-100">
                    {exp.tailored_bullets.map((b: string, i: number) => <li key={i}>{b}</li>)}
                  </ul>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {activeTab === "analysis" && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <h2 className="text-sm font-semibold">Tailoring Output</h2>
          <p className="text-xs text-slate-500">
            This resume is the LLM response to the selected tailoring prompt, job description, and primary resume.
          </p>
          <ul className="list-disc pl-5 text-xs space-y-1 text-slate-600 dark:text-slate-300">
            {(activeVer?.changes_summary_json || []).length === 0 ? (
              <li>No change notes were returned with this version.</li>
            ) : (
              (activeVer?.changes_summary_json || []).map((c: string, i: number) => <li key={i}>{c}</li>)
            )}
          </ul>
        </div>
      )}
    </div>
  );
}

export default function ResumeDetailPage() {
  return (
    <AppShell>
      <ResumeEditorView />
    </AppShell>
  );
}
