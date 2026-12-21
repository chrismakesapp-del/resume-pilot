"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { STATUS_META, formatShortDate } from "@resumepilot/ui";
import type { ApplicationStatus } from "@resumepilot/shared-types";
import { Briefcase, Calendar, FileText, Sparkles, TrendingUp, Users } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { useWorkspace } from "@/components/providers";
import { webApi } from "@/lib/api";

function DashboardOverview() {
  const { activeAccount } = useWorkspace();
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard", activeAccount?.id],
    queryFn: () => webApi.dashboard(activeAccount!.id),
    enabled: !!activeAccount?.id,
  });

  if (!activeAccount) {
    return (
      <div className="p-8 text-center bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800">
        <p className="text-sm text-slate-500">Your workspace is created automatically when you register.</p>
        <Link href="/settings/user" className="inline-block mt-3 text-sm font-medium text-indigo-600 underline">
          Open User Settings
        </Link>
      </div>
    );
  }

  if (isLoading) {
    return <div className="text-sm text-slate-500">Loading workspace overview...</div>;
  }

  if (error) {
    return (
      <div className="p-4 rounded-xl bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 text-sm text-rose-700 dark:text-rose-300">
        Failed to load dashboard: {(error as Error).message}
      </div>
    );
  }

  const kpis = data?.kpis || {};
  const statusDistribution: Record<string, number> = data?.status_distribution || {};
  const upcomingInterviews: Array<Record<string, any>> = data?.upcoming_interviews || [];
  const recentGenerations: Array<Record<string, any>> = data?.recent_generations || [];
  const recentActivity: Array<Record<string, any>> = data?.recent_activity || [];

  const cards = [
    { label: "Total Profiles", value: kpis.total_profiles ?? 0, icon: Users, href: "/profiles" },
    { label: "Generated Resumes", value: kpis.total_generated_resumes ?? 0, icon: FileText, href: "/resumes" },
    { label: "Total Applications", value: kpis.total_applications ?? 0, icon: Briefcase, href: "/applications" },
    { label: "Applications This Week", value: kpis.applications_this_week ?? 0, icon: TrendingUp, href: "/applications" },
    { label: "Upcoming Interviews", value: kpis.upcoming_interviews_count ?? 0, icon: Calendar, href: "/applications" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Dashboard Overview</h1>
          <p className="text-sm text-slate-500">
            Signed in as <span className="font-medium text-slate-800 dark:text-slate-200">{activeAccount.name}</span>
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            href="/profiles"
            className="rounded-lg border border-slate-300 dark:border-slate-700 px-3.5 py-2 text-sm font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            Manage Profiles
          </Link>
          <Link
            href="/resumes"
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 text-white px-4 py-2 text-sm font-semibold hover:bg-indigo-700"
          >
            <Sparkles className="w-4 h-4" /> Tailor Resume
          </Link>
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {cards.map(({ label, value, icon: Icon, href }) => (
          <Link
            key={label}
            href={href}
            className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 hover:border-indigo-400 transition"
          >
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-medium">{label}</span>
              <Icon className="w-4 h-4 text-indigo-500" />
            </div>
            <div className="mt-2 text-2xl font-bold">{value}</div>
          </Link>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Recent Resume Generations */}
        <section className="lg:col-span-2 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold">Recent Resume Generations</h2>
            <Link href="/resumes" className="text-xs font-medium text-indigo-600 hover:underline">
              View all
            </Link>
          </div>
          {recentGenerations.length === 0 ? (
            <p className="text-sm text-slate-500 py-4">
              No confirmed tailored resumes yet. After you apply, click Confirm Application Submitted.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {recentGenerations.map((g) => (
                <div key={g.task_id} className="py-3 flex items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-sm font-semibold truncate">
                      {g.company_name} — {g.job_title}
                    </div>
                    <div className="text-xs text-slate-500">
                      {g.profile_name} • {g.provider}/{g.model} • {formatShortDate(g.created_at)}
                    </div>
                  </div>
                  <div className="flex items-center gap-3 shrink-0">
                    {g.match_score != null && (
                      <span className="text-xs font-semibold text-indigo-600 dark:text-indigo-400">
                        Est. {g.match_score}%
                      </span>
                    )}
                    {g.tailored_resume_id && (
                      <Link
                        href={`/resumes/${g.tailored_resume_id}`}
                        className="text-xs rounded-md border border-slate-300 dark:border-slate-700 px-2.5 py-1 hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        Open
                      </Link>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Application Status Distribution */}
        <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
          <h2 className="text-base font-semibold">Application Status Distribution</h2>
          {Object.keys(statusDistribution).length === 0 ? (
            <p className="text-sm text-slate-500">No confirmed applications yet.</p>
          ) : (
            <div className="space-y-2.5">
              {Object.entries(statusDistribution).map(([st, count]) => {
                const meta = STATUS_META[st as ApplicationStatus] || {
                  label: st,
                  colorClass: "bg-slate-100 text-slate-700",
                };
                const total = Math.max(1, kpis.total_applications || 1);
                const pct = Math.round((count / total) * 100);
                return (
                  <div key={st} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className={`px-2 py-0.5 rounded-full font-medium ${meta.colorClass}`}>
                        {meta.label}
                      </span>
                      <span className="font-semibold">
                        {count} ({pct}%)
                      </span>
                    </div>
                    <div className="h-1.5 w-full rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                      <div className="h-1.5 bg-indigo-500 rounded-full" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>

      {/* Upcoming Interviews & Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <h2 className="text-base font-semibold">Upcoming Interviews</h2>
          {upcomingInterviews.length === 0 ? (
            <p className="text-sm text-slate-500">No interviews scheduled yet.</p>
          ) : (
            <div className="space-y-2">
              {upcomingInterviews.map((iv) => (
                <Link
                  key={iv.id}
                  href={`/applications/${iv.application_id}/interview-prep`}
                  className="flex items-center justify-between p-3 rounded-lg border border-slate-200 dark:border-slate-800 hover:border-indigo-400"
                >
                  <div>
                    <div className="text-sm font-semibold">
                      {iv.company_name} — {iv.job_title}
                    </div>
                    <div className="text-xs text-slate-500">{iv.round_name}</div>
                  </div>
                  <span className="text-xs font-medium text-indigo-600">
                    {formatShortDate(iv.scheduled_at)}
                  </span>
                </Link>
              ))}
            </div>
          )}
        </section>

        <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <h2 className="text-base font-semibold">Recent Activity</h2>
          {recentActivity.length === 0 ? (
            <p className="text-sm text-slate-500">No audit events recorded yet.</p>
          ) : (
            <ul className="space-y-2 text-xs">
              {recentActivity.map((ev) => (
                <li
                  key={ev.id}
                  className="flex items-center justify-between py-1.5 border-b border-slate-100 dark:border-slate-800 last:border-0"
                >
                  <span className="font-mono text-slate-700 dark:text-slate-300">{ev.action}</span>
                  <span className="text-slate-500">{formatShortDate(ev.created_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

export default function HomePage() {
  return (
    <AppShell>
      <DashboardOverview />
    </AppShell>
  );
}
