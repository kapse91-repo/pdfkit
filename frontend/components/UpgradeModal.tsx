"use client";

import React from "react";
import Link from "next/link";
import { ArrowRight, Check, Sparkles, X } from "lucide-react";
import { useLocale } from "@/components/LocaleProvider";

export function UpgradeModal({
  open,
  reason,
  onClose,
}: {
  open: boolean;
  reason?: string | null;
  onClose: () => void;
}) {
  const { tr } = useLocale();
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
    >
      <div className="relative w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
        <button
          type="button"
          onClick={onClose}
          aria-label={tr("quota.close")}
          className="absolute right-4 top-4 rounded-lg p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
          <Sparkles className="h-5 w-5" />
        </div>

        <h2 className="mt-4 text-lg font-extrabold text-slate-900">{tr("quota.modalTitle")}</h2>
        <p className="mt-1.5 text-sm text-slate-600">{reason || tr("quota.modalBody")}</p>

        <ul className="mt-4 space-y-2 rounded-xl bg-slate-50 p-3.5 text-xs font-medium text-slate-700">
          <li className="flex items-center gap-2">
            <Check className="h-4 w-4 shrink-0 text-emerald-600" />
            <span>{tr("pricing.featStdPro")}</span>
          </li>
          <li className="flex items-center gap-2">
            <Check className="h-4 w-4 shrink-0 text-emerald-600" />
            <span>{tr("pricing.featAiPro")}</span>
          </li>
          <li className="flex items-center gap-2">
            <Check className="h-4 w-4 shrink-0 text-emerald-600" />
            <span>{tr("pricing.featBatchPro")}</span>
          </li>
        </ul>

        <div className="mt-5 flex flex-col gap-2.5 sm:flex-row">
          <Link
            href="/account"
            onClick={onClose}
            className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-brand-500 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-600"
          >
            {tr("quota.upgradeCta")}
            <ArrowRight className="h-4 w-4" />
          </Link>
          <Link
            href="/pricing"
            onClick={onClose}
            className="inline-flex items-center justify-center rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
          >
            {tr("quota.viewPlans")}
          </Link>
        </div>
      </div>
    </div>
  );
}
