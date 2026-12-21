"use client";

import React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { formatShortDate } from "@resumepilot/ui";
import { Download } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { webApi } from "@/lib/api";

function InterviewPrepView() {
  const params = useParams<{ id: string }>();
  const appId = params.id;

  const { data, isLoading } = useQuery({
    queryKey: ["interview-prep", appId],
    queryFn: () => webApi.getInterviewPrep(appId),
    enabled: !!appId,
  });

  async function handleDownloadPackage(format: "markdown" | "json") {
    const blob = await webApi.downloadInterviewPrepPackage(appId, format);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `InterviewPrep_${(data?.job_posting?.company_name || "Company").replace(/\s+/g, "_")}.${
      format === "markdown" ? "md" : "json"
    }`;
    a.click();
    URL.revokeObjectURL(url);
  }

  if (isLoading || !data) return <p className="text-sm text-slate-500">Loading interview prep workspace...</p>;

  const jp = data.job_posting || {};
  const submitted = data.confirmed_submitted_resume;
  const resume = submitted?.structured_json;
  const match = data.match_analysis || {};
  const gaps: string[] = data.qualification_gaps || [];
  const topics: Array<Record<string, string>> = data.likely_interview_topics || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href={`/applications/${appId}`} className="text-xs text-indigo-600 hover:underline">
            ← Back to Application
          </Link>
          <h1 className="text-2xl font-bold mt-1">
            Interview Prep: {jp.company_name} — {jp.original_title}
          </h1>
          <p className="text-sm text-slate-500">
            Internal Match Estimate: <strong>{data.application?.match_score ?? "—"}%</strong> (not an official ATS score) •{" "}
            Primary Resume Used:{" "}
            {data.primary_resume_used
              ? `v${data.primary_resume_used.version_number} (${data.primary_resume_used.original_filename})`
              : "—"}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => handleDownloadPackage("markdown")}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 text-white px-4 py-2 text-xs font-semibold hover:bg-indigo-700"
          >
            <Download className="w-4 h-4" /> Download Prep Package (.md)
          </button>
          <button
            onClick={() => handleDownloadPackage("json")}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-2 text-xs font-medium"
          >
            JSON Bundle
          </button>
        </div>
      </div>

      {/* Match Analysis & Verified Topics */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2">
          <h2 className="text-sm font-semibold">Verified Strong Matches</h2>
          <div className="flex flex-wrap gap-1.5">
            {(match.strong_matches || []).map((s: string) => (
              <span key={s} className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300 text-xs">
                {s}
              </span>
            ))}
          </div>
          <h3 className="text-xs font-semibold pt-2">Identified Qualification Gaps</h3>
          <div className="flex flex-wrap gap-1.5">
            {gaps.length === 0 ? (
              <span className="text-xs text-slate-500">None identified.</span>
            ) : (
              gaps.map((g) => (
                <span key={g} className="px-2 py-0.5 rounded bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300 text-xs">
                  {g}
                </span>
              ))
            )}
          </div>
        </div>

        <div className="lg:col-span-2 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2.5">
          <h2 className="text-sm font-semibold">Likely Interview Topics (Strictly Grounded in Verified Resume)</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {topics.map((t, i) => (
              <div key={i} className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 text-xs space-y-1">
                <div className="text-[10px] font-semibold uppercase text-indigo-600 dark:text-indigo-400">
                  {t.category}
                </div>
                <div className="font-semibold">{t.topic}</div>
                <p className="text-slate-600 dark:text-slate-400">{t.guidance}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Side-by-Side: Original Job Description & Exact Submitted Resume */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <h2 className="text-base font-semibold">Exact Original Job Description</h2>
          <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-slate-700 dark:text-slate-300 max-h-[680px] overflow-y-auto p-3 rounded-lg bg-slate-50 dark:bg-slate-950">
            {jp.cleaned_description}
          </pre>
        </section>

        <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold">
              {submitted?.is_confirmed_submitted ? "Confirmed Submitted Resume" : "Latest Tailored Resume"} (v
              {submitted?.version_number || "—"})
            </h2>
            <span className="text-xs font-mono text-slate-500">{submitted?.download_filename}</span>
          </div>
          {resume ? (
            <div className="max-h-[680px] overflow-y-auto p-4 rounded-lg bg-slate-50 dark:bg-slate-950 space-y-4 text-xs">
              <div>
                <div className="text-base font-bold">{resume.identity?.full_name}</div>
                <div className="text-slate-600 dark:text-slate-400">{resume.headline}</div>
              </div>
              {resume.summary && (
                <div>
                  <div className="font-bold uppercase tracking-wide text-[11px] mb-1">Summary</div>
                  <p>{resume.summary}</p>
                </div>
              )}
              {resume.experience?.length > 0 && (
                <div className="space-y-3">
                  <div className="font-bold uppercase tracking-wide text-[11px]">Experience</div>
                  {resume.experience.map((exp: any, idx: number) => (
                    <div key={idx} className="space-y-1">
                      <div className="font-semibold">
                        {exp.title} — {exp.company} ({exp.start_date} – {exp.end_date || "Present"})
                      </div>
                      <ul className="list-disc pl-5 space-y-1">
                        {(exp.bullets || []).map((b: string, i: number) => (
                          <li key={i}>{b}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <p className="text-xs text-slate-500">No tailored resume attached to this application yet.</p>
          )}
        </section>
      </div>

      {/* Application Timeline */}
      <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-2">
        <h2 className="text-sm font-semibold">Application Timeline</h2>
        <div className="flex flex-wrap gap-3">
          {(data.timeline || []).map((ev: any) => (
            <div key={ev.id} className="px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-800/60 text-xs">
              <div className="font-semibold">{ev.to_status}</div>
              <div className="text-slate-500">{formatShortDate(ev.changed_at)}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

export default function InterviewPrepPage() {
  return (
    <AppShell>
      <InterviewPrepView />
    </AppShell>
  );
}
