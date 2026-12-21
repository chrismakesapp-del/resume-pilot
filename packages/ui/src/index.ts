import type { ApplicationStatus } from "@resumepilot/shared-types";

export function cn(...classes: Array<string | false | null | undefined>): string {
  return classes.filter(Boolean).join(" ");
}

export const STATUS_META: Record<
  ApplicationStatus,
  { label: string; colorClass: string }
> = {
  saved: { label: "Saved", colorClass: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300" },
  resume_generated: { label: "Resume Generated", colorClass: "bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300" },
  resume_uploaded: { label: "Resume Uploaded", colorClass: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300" },
  applied: { label: "Applied", colorClass: "bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300" },
  interview_scheduled: { label: "Interview Scheduled", colorClass: "bg-purple-100 text-purple-700 dark:bg-purple-950 dark:text-purple-300" },
  interviewing: { label: "Interviewing", colorClass: "bg-violet-100 text-violet-700 dark:bg-violet-950 dark:text-violet-300" },
  offer_received: { label: "Offer Received", colorClass: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300" },
  rejected: { label: "Rejected", colorClass: "bg-rose-100 text-rose-700 dark:bg-rose-950 dark:text-rose-300" },
  withdrawn: { label: "Withdrawn", colorClass: "bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300" },
  archived: { label: "Archived", colorClass: "bg-zinc-100 text-zinc-500 dark:bg-zinc-900 dark:text-zinc-400" },
};

export function formatShortDate(iso?: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  } catch {
    return iso;
  }
}

export function matchScoreColor(score?: number | null): string {
  if (score == null) return "text-slate-500";
  if (score >= 80) return "text-emerald-600 dark:text-emerald-400";
  if (score >= 60) return "text-amber-600 dark:text-amber-400";
  return "text-rose-600 dark:text-rose-400";
}
