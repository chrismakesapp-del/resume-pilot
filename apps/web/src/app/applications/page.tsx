"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ApplicationStatus } from "@resumepilot/shared-types";
import { STATUS_META, formatShortDate } from "@resumepilot/ui";
import { Columns3, Search, Table2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { useWorkspace } from "@/components/providers";
import { webApi } from "@/lib/api";

const TRACKED_STATUSES: ApplicationStatus[] = [
  "applied",
  "interview_scheduled",
  "interviewing",
  "offer_received",
  "rejected",
  "withdrawn",
  "archived",
];

const KANBAN_COLUMNS: ApplicationStatus[] = TRACKED_STATUSES;

function ApplicationsTrackerView() {
  const qc = useQueryClient();
  const { activeAccount } = useWorkspace();
  const [view, setView] = useState<"table" | "kanban">("table");
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [profileFilter, setProfileFilter] = useState("");

  const { data: profiles = [] } = useQuery({
    queryKey: ["profiles", activeAccount?.id],
    queryFn: () => webApi.listProfiles(activeAccount!.id),
    enabled: !!activeAccount?.id,
  });

  const { data, isLoading } = useQuery({
    queryKey: ["applications", activeAccount?.id, q, statusFilter, profileFilter],
    queryFn: () =>
      webApi.listApplications({
        account_id: activeAccount!.id,
        q: q || undefined,
        status: statusFilter || undefined,
        profile_id: profileFilter || undefined,
      }),
    enabled: !!activeAccount?.id,
  });

  const statusMut = useMutation({
    mutationFn: ({ id, status }: { id: string; status: ApplicationStatus }) =>
      webApi.updateApplication(id, { status }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["applications"] }),
  });

  if (!activeAccount) return <p className="text-sm text-slate-500">Select an account first.</p>;

  const items = data?.items || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Application Tracker</h1>
          <p className="text-sm text-slate-500">
            Applications appear here after you click Confirm Application Submitted. Job descriptions and tailored resumes stay available separately.
          </p>
        </div>
        <div className="inline-flex rounded-lg border border-slate-300 dark:border-slate-700 overflow-hidden bg-white dark:bg-slate-900">
          <button
            onClick={() => setView("table")}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium ${
              view === "table" ? "bg-indigo-600 text-white" : "text-slate-600 dark:text-slate-300"
            }`}
          >
            <Table2 className="w-3.5 h-3.5" /> Table
          </button>
          <button
            onClick={() => setView("kanban")}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium ${
              view === "kanban" ? "bg-indigo-600 text-white" : "text-slate-600 dark:text-slate-300"
            }`}
          >
            <Columns3 className="w-3.5 h-3.5" /> Kanban
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
        <div className="md:col-span-2 relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search company, job title, candidate, skills, or JD keywords..."
            className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 pl-9 pr-3 py-2 text-sm"
          />
        </div>
        <select
          value={profileFilter}
          onChange={(e) => setProfileFilter(e.target.value)}
          className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All Profiles</option>
          {profiles.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label} ({p.full_name})
            </option>
          ))}
        </select>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All Statuses</option>
          {TRACKED_STATUSES.map((st) => (
            <option key={st} value={st}>
              {STATUS_META[st].label}
            </option>
          ))}
        </select>
      </div>

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading applications...</p>
      ) : items.length === 0 ? (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-10 text-center text-sm text-slate-500">
          No confirmed applications yet. After you apply, click Confirm Application Submitted.
        </div>
      ) : view === "table" ? (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 dark:border-slate-800 text-xs uppercase text-slate-500">
              <tr>
                <th className="py-3 px-4">Role</th>
                <th className="py-3 px-4">Profile</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Match Est.</th>
                <th className="py-3 px-4">Versions</th>
                <th className="py-3 px-4">Updated</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {items.map((app) => {
                const meta = STATUS_META[app.status] || STATUS_META.saved;
                return (
                  <tr key={app.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                    <td className="py-3 px-4">
                      <Link href={`/applications/${app.id}`} className="font-semibold hover:text-indigo-600">
                        {app.job_title}
                      </Link>
                      <div className="text-xs text-slate-500">{app.company_name}</div>
                      <div className="mt-1 flex flex-wrap gap-1.5 text-[11px]">
                        {app.work_mode && (
                          <span className="rounded-full bg-sky-50 px-2 py-0.5 font-medium capitalize text-sky-800">
                            {app.work_mode}
                          </span>
                        )}
                        {app.location && (
                          <span className="rounded-full bg-violet-50 px-2 py-0.5 font-medium text-violet-800">
                            {app.location}
                          </span>
                        )}
                        {app.salary_range && (
                          <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-800">
                            {app.salary_range}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-4 text-xs">
                      <div className="font-medium">{app.profile_name}</div>
                      <div className="text-slate-500">{app.profile_label}</div>
                    </td>
                    <td className="py-3 px-4">
                      <select
                        value={app.status}
                        onChange={(e) =>
                          statusMut.mutate({ id: app.id, status: e.target.value as ApplicationStatus })
                        }
                        className={`rounded-full px-2.5 py-1 text-xs font-medium border-0 ${meta.colorClass}`}
                      >
                        {TRACKED_STATUSES.map((st) => (
                          <option key={st} value={st}>
                            {STATUS_META[st].label}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="py-3 px-4 text-xs font-semibold">
                      {app.match_score != null ? `${app.match_score}%` : "—"}
                    </td>
                    <td className="py-3 px-4 text-xs">{app.resume_versions_count}</td>
                    <td className="py-3 px-4 text-xs text-slate-500">{formatShortDate(app.updated_at)}</td>
                    <td className="py-3 px-4 text-right space-x-2">
                      <Link
                        href={`/applications/${app.id}`}
                        className="text-xs font-medium text-indigo-600 hover:underline"
                      >
                        Details
                      </Link>
                      <Link
                        href={`/applications/${app.id}/interview-prep`}
                        className="text-xs font-medium text-emerald-600 hover:underline"
                      >
                        Interview Prep
                      </Link>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="flex gap-4 overflow-x-auto pb-4">
          {KANBAN_COLUMNS.map((colStatus) => {
            const colItems = items.filter((i) => i.status === colStatus);
            const meta = STATUS_META[colStatus];
            return (
              <div
                key={colStatus}
                className="w-72 shrink-0 bg-slate-100/80 dark:bg-slate-900/70 rounded-xl border border-slate-200 dark:border-slate-800 p-3 space-y-2.5"
              >
                <div className="flex items-center justify-between">
                  <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${meta.colorClass}`}>
                    {meta.label}
                  </span>
                  <span className="text-xs font-semibold text-slate-500">{colItems.length}</span>
                </div>
                <div className="space-y-2">
                  {colItems.map((app) => (
                    <Link
                      key={app.id}
                      href={`/applications/${app.id}`}
                      className="block bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-800 p-3 hover:border-indigo-400 space-y-1.5"
                    >
                      <div className="text-sm font-semibold leading-snug">{app.job_title}</div>
                      <div className="text-xs text-indigo-700 dark:text-indigo-300">{app.company_name}</div>
                      <div className="flex flex-wrap gap-1 text-[10px] text-slate-500">
                        {app.work_mode && <span className="capitalize">{app.work_mode}</span>}
                        {app.location && <span>{app.location}</span>}
                        {app.salary_range && <span>{app.salary_range}</span>}
                      </div>
                      <div className="flex items-center justify-between text-[11px] text-slate-500 pt-1">
                        <span>{app.profile_name}</span>
                        <span>{app.match_score != null ? `Est. ${app.match_score}%` : "—"}</span>
                      </div>
                    </Link>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function ApplicationsPage() {
  return (
    <AppShell>
      <ApplicationsTrackerView />
    </AppShell>
  );
}
