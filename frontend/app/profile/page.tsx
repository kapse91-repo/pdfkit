"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CreditCard, LogOut, Mail, Shield, Sparkles, User } from "lucide-react";
import { useLocale } from "@/components/LocaleProvider";
import {
  fetchMeWithUsage,
  getStoredToken,
  getUserInitials,
  setStoredToken,
  UsageStatus,
  UserProfile,
} from "@/lib/api";

export default function ProfilePage() {
  const { tr } = useLocale();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [usage, setUsage] = useState<UsageStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const loadProfile = useCallback(async () => {
    if (!getStoredToken()) {
      setUser(null);
      setUsage(null);
      setLoading(false);
      return;
    }
    try {
      const data = await fetchMeWithUsage();
      setUser(data.user);
      setUsage(data.usage);
    } catch {
      setUser(null);
      setUsage(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadProfile();
    const onAuthChange = () => {
      void loadProfile();
    };
    window.addEventListener("pdfkit-auth-change", onAuthChange);
    return () => window.removeEventListener("pdfkit-auth-change", onAuthChange);
  }, [loadProfile]);

  const stdPercent = usage
    ? Math.min(100, (usage.standard_used / Math.max(1, usage.standard_limit)) * 100)
    : 0;
  const aiPercent = usage
    ? Math.min(100, (usage.ai_used / Math.max(1, usage.ai_limit)) * 100)
    : 0;

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <div className="mb-6">
        <h1 className="text-2xl font-extrabold tracking-tight text-slate-900 sm:text-3xl">
          {tr("profile.title")}
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">{tr("profile.subtitle")}</p>
      </div>

      {loading ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 shadow-sm">
          {tr("home.loadingTools")}
        </div>
      ) : !user ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-slate-100 text-slate-500">
            <User className="h-7 w-7" />
          </div>
          <p className="mt-4 text-sm font-medium text-slate-700">{tr("profile.notSignedIn")}</p>
          <Link
            href="/account"
            className="mt-5 inline-flex items-center gap-2 rounded-xl bg-brand-500 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-600"
          >
            {tr("profile.goToSignIn")}
          </Link>
        </div>
      ) : (
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-4">
                <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-brand-50 text-xl font-bold text-brand-600 ring-1 ring-brand-500/20">
                  {getUserInitials(user.name, user.email)}
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-bold text-slate-900">
                      {user.name || user.email}
                    </h2>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide ${
                        user.plan === "pro"
                          ? "bg-brand-500 text-white"
                          : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      <Shield className="h-3 w-3" />
                      {user.plan}
                    </span>
                  </div>
                  <p className="mt-1 flex items-center gap-1.5 text-xs text-slate-600">
                    <Mail className="h-3.5 w-3.5 text-slate-400" />
                    {user.email}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Link
                  href="/account"
                  className="inline-flex items-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-brand-600"
                >
                  <CreditCard className="h-3.5 w-3.5" />
                  {tr("profile.manageAccount")}
                </Link>
                <button
                  type="button"
                  onClick={() => setStoredToken(null)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  {tr("account.signOut")}
                </button>
              </div>
            </div>

            <div className="mt-6 grid gap-4 border-t border-slate-100 pt-5 sm:grid-cols-2">
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  {tr("profile.authMethod")}
                </p>
                <p className="mt-1 text-sm font-semibold text-slate-900">
                  {user.auth_provider === "google"
                    ? tr("account.signedInGoogle")
                    : tr("profile.passwordAccount")}
                </p>
              </div>
              <div className="rounded-xl bg-slate-50 p-4">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  {tr("account.currentPlan")}
                </p>
                <p className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                  <Sparkles className="h-3.5 w-3.5 text-brand-500" />
                  {user.limits.name} ({user.limits.daily_runs_label})
                </p>
              </div>
            </div>
          </div>

          {usage && (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900">{tr("account.usageTitle")}</h3>
                <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                  {usage.day}
                </span>
              </div>
              <div className="grid gap-5 sm:grid-cols-2">
                <div>
                  <div className="mb-1.5 flex justify-between text-xs font-medium text-slate-600">
                    <span>{tr("account.standardRuns")}</span>
                    <span className="font-semibold text-slate-900">
                      {usage.standard_used} / {usage.standard_limit}
                    </span>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-brand-500 transition-all"
                      style={{ width: `${stdPercent}%` }}
                    />
                  </div>
                </div>
                <div>
                  <div className="mb-1.5 flex justify-between text-xs font-medium text-slate-600">
                    <span>{tr("account.aiRuns")}</span>
                    <span className="font-semibold text-slate-900">
                      {usage.ai_used} / {usage.ai_limit}
                    </span>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-emerald-500 transition-all"
                      style={{ width: `${aiPercent}%` }}
                    />
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
