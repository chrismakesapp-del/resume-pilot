"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { APPLICATION_STATUS_LIST, type ApplicationStatus } from "@resumepilot/shared-types";
import { STATUS_META, formatShortDate } from "@resumepilot/ui";
import { BookOpenCheck, Briefcase, Calendar, CheckCircle2, Download, MapPin, Wallet } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { webApi } from "@/lib/api";

function ApplicationDetailView() {
  const params = useParams<{ id: string }>();
  const appId = params.id;
  const qc = useQueryClient();

  const { data, isLoading } = useQuery({
    queryKey: ["application", appId],
    queryFn: () => webApi.getApplication(appId),
    enabled: !!appId,
  });

  const [notes, setNotes] = useState("");
  const [recruiterName, setRecruiterName] = useState("");
  const [recruiterEmail, setRecruiterEmail] = useState("");
  const [roundName, setRoundName] = useState("");
  const [interviewDate, setInterviewDate] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (data) {
      setNotes(data.notes || "");
      setRecruiterName(data.recruiter_info?.name || "");
      setRecruiterEmail(data.recruiter_info?.email || "");
    }
  }, [data]);

  const updateMut = useMutation({
    mutationFn: (body: Record<string, unknown>) => webApi.updateApplication(appId, body),
    onSuccess: () => {
      setNotice("Application updated.");
      qc.invalidateQueries({ queryKey: ["application", appId] });
    },
  });

  const confirmSubMut = useMutation({
    mutationFn: (versionId: string) =>
      webApi.confirmSubmission(appId, {
        tailored_resume_version_id: versionId,
        note: "Confirmed submitted via web dashboard.",
      }),
    onSuccess: () => {
      setNotice("Submission confirmed and resume version locked.");
      qc.invalidateQueries({ queryKey: ["application", appId] });
    },
  });

  const scheduleMut = useMutation({
    mutationFn: () =>
      webApi.scheduleInterview(appId, {
        round_name: roundName,
        scheduled_at: interviewDate ? new Date(interviewDate).toISOString() : undefined,
      }),
    onSuccess: () => {
      setRoundName("");
      setInterviewDate("");
      setNotice("Interview round scheduled.");
      qc.invalidateQueries({ queryKey: ["application", appId] });
    },
  });

  async function downloadPdf(tailoredResumeId: string, versionId: string) {
    const { blob, filename } = await webApi.downloadResumeBlob(tailoredResumeId, versionId);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  if (isLoading || !data) return <p className="text-sm text-slate-500">Loading application...</p>;

  const jp = data.job_posting || {};
  const meta = STATUS_META[data.status as ApplicationStatus] || STATUS_META.saved;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${meta.colorClass}`}>
              {meta.label}
            </span>
          </div>
          <h1 className="mt-3 text-2xl font-bold leading-tight break-words">{jp.original_title}</h1>
          <p className="mt-1 text-base font-semibold text-indigo-700 dark:text-indigo-300">{jp.company_name}</p>
          <p className="text-sm text-slate-500 mt-3">
            Profile: {data.profile?.full_name} ({data.profile?.label}) • Platform: {jp.source_platform}
          </p>
          <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-3">
              <div className="flex items-center gap-1.5 uppercase tracking-[0.14em] text-emerald-700">
                <Wallet className="w-3.5 h-3.5" /> Compensation
              </div>
              <div className="mt-1 text-sm font-semibold text-emerald-950">{jp.salary_range || "Not posted"}</div>
            </div>
            <div className="rounded-xl border border-sky-200 bg-sky-50 px-3.5 py-3">
              <div className="flex items-center gap-1.5 uppercase tracking-[0.14em] text-sky-700">
                <Briefcase className="w-3.5 h-3.5" /> Work setup
              </div>
              <div className="mt-1 text-sm font-semibold capitalize text-sky-950">{jp.work_mode || "Not posted"}</div>
            </div>
            <div className="rounded-xl border border-violet-200 bg-violet-50 px-3.5 py-3">
              <div className="flex items-center gap-1.5 uppercase tracking-[0.14em] text-violet-700">
                <MapPin className="w-3.5 h-3.5" /> Work location
              </div>
              <div className="mt-1 text-sm font-semibold text-violet-950">{jp.location || "Not posted"}</div>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={data.status}
            onChange={(e) => updateMut.mutate({ status: e.target.value })}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-xs font-medium"
          >
            {APPLICATION_STATUS_LIST.map((st) => (
              <option key={st} value={st}>
                {STATUS_META[st].label}
              </option>
            ))}
          </select>
          <Link
            href={`/applications/${appId}/interview-prep`}
            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 text-white px-4 py-2 text-xs font-semibold hover:bg-emerald-700"
          >
            <BookOpenCheck className="w-4 h-4" /> Interview Prep Workspace
          </Link>
        </div>
      </div>

      {notice && (
        <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 text-xs text-emerald-700 dark:text-emerald-300 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" /> {notice}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Tailored Resume Versions & JD Snapshot */}
        <div className="lg:col-span-2 space-y-6">
          <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
            <h2 className="text-base font-semibold">Tailored Resume Versions</h2>
            {(data.tailored_resume_versions || []).length === 0 ? (
              <p className="text-xs text-slate-500">No tailored resume versions generated for this application.</p>
            ) : (
              <div className="space-y-2.5">
                {data.tailored_resume_versions.map((v: any) => (
                  <div
                    key={v.id}
                    className={`p-3 rounded-lg border flex flex-wrap items-center justify-between gap-2 ${
                      v.is_submitted
                        ? "border-emerald-500 bg-emerald-50/40 dark:bg-emerald-950/20"
                        : "border-slate-200 dark:border-slate-800"
                    }`}
                  >
                    <div>
                      <div className="text-sm font-semibold flex items-center gap-2">
                        v{v.version_number} ({v.source_type})
                        {v.is_submitted && (
                          <span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-600 text-white">
                            CONFIRMED SUBMITTED
                          </span>
                        )}
                        {v.is_uploaded && !v.is_submitted && (
                          <span className="px-2 py-0.5 rounded-full text-[10px] bg-amber-100 text-amber-800">
                            UPLOADED
                          </span>
                        )}
                      </div>
                      <div className="text-xs text-slate-500 truncate" title={v.download_filename}>
                        {v.download_filename}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => downloadPdf(v.tailored_resume_id, v.id)}
                        className="inline-flex items-center gap-1 text-xs px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700"
                      >
                        <Download className="w-3.5 h-3.5" /> PDF
                      </button>
                      <Link
                        href={`/resumes/${v.tailored_resume_id}`}
                        className="text-xs px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700"
                      >
                        Edit / Diff
                      </Link>
                      {!v.is_submitted && (
                        <button
                          onClick={() => confirmSubMut.mutate(v.id)}
                          className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-indigo-600 text-white hover:bg-indigo-700"
                        >
                          Confirm Submitted
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Saved Job Description Snapshot</h2>
              {jp.original_url && (
                <a
                  href={jp.original_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-xs text-indigo-600 hover:underline"
                >
                  Original Posting ↗
                </a>
              )}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2">
                <div className="uppercase tracking-wide text-emerald-700">Compensation</div>
                <div className="mt-1 font-semibold text-emerald-950">{jp.salary_range || "Not posted"}</div>
              </div>
              <div className="rounded-lg border border-sky-200 bg-sky-50 px-3 py-2">
                <div className="uppercase tracking-wide text-sky-700">Work setup</div>
                <div className="mt-1 font-semibold capitalize text-sky-950">{jp.work_mode || "Not posted"}</div>
              </div>
              <div className="rounded-lg border border-violet-200 bg-violet-50 px-3 py-2">
                <div className="uppercase tracking-wide text-violet-700">Work location</div>
                <div className="mt-1 font-semibold text-violet-950">{jp.location || "Not posted"}</div>
              </div>
            </div>
            <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-slate-700 dark:text-slate-300 max-h-[500px] overflow-y-auto p-3 rounded-lg bg-slate-50 dark:bg-slate-950">
              {data.job_description_snapshot?.cleaned_description}
            </pre>
          </section>
        </div>

        {/* Notes, Recruiter, Schedule Interview, Upload & Status History */}
        <div className="space-y-6">
          <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
            <h2 className="text-sm font-semibold">Notes & Recruiter Info</h2>
            <input
              placeholder="Recruiter Name"
              value={recruiterName}
              onChange={(e) => setRecruiterName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-xs"
            />
            <input
              placeholder="Recruiter Email"
              value={recruiterEmail}
              onChange={(e) => setRecruiterEmail(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-xs"
            />
            <textarea
              rows={4}
              placeholder="Application notes..."
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent p-2.5 text-xs"
            />
            <button
              onClick={() =>
                updateMut.mutate({
                  notes,
                  recruiter_info_json: { name: recruiterName, email: recruiterEmail },
                })
              }
              className="w-full rounded-lg bg-indigo-600 text-white py-2 text-xs font-semibold hover:bg-indigo-700"
            >
              Save Notes
            </button>
          </section>

          <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
            <h2 className="text-sm font-semibold flex items-center gap-1.5">
              <Calendar className="w-4 h-4 text-indigo-500" /> Schedule Interview
            </h2>
            <input
              placeholder="Round Name (e.g., Technical System Design)"
              value={roundName}
              onChange={(e) => setRoundName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-xs"
            />
            <input
              type="datetime-local"
              value={interviewDate}
              onChange={(e) => setInterviewDate(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-xs"
            />
            <button
              disabled={!roundName.trim() || scheduleMut.isPending}
              onClick={() => scheduleMut.mutate()}
              className="w-full rounded-lg border border-indigo-600 text-indigo-600 dark:text-indigo-400 py-1.5 text-xs font-semibold hover:bg-indigo-50 dark:hover:bg-indigo-950"
            >
              Add Interview Round
            </button>
          </section>

          <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-2.5">
            <h2 className="text-sm font-semibold">Upload Events & Timeline</h2>
            {(data.upload_events || []).map((u: any) => (
              <div key={u.id} className="text-xs p-2 rounded bg-slate-50 dark:bg-slate-800/60">
                <span className="font-semibold uppercase">{u.status}</span> via {u.adapter_name} ({formatShortDate(u.uploaded_at)})
              </div>
            ))}
            <ul className="space-y-1.5 text-xs pt-1">
              {(data.status_history || []).map((h: any) => (
                <li key={h.id} className="border-l-2 border-indigo-500 pl-2.5 py-0.5">
                  <div className="font-medium">{h.to_status}</div>
                  {h.note && <div className="text-slate-500">{h.note}</div>}
                  <div className="text-[10px] text-slate-400">{formatShortDate(h.changed_at)}</div>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}

export default function ApplicationDetailPage() {
  return (
    <AppShell>
      <ApplicationDetailView />
    </AppShell>
  );
}
