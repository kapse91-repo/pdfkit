"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronDown, CreditCard, FileText, LogOut, Shield, User } from "lucide-react";
import { useLocale } from "@/components/LocaleProvider";
import {
  fetchMeWithUsage,
  getStoredToken,
  getUserInitials,
  setStoredToken,
  UsageStatus,
  UserProfile,
} from "@/lib/api";

export function Navbar() {
  const { tr } = useLocale();
  const pathname = usePathname();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [usage, setUsage] = useState<UsageStatus | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  const syncProfile = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      setUsage(null);
      return;
    }
    try {
      const data = await fetchMeWithUsage();
      setUser(data.user);
      setUsage(data.usage);
    } catch {
      setUser(null);
      setUsage(null);
    }
  }, []);

  useEffect(() => {
    void syncProfile();
    const onAuthChange = () => {
      void syncProfile();
    };
    window.addEventListener("pdfkit-auth-change", onAuthChange);
    window.addEventListener("storage", onAuthChange);
    return () => {
      window.removeEventListener("pdfkit-auth-change", onAuthChange);
      window.removeEventListener("storage", onAuthChange);
    };
  }, [syncProfile]);

  useEffect(() => {
    setMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!menuOpen) return;
    const onPointerDown = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    return () => document.removeEventListener("mousedown", onPointerDown);
  }, [menuOpen]);

  const navLinkClass = (active: boolean) =>
    `rounded-lg px-2.5 py-1.5 text-sm font-medium transition ${
      active
        ? "bg-brand-50 text-brand-600"
        : "text-slate-700 hover:bg-slate-100"
    }`;

  const shortName = user
    ? (user.name?.trim().split(/\s+/)[0] || user.email.split("@")[0] || tr("nav.profile"))
    : tr("nav.profile");

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500 text-white shadow-sm">
            <FileText className="h-5 w-5" />
          </span>
          <div>
            <span className="text-lg font-bold tracking-tight text-slate-900">
              {tr("app.name")}
            </span>
            <p className="hidden text-xs text-slate-500 sm:block">
              {tr("app.tagline")}
            </p>
          </div>
        </Link>

        <nav className="flex items-center gap-1 sm:gap-2">
          <Link href="/" className={navLinkClass(pathname === "/")}>
            {tr("nav.allTools")}
          </Link>
          <Link href="/batch" className={navLinkClass(pathname.startsWith("/batch"))}>
            {tr("nav.batch")}
          </Link>
          <Link href="/pricing" className={navLinkClass(pathname.startsWith("/pricing"))}>
            {tr("nav.pricing")}
          </Link>
          <Link href="/account" className={navLinkClass(pathname.startsWith("/account"))}>
            {tr("nav.account")}
          </Link>

          {/* Profile Section right next to Account */}
          <div className="relative pl-1" ref={menuRef}>
            {user ? (
              <>
                <button
                  type="button"
                  onClick={() => setMenuOpen((prev) => !prev)}
                  aria-expanded={menuOpen}
                  aria-haspopup="menu"
                  className={`inline-flex items-center gap-2 rounded-xl border px-2.5 py-1.5 text-sm font-medium transition ${
                    pathname.startsWith("/profile") || menuOpen
                      ? "border-brand-500/40 bg-brand-50/70 text-brand-700"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <span className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-500 text-[11px] font-bold text-white">
                    {getUserInitials(user.name, user.email)}
                  </span>
                  <span className="hidden max-w-[100px] truncate sm:inline">{shortName}</span>
                  <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
                </button>

                {menuOpen && (
                  <div
                    role="menu"
                    className="absolute right-0 mt-2 w-64 rounded-2xl border border-slate-200 bg-white p-3 shadow-lg"
                  >
                    <div className="border-b border-slate-100 pb-3">
                      <div className="flex items-center justify-between gap-2">
                        <p className="truncate text-sm font-bold text-slate-900">
                          {user.name || user.email}
                        </p>
                        <span
                          className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                            user.plan === "pro"
                              ? "bg-brand-500 text-white"
                              : "bg-slate-100 text-slate-700"
                          }`}
                        >
                          <Shield className="h-2.5 w-2.5" />
                          {user.plan}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-xs text-slate-500">{user.email}</p>
                      {usage && (
                        <div className="mt-2.5 flex justify-between rounded-lg bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-600">
                          <span>
                            {tr("account.standardRuns")}:{" "}
                            <strong className="text-slate-900">
                              {usage.standard_used}/{usage.standard_limit}
                            </strong>
                          </span>
                          <span>
                            {tr("account.aiRuns")}:{" "}
                            <strong className="text-slate-900">
                              {usage.ai_used}/{usage.ai_limit}
                            </strong>
                          </span>
                        </div>
                      )}
                    </div>

                    <div className="mt-2 space-y-1">
                      <Link
                        href="/profile"
                        className="flex items-center gap-2 rounded-xl px-2.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
                      >
                        <User className="h-3.5 w-3.5 text-brand-500" />
                        {tr("profile.viewProfile")}
                      </Link>
                      <Link
                        href="/account"
                        className="flex items-center gap-2 rounded-xl px-2.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
                      >
                        <CreditCard className="h-3.5 w-3.5 text-brand-500" />
                        {tr("profile.manageAccount")}
                      </Link>
                      <button
                        type="button"
                        onClick={() => {
                          setStoredToken(null);
                          setMenuOpen(false);
                        }}
                        className="flex w-full items-center gap-2 rounded-xl px-2.5 py-2 text-left text-xs font-semibold text-red-600 transition hover:bg-red-50"
                      >
                        <LogOut className="h-3.5 w-3.5" />
                        {tr("account.signOut")}
                      </button>
                    </div>
                  </div>
                )}
              </>
            ) : (
              <Link
                href="/profile"
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-sm font-medium transition ${
                  pathname.startsWith("/profile")
                    ? "border-brand-500/40 bg-brand-50 text-brand-600"
                    : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                <User className="h-3.5 w-3.5 text-slate-500" />
                <span>{tr("nav.profile")}</span>
              </Link>
            )}
          </div>
        </nav>
      </div>
    </header>
  );
}
