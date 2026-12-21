"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatShortDate } from "@resumepilot/ui";
import { CheckCircle2, ShieldAlert, Trash2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { useWorkspace } from "@/components/providers";
import { webApi } from "@/lib/api";

function UserSettingsView() {
  const router = useRouter();
  const qc = useQueryClient();
  const { user, refreshWorkspace, signOut } = useWorkspace();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  const { data: sessions = [] } = useQuery({
    queryKey: ["sessions"],
    queryFn: () => webApi.listSessions(),
  });

  const updateMut = useMutation({
    mutationFn: () =>
      webApi.updateMe({
        full_name: fullName,
        current_password: currentPassword || undefined,
        new_password: newPassword || undefined,
      }),
    onSuccess: async () => {
      setErrMsg(null);
      setNotice("User settings updated.");
      setCurrentPassword("");
      setNewPassword("");
      await refreshWorkspace();
    },
    onError: (err) => setErrMsg((err as Error).message),
  });

  const revokeMut = useMutation({
    mutationFn: (id: string) => webApi.revokeSession(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sessions"] }),
  });

  const deleteMut = useMutation({
    mutationFn: () => webApi.deleteMe(),
    onSuccess: async () => {
      await signOut();
      router.push("/login");
    },
  });

  return (
    <div className="space-y-6 max-w-2xl">
      <div>
        <h1 className="text-2xl font-bold">User Settings</h1>
        <p className="text-sm text-slate-500">
          Each user has one workspace. Manage your identity, password, active sessions, and account deletion here.
        </p>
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

      <form
        onSubmit={(e) => {
          e.preventDefault();
          updateMut.mutate();
        }}
        className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4"
      >
        <div>
          <label className="block text-xs font-semibold mb-1">Full Name</label>
          <input
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
          />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-semibold mb-1">Current Password</label>
            <input
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1">New Password</label>
            <input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
            />
          </div>
        </div>
        <button
          type="submit"
          disabled={updateMut.isPending}
          className="rounded-lg bg-indigo-600 text-white px-4 py-2 text-sm font-semibold hover:bg-indigo-700"
        >
          Save Changes
        </button>
      </form>

      <section className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
        <h2 className="text-sm font-semibold">Active Sessions ({sessions.length})</h2>
        <div className="space-y-2">
          {sessions.map((s) => (
            <div
              key={s.id}
              className="flex items-center justify-between p-3 rounded-lg border border-slate-200 dark:border-slate-800 text-xs"
            >
              <div>
                <div className="font-medium truncate max-w-sm">{s.device_info || "Browser / Extension Session"}</div>
                <div className="text-slate-500">
                  IP: {s.ip_address || "unknown"} • Created {formatShortDate(s.created_at)}
                </div>
              </div>
              <button
                onClick={() => revokeMut.mutate(s.id)}
                className="text-rose-600 hover:underline font-medium"
              >
                Revoke
              </button>
            </div>
          ))}
        </div>
      </section>

      <section className="bg-rose-50/70 dark:bg-rose-950/30 rounded-xl border border-rose-200 dark:border-rose-900 p-5 space-y-3">
        <div className="flex items-center gap-2 text-rose-700 dark:text-rose-400 font-semibold text-sm">
          <ShieldAlert className="w-4 h-4" /> Danger Zone
        </div>
        <p className="text-xs text-rose-700/80 dark:text-rose-300">
          Deactivating and deleting your user account revokes all active sessions permanently.
        </p>
        <button
          onClick={() => {
            if (confirm("Are you sure you want to delete your ResumePilot AI user account?")) {
              deleteMut.mutate();
            }
          }}
          className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 text-white px-4 py-2 text-xs font-semibold hover:bg-rose-700"
        >
          <Trash2 className="w-3.5 h-3.5" /> Delete User Account
        </button>
      </section>
    </div>
  );
}

export default function UserSettingsPage() {
  return (
    <AppShell>
      <UserSettingsView />
    </AppShell>
  );
}
