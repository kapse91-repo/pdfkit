"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, HelpCircle, Shield, Sparkles } from "lucide-react";
import { useLocale } from "@/components/LocaleProvider";
import {
  BillingConfig,
  fetchBillingStatus,
  fetchMe,
  getStoredToken,
  UserProfile,
} from "@/lib/api";

export default function PricingPage() {
  const { tr } = useLocale();
  const [billing, setBilling] = useState<BillingConfig | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);

  useEffect(() => {
    void fetchBillingStatus()
      .then((res) => setBilling(res.billing))
      .catch(() => undefined);

    if (getStoredToken()) {
      void fetchMe()
        .then(setUser)
        .catch(() => undefined);
    }
  }, []);

  const inrPrice = billing ? Math.round(billing.pro_price_inr_paise / 100) : 199;
  const usdPrice = billing ? (billing.pro_price_usd_cents / 100).toFixed(0) : "5";

  const freeFeatures = [
    tr("pricing.featAllTools"),
    tr("pricing.featStdFree"),
    tr("pricing.featAiFree"),
    tr("pricing.featBatchFree"),
    tr("pricing.featKeysFree"),
    tr("pricing.featPrivacy"),
  ];

  const proFeatures = [
    tr("pricing.featAllTools"),
    tr("pricing.featStdPro"),
    tr("pricing.featAiPro"),
    tr("pricing.featBatchPro"),
    tr("pricing.featKeysPro"),
    tr("pricing.featPayments"),
  ];

  const faqs = [
    { q: tr("pricing.faq1Q"), a: tr("pricing.faq1A") },
    { q: tr("pricing.faq2Q"), a: tr("pricing.faq2A") },
    { q: tr("pricing.faq3Q"), a: tr("pricing.faq3A") },
  ];

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <div className="mx-auto max-w-2xl text-center">
        <h1 className="text-3xl font-extrabold tracking-tight text-slate-900 sm:text-4xl">
          {tr("pricing.title")}
        </h1>
        <p className="mt-3 text-base text-slate-600">{tr("pricing.subtitle")}</p>
      </div>

      <div className="mt-10 grid gap-6 md:grid-cols-2">
        {/* Free Plan */}
        <div className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-7 shadow-sm">
          <div>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-slate-900">{tr("pricing.freeName")}</h2>
              {user?.plan === "free" && (
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700">
                  {tr("pricing.currentPlanActive")}
                </span>
              )}
            </div>
            <div className="mt-4 flex items-baseline gap-2">
              <span className="text-4xl font-extrabold text-slate-900">
                {tr("pricing.freePrice")}
              </span>
              <span className="text-xs font-medium text-slate-500">
                / {tr("pricing.freePeriod")}
              </span>
            </div>
            <p className="mt-2 text-sm text-slate-600">{tr("pricing.freeDesc")}</p>

            <ul className="mt-6 space-y-3 border-t border-slate-100 pt-6 text-sm text-slate-700">
              {freeFeatures.map((feat) => (
                <li key={feat} className="flex items-start gap-2.5">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                  <span>{feat}</span>
                </li>
              ))}
            </ul>
          </div>

          <Link
            href="/"
            className="mt-8 inline-flex w-full items-center justify-center rounded-xl border border-slate-300 bg-white px-5 py-3 text-sm font-semibold text-slate-800 transition hover:bg-slate-50"
          >
            {tr("pricing.startFree")}
          </Link>
        </div>

        {/* Pro Plan */}
        <div className="relative flex flex-col justify-between rounded-2xl border-2 border-brand-500 bg-gradient-to-b from-rose-50/50 via-white to-white p-7 shadow-md">
          <div>
            <div className="flex items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900">
                <Sparkles className="h-5 w-5 text-brand-500" />
                {tr("pricing.proName")}
              </h2>
              <span className="inline-flex items-center gap-1 rounded-full bg-brand-500 px-3 py-0.5 text-[11px] font-bold uppercase tracking-wide text-white">
                <Shield className="h-3 w-3" />
                {user?.plan === "pro" ? tr("pricing.currentPlanActive") : tr("pricing.proBadge")}
              </span>
            </div>

            <div className="mt-4 flex flex-wrap items-baseline gap-2">
              <span className="text-4xl font-extrabold text-slate-900">₹{inrPrice}</span>
              <span className="text-lg font-semibold text-slate-500">/ ${usdPrice}</span>
              <span className="text-xs font-medium text-slate-500">
                · {tr("pricing.proPeriod")}
              </span>
            </div>
            <p className="mt-2 text-sm text-slate-600">{tr("pricing.proDesc")}</p>

            <ul className="mt-6 space-y-3 border-t border-brand-500/15 pt-6 text-sm text-slate-800">
              {proFeatures.map((feat) => (
                <li key={feat} className="flex items-start gap-2.5">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-brand-500" />
                  <span>{feat}</span>
                </li>
              ))}
            </ul>
          </div>

          <Link
            href="/account"
            className="mt-8 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-brand-500 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-600"
          >
            {user?.plan === "pro" ? tr("profile.manageAccount") : tr("pricing.upgradeNow")}
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </div>

      {/* FAQ */}
      <div className="mt-12 rounded-2xl border border-slate-200 bg-white p-7 shadow-sm">
        <h3 className="flex items-center gap-2 text-lg font-bold text-slate-900">
          <HelpCircle className="h-5 w-5 text-brand-500" />
          {tr("pricing.faqTitle")}
        </h3>
        <div className="mt-5 grid gap-6 md:grid-cols-3">
          {faqs.map((item) => (
            <div key={item.q}>
              <h4 className="text-sm font-semibold text-slate-900">{item.q}</h4>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{item.a}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
