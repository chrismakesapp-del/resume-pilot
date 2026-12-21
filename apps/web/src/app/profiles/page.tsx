"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, FileCheck2, Plus, Star, Trash2, UploadCloud } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { useWorkspace } from "@/components/providers";
import { webApi } from "@/lib/api";

function ProfilesView() {
  const qc = useQueryClient();
  const { activeAccount } = useWorkspace();
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({
    label: "",
    full_name: "",
    email: "",
    phone: "",
    location: "",
    headline: "",
    preferred_length: "2-page",
  });

  const { data: profiles = [], isLoading } = useQuery({
    queryKey: ["profiles", activeAccount?.id],
    queryFn: () => webApi.listProfiles(activeAccount!.id, true),
    enabled: !!activeAccount?.id,
  });

  const createMut = useMutation({
    mutationFn: () => webApi.createProfile(activeAccount!.id, form),
    onSuccess: () => {
      setShowForm(false);
      setForm({
        label: "",
        full_name: "",
        email: "",
        phone: "",
        location: "",
        headline: "",
        preferred_length: "2-page",
      });
      qc.invalidateQueries({ queryKey: ["profiles", activeAccount?.id] });
    },
  });

  const dupMut = useMutation({
    mutationFn: (id: string) => webApi.duplicateProfile(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["profiles", activeAccount?.id] }),
  });

  const defaultMut = useMutation({
    mutationFn: (id: string) => webApi.updateProfile(id, { is_default: true }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["profiles", activeAccount?.id] }),
  });

  const deleteMut = useMutation({
    mutationFn: (id: string) => webApi.deleteProfile(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["profiles", activeAccount?.id] }),
  });

  if (!activeAccount) return <p className="text-sm text-slate-500">Select an account first.</p>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Professional Profiles & Primary Resumes</h1>
          <p className="text-sm text-slate-500">
            Keep distinct career tracks or candidates completely isolated with independent primary resumes.
          </p>
        </div>
        <button
          onClick={() => setShowForm((s) => !s)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 text-white px-4 py-2 text-sm font-semibold hover:bg-indigo-700"
        >
          <Plus className="w-4 h-4" /> New Profile
        </button>
      </div>

      {showForm && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createMut.mutate();
          }}
          className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4"
        >
          <h2 className="text-sm font-semibold">Create Professional Profile</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input
              required
              placeholder="Profile Label (e.g., AI Platform Engineer)"
              value={form.label}
              onChange={(e) => setForm({ ...form, label: e.target.value })}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Full Name"
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
            <input
              required
              type="email"
              placeholder="Contact Email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
            <input
              placeholder="Location (e.g., Austin, TX)"
              value={form.location}
              onChange={(e) => setForm({ ...form, location: e.target.value })}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
            <input
              placeholder="Professional Headline"
              value={form.headline}
              onChange={(e) => setForm({ ...form, headline: e.target.value })}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
            <select
              value={form.preferred_length}
              onChange={(e) => setForm({ ...form, preferred_length: e.target.value })}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm"
            >
              <option value="2-page">Preferred Length: 2 Pages</option>
              <option value="3-page">Preferred Length: 3 Pages</option>
            </select>
          </div>
          {createMut.error && (
            <p className="text-xs text-rose-600">{(createMut.error as Error).message}</p>
          )}
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="px-3.5 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createMut.isPending}
              className="px-4 py-2 text-sm font-semibold rounded-lg bg-indigo-600 text-white hover:bg-indigo-700"
            >
              {createMut.isPending ? "Creating..." : "Create Profile"}
            </button>
          </div>
        </form>
      )}

      {isLoading ? (
        <p className="text-sm text-slate-500">Loading profiles...</p>
      ) : profiles.length === 0 ? (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-10 text-center space-y-2">
          <p className="text-sm text-slate-500">No profiles in this account yet.</p>
          <button
            onClick={() => setShowForm(true)}
            className="text-sm font-medium text-indigo-600 hover:underline"
          >
            Create your first professional profile
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {profiles.map((prof) => {
            const activeVer = prof.active_primary_resume?.active_version;
            return (
              <div
                key={prof.id}
                className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-semibold text-base">{prof.label}</h3>
                      {prof.is_default && (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                          Default
                        </span>
                      )}
                    </div>
                    <p className="text-sm text-slate-700 dark:text-slate-300">
                      {prof.full_name} • {prof.email}
                    </p>
                    {prof.headline && <p className="text-xs text-slate-500 mt-0.5">{prof.headline}</p>}
                  </div>
                </div>

                <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between text-xs">
                  {activeVer ? (
                    <span className="inline-flex items-center gap-1.5 text-emerald-700 dark:text-emerald-400 font-medium">
                      <FileCheck2 className="w-4 h-4" />
                      Primary Resume v{activeVer.version_number} ({activeVer.original_filename})
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 text-amber-700 dark:text-amber-400">
                      <UploadCloud className="w-4 h-4" />
                      No primary resume uploaded
                    </span>
                  )}
                  <Link
                    href={`/profiles/${prof.id}`}
                    className="font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
                  >
                    Manage →
                  </Link>
                </div>

                <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
                  <Link
                    href={`/profiles/${prof.id}`}
                    className="text-xs font-medium px-3 py-1.5 rounded-lg bg-indigo-600 text-white hover:bg-indigo-700"
                  >
                    Edit & Upload Resume
                  </Link>
                  {!prof.is_default && (
                    <button
                      onClick={() => defaultMut.mutate(prof.id)}
                      className="inline-flex items-center gap-1 text-xs px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700"
                    >
                      <Star className="w-3.5 h-3.5" /> Set Default
                    </button>
                  )}
                  <button
                    onClick={() => dupMut.mutate(prof.id)}
                    className="inline-flex items-center gap-1 text-xs px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700"
                  >
                    <Copy className="w-3.5 h-3.5" /> Duplicate
                  </button>
                  <button
                    onClick={() => {
                      if (confirm(`Delete profile "${prof.label}"?`)) deleteMut.mutate(prof.id);
                    }}
                    className="inline-flex items-center gap-1 text-xs px-2.5 py-1.5 rounded-lg border border-rose-200 text-rose-600 dark:border-rose-900"
                  >
                    <Trash2 className="w-3.5 h-3.5" /> Delete
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function ProfilesPage() {
  return (
    <AppShell>
      <ProfilesView />
    </AppShell>
  );
}
