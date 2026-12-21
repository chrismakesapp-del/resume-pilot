"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatShortDate } from "@resumepilot/ui";
import { CheckCircle2, Trash2, Upload } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { webApi } from "@/lib/api";

function ProfileDetailView() {
  const params = useParams<{ id: string }>();
  const profileId = params.id;
  const qc = useQueryClient();

  const { data: profile, isLoading } = useQuery({
    queryKey: ["profile", profileId],
    queryFn: () => webApi.getProfile(profileId),
    enabled: !!profileId,
  });

  const primaryResumeId = profile?.active_primary_resume?.id;
  const { data: versions = [] } = useQuery({
    queryKey: ["primary-resume-versions", primaryResumeId],
    queryFn: () => webApi.listPrimaryResumeVersions(primaryResumeId!),
    enabled: !!primaryResumeId,
  });

  const [structuredText, setStructuredText] = useState("");
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    const activeJson = profile?.active_primary_resume?.active_version?.structured_json;
    if (activeJson) {
      setStructuredText(JSON.stringify(activeJson, null, 2));
    }
  }, [profile]);

  const uploadMut = useMutation({
    mutationFn: (file: File) => webApi.uploadPrimaryResume(profileId, file),
    onSuccess: () => {
      setUploadError(null);
      setNotice("Primary resume uploaded and parsed. Review the extracted content if needed.");
      qc.invalidateQueries({ queryKey: ["profile", profileId] });
      qc.invalidateQueries({ queryKey: ["primary-resume-versions"] });
    },
    onError: (err) => setUploadError((err as Error).message),
  });

  const confirmMut = useMutation({
    mutationFn: () => {
      const parsed = JSON.parse(structuredText);
      return webApi.confirmPrimaryResumeVersion(
        primaryResumeId!,
        profile!.active_primary_resume!.active_version_id!,
        parsed
      );
    },
    onSuccess: () => {
      setNotice("Structured resume saved as a new version.");
      qc.invalidateQueries({ queryKey: ["profile", profileId] });
      qc.invalidateQueries({ queryKey: ["primary-resume-versions"] });
    },
    onError: (err) => setUploadError((err as Error).message),
  });

  const activateMut = useMutation({
    mutationFn: (versionId: string) => webApi.activatePrimaryResumeVersion(primaryResumeId!, versionId),
    onSuccess: () => {
      setNotice("Activated selected primary resume version.");
      qc.invalidateQueries({ queryKey: ["profile", profileId] });
      qc.invalidateQueries({ queryKey: ["primary-resume-versions"] });
    },
  });

  const deleteVersionMut = useMutation({
    mutationFn: (versionId: string) => webApi.deletePrimaryResumeVersion(primaryResumeId!, versionId),
    onSuccess: () => {
      setUploadError(null);
      setNotice("Deleted the selected resume version.");
      qc.invalidateQueries({ queryKey: ["profile", profileId] });
      qc.invalidateQueries({ queryKey: ["primary-resume-versions"] });
    },
    onError: (err) => setUploadError((err as Error).message),
  });

  const deleteOlderMut = useMutation({
    mutationFn: () => webApi.deleteOlderPrimaryResumeVersions(primaryResumeId!),
    onSuccess: () => {
      setUploadError(null);
      setNotice("Deleted older resume versions.");
      qc.invalidateQueries({ queryKey: ["profile", profileId] });
      qc.invalidateQueries({ queryKey: ["primary-resume-versions"] });
    },
    onError: (err) => setUploadError((err as Error).message),
  });

  if (isLoading || !profile) return <p className="text-sm text-slate-500">Loading profile...</p>;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">
          {profile.label} — {profile.full_name}
        </h1>
        <p className="text-sm text-slate-500">
          {profile.email} {profile.location ? `• ${profile.location}` : ""} • Preferred length:{" "}
          {profile.preferred_length}
        </p>
      </div>

      {uploadError && (
        <div className="p-3 rounded-lg bg-rose-50 dark:bg-rose-950/60 border border-rose-200 dark:border-rose-800 text-xs text-rose-700 dark:text-rose-300">
          {uploadError}
        </div>
      )}
      {notice && (
        <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 text-xs text-emerald-700 dark:text-emerald-300 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" /> {notice}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="lg:col-span-2 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold">Primary Resume</h2>
              <p className="text-xs text-slate-500">
                Upload a PDF or DOCX. Tailored resumes keep this layout. Each upload creates a new version.
              </p>
            </div>
            <label className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 text-white px-4 py-2 text-xs font-semibold cursor-pointer hover:bg-indigo-700">
              <Upload className="w-4 h-4" />
              {uploadMut.isPending ? "Parsing..." : "Upload PDF / DOCX"}
              <input
                type="file"
                accept=".pdf,.docx"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) uploadMut.mutate(file);
                }}
              />
            </label>
          </div>

          {structuredText ? (
            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-600 dark:text-slate-400">
                Extracted resume content
              </label>
              <textarea
                rows={16}
                value={structuredText}
                onChange={(e) => setStructuredText(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 p-3 font-mono text-xs"
              />
              <button
                onClick={() => confirmMut.mutate()}
                disabled={confirmMut.isPending}
                className="rounded-lg bg-emerald-600 text-white px-4 py-2 text-xs font-semibold hover:bg-emerald-700"
              >
                {confirmMut.isPending ? "Saving..." : "Save corrections"}
              </button>
            </div>
          ) : (
            <div className="p-8 text-center border border-dashed border-slate-300 dark:border-slate-700 rounded-xl text-sm text-slate-500">
              Upload a PDF or DOCX resume to start tailoring.
            </div>
          )}
        </section>

        <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-semibold">Version History</h2>
            {versions.length > 1 && (
              <button
                onClick={() => {
                  if (window.confirm("Delete older primary resume versions and keep the active one?")) {
                    deleteOlderMut.mutate();
                  }
                }}
                disabled={deleteOlderMut.isPending}
                className="text-[10px] font-semibold text-rose-600 hover:underline"
              >
                {deleteOlderMut.isPending ? "Deleting..." : "Delete older versions"}
              </button>
            )}
          </div>
          {versions.length === 0 ? (
            <p className="text-xs text-slate-500">No versions uploaded yet.</p>
          ) : (
            <div className="space-y-2">
              {versions.map((ver) => {
                const isActive = profile.active_primary_resume?.active_version_id === ver.id;
                return (
                  <div
                    key={ver.id}
                    className={`p-3 rounded-lg border text-xs space-y-1 ${
                      isActive
                        ? "border-indigo-500 bg-indigo-50/50 dark:bg-indigo-950/30"
                        : "border-slate-200 dark:border-slate-800"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">
                        v{ver.version_number} — {ver.original_filename}
                      </span>
                      <div className="flex items-center gap-2">
                        {isActive ? (
                          <span className="text-[10px] font-semibold text-indigo-600">Active</span>
                        ) : (
                          <button
                            onClick={() => activateMut.mutate(ver.id)}
                            className="text-[10px] font-semibold text-indigo-600 underline"
                          >
                            Activate
                          </button>
                        )}
                        {versions.length > 1 && (
                          <button
                            onClick={() => {
                              if (window.confirm(`Delete primary resume version v${ver.version_number}?`)) {
                                deleteVersionMut.mutate(ver.id);
                              }
                            }}
                            disabled={deleteVersionMut.isPending}
                            className="p-1 text-slate-400 hover:text-rose-600"
                            title="Delete version"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {ver.is_confirmed ? "Confirmed" : "Draft"} • {formatShortDate(ver.created_at)}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

export default function ProfileDetailPage() {
  return (
    <AppShell>
      <ProfileDetailView />
    </AppShell>
  );
}
