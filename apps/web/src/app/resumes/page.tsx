"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatShortDate } from "@resumepilot/ui";
import { Briefcase, Download, FileText, MapPin, Search, Sparkles, Wallet } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { useWorkspace } from "@/components/providers";
import { webApi } from "@/lib/api";

function TailoredResumesView() {
  const router = useRouter();
  const qc = useQueryClient();
  const { activeAccount } = useWorkspace();
  const [search, setSearch] = useState("");
  const [showGenerator, setShowGenerator] = useState(false);
  const [genForm, setGenForm] = useState({
    profile_id: "",
    company_name: "",
    original_title: "",
    original_url: "",
    raw_description: "",
    salary_range: "",
    work_mode: "",
    location: "",
  });

  const { data: profiles = [] } = useQuery({
    queryKey: ["profiles", activeAccount?.id],
    queryFn: () => webApi.listProfiles(activeAccount!.id),
    enabled: !!activeAccount?.id,
  });

  const { data, isLoading } = useQuery({
    queryKey: ["tailored-resumes", activeAccount?.id, search],
    queryFn: () => webApi.listTailoredResumes(activeAccount!.id, search),
    enabled: !!activeAccount?.id,
  });

  useEffect(() => {
    if (!showGenerator || genForm.raw_description.trim().length < 40) return;
    const timer = window.setTimeout(async () => {
      try {
        const extracted = await webApi.extractJob({
          url: genForm.original_url || null,
          raw_text: genForm.raw_description,
          page_title: "",
        });
        setGenForm((prev) => ({
          ...prev,
          company_name:
            extracted.company_name && extracted.company_name !== "Unknown Company"
              ? extracted.company_name
              : "",
          original_title: extracted.original_title || "",
          salary_range: extracted.salary_range || "",
          work_mode: extracted.work_mode || "",
          location: extracted.location || "",
        }));
      } catch {
        // Keep the pasted description even if metadata extraction fails.
      }
    }, 350);
    return () => window.clearTimeout(timer);
  }, [showGenerator, genForm.raw_description, genForm.original_url]);

  const generateMut = useMutation({
    mutationFn: async () => {
      const profileId = genForm.profile_id || profiles[0]?.id;
      if (!profileId) throw new Error("Create a profile with a primary resume first.");
      if (!genForm.company_name || !genForm.original_title) {
        throw new Error("Paste a job description so company and role can be extracted.");
      }
      const job = await webApi.createJob({
        account_id: activeAccount!.id,
        company_name: genForm.company_name,
        original_title: genForm.original_title,
        original_url: genForm.original_url || null,
        raw_description: genForm.raw_description,
        salary_range: genForm.salary_range || null,
        work_mode: genForm.work_mode || null,
        location: genForm.location || null,
      });
      return webApi.startGeneration({
        account_id: activeAccount!.id,
        profile_id: profileId,
        job_posting_id: job.id,
      });
    },
    onSuccess: async (task) => {
      setShowGenerator(false);
      await qc.invalidateQueries({ queryKey: ["tailored-resumes"] });
      if (task.tailored_resume_id) {
        router.push(`/resumes/${task.tailored_resume_id}`);
      }
    },
  });

  async function handleDownload(id: string) {
    const { blob, filename } = await webApi.downloadResumeBlob(id);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  if (!activeAccount) return <p className="text-sm text-slate-500">Select an account first.</p>;

  const items = data?.items || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Tailored Resume Library</h1>
          <p className="text-sm text-slate-500">
            Tailored resumes appear here after you click Confirm Application Submitted.
          </p>
        </div>
        <button
          onClick={() => setShowGenerator((s) => !s)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 text-white px-4 py-2 text-sm font-semibold hover:bg-indigo-700"
        >
          <Sparkles className="w-4 h-4" /> New Tailored Resume
        </button>
      </div>

      {showGenerator && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            generateMut.mutate();
          }}
          className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3"
        >
          <h2 className="text-sm font-semibold">Generate Tailored Resume from Job Description</h2>
          <select
            value={genForm.profile_id || profiles[0]?.id || ""}
            onChange={(e) => setGenForm({ ...genForm, profile_id: e.target.value })}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
          >
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label} ({p.full_name})
              </option>
            ))}
          </select>
          <input
            placeholder="Job Posting URL (optional)"
            value={genForm.original_url}
            onChange={(e) => setGenForm({ ...genForm, original_url: e.target.value })}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
          />
          <textarea
            required
            rows={5}
            placeholder="Paste complete job description..."
            value={genForm.raw_description}
            onChange={(e) => setGenForm({ ...genForm, raw_description: e.target.value })}
            onBlur={async () => {
              if (genForm.raw_description.trim().length < 20) return;
              try {
                const extracted = await webApi.extractJob({
                  url: genForm.original_url || null,
                  raw_text: genForm.raw_description,
                  page_title: "",
                });
                setGenForm((prev) => ({
                  ...prev,
                  company_name:
                    extracted.company_name && extracted.company_name !== "Unknown Company"
                      ? extracted.company_name
                      : "",
                  original_title: extracted.original_title || "",
                  salary_range: extracted.salary_range || "",
                  work_mode: extracted.work_mode || "",
                  location: extracted.location || "",
                }));
              } catch {
                // Keep the pasted description even if metadata extraction fails.
              }
            }}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent p-3 text-sm"
          />
          {(genForm.company_name || genForm.original_title || genForm.salary_range || genForm.work_mode || genForm.location) && (
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-gradient-to-br from-slate-50 via-white to-indigo-50/40 dark:from-slate-950 dark:via-slate-900 dark:to-slate-950 p-4 space-y-3 shadow-sm">
              <div>
                <div className="text-lg font-semibold leading-snug text-slate-900 dark:text-white break-words">
                  {genForm.original_title || "Role not detected"}
                </div>
                <div className="mt-0.5 text-sm font-semibold text-indigo-700 dark:text-indigo-300">
                  {genForm.company_name || "Company not detected"}
                </div>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-3">
                  <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-emerald-700">
                    <Wallet className="w-3.5 h-3.5" /> Compensation
                  </div>
                  <div className="mt-1 text-sm font-semibold text-emerald-950">{genForm.salary_range || "Not posted"}</div>
                </div>
                <div className="rounded-xl border border-sky-200 bg-sky-50 px-3.5 py-3">
                  <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-sky-700">
                    <Briefcase className="w-3.5 h-3.5" /> Work setup
                  </div>
                  <div className="mt-1 text-sm font-semibold capitalize text-sky-950">{genForm.work_mode || "Not posted"}</div>
                </div>
                <div className="rounded-xl border border-violet-200 bg-violet-50 px-3.5 py-3">
                  <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.14em] text-violet-700">
                    <MapPin className="w-3.5 h-3.5" /> Work location
                  </div>
                  <div className="mt-1 text-sm font-semibold text-violet-950">{genForm.location || "Not posted"}</div>
                </div>
              </div>
            </div>
          )}
          {generateMut.error && (
            <p className="text-xs text-rose-600">{(generateMut.error as Error).message}</p>
          )}
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowGenerator(false)}
              className="px-3.5 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={generateMut.isPending}
              className="px-4 py-2 text-sm font-semibold rounded-lg bg-indigo-600 text-white hover:bg-indigo-700"
            >
              {generateMut.isPending ? "Generating & Rendering PDF..." : "Generate Tailored Resume"}
            </button>
          </div>
        </form>
      )}

      <div className="relative">
        <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search tailored resumes by company, role, or candidate..."
          className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 pl-9 pr-4 py-2.5 text-sm"
        />
      </div>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading tailored resumes...</p>
      ) : items.length === 0 ? (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-10 text-center space-y-2">
          <FileText className="w-8 h-8 text-slate-400 mx-auto" />
          <p className="text-sm text-slate-500">No confirmed tailored resumes yet. After you apply, click Confirm Application Submitted.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {items.map((item) => (
            <div
              key={item.id}
              className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-base leading-snug">{item.job_title}</h3>
                  <p className="text-sm font-medium text-indigo-700 dark:text-indigo-300">{item.company_name}</p>
                  <p className="text-xs text-slate-500">
                    {item.profile_name} ({item.profile_label}) • {item.versions_count} version(s)
                  </p>
                </div>
                {item.match_score != null && (
                  <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-indigo-50 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300">
                    Est. {item.match_score}%
                  </span>
                )}
              </div>
              <div className="text-xs text-slate-500 truncate" title={item.download_filename}>
                {item.download_filename}
              </div>
              <div className="flex items-center justify-between pt-2 border-t border-slate-100 dark:border-slate-800">
                <span className="text-xs text-slate-500">{formatShortDate(item.updated_at)}</span>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleDownload(item.id)}
                    className="inline-flex items-center gap-1 text-xs px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    <Download className="w-3.5 h-3.5" /> PDF
                  </button>
                  <Link
                    href={`/resumes/${item.id}`}
                    className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-indigo-600 text-white hover:bg-indigo-700"
                  >
                    Edit & Compare
                  </Link>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function ResumesPage() {
  return (
    <AppShell>
      <TailoredResumesView />
    </AppShell>
  );
}
