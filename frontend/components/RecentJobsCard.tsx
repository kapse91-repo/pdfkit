"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Clock, Download, FileCheck2, X } from "lucide-react";
import { useLocale } from "@/components/LocaleProvider";
import { getDownloadUrl } from "@/lib/api";
import {
  clearRecentJobs,
  formatRemainingMs,
  getRecentJobs,
  RecentJobEntry,
  removeRecentJob,
} from "@/lib/recentJobs";

export function RecentJobsCard({ compact = false }: { compact?: boolean }) {
  const { tr } = useLocale();
  const [items, setItems] = useState<RecentJobEntry[]>([]);
  const [now, setNow] = useState<number>(() => Date.now());

  useEffect(() => {
    const sync = () => {
      setNow(Date.now());
      setItems(getRecentJobs());
    };
    sync();

    window.addEventListener("pdfkit-recent-jobs-change", sync);
    window.addEventListener("storage", sync);
    const interval = window.setInterval(sync, 1000);
    return () => {
      window.removeEventListener("pdfkit-recent-jobs-change", sync);
      window.removeEventListener("storage", sync);
      window.clearInterval(interval);
    };
  }, []);

  if (items.length === 0) return null;

  const visibleItems = compact ? items.slice(0, 3) : items.slice(0, 6);

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <Clock className="h-4 w-4 text-brand-500" />
            {tr("recent.title")}
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">{tr("recent.subtitle")}</p>
        </div>
        <button
          type="button"
          onClick={() => clearRecentJobs()}
          className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-50"
        >
          {tr("recent.clearAll")}
        </button>
      </div>

      <ul className="divide-y divide-slate-100 rounded-xl border border-slate-100 bg-slate-50/50">
        {visibleItems.map((item) => {
          const remaining = formatRemainingMs(item.expiresAt - now);
          const href = item.slug === "batch" ? "/batch" : `/tools/${item.slug}`;
          return (
            <li
              key={item.jobId}
              className="flex flex-wrap items-center justify-between gap-3 px-3.5 py-2.5 text-xs"
            >
              <div className="flex min-w-0 items-center gap-2.5">
                <FileCheck2 className="h-4 w-4 shrink-0 text-emerald-600" />
                <div className="min-w-0">
                  <p className="truncate font-semibold text-slate-900">
                    {item.outputFilename}
                  </p>
                  <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                    <Link href={href} className="font-medium text-brand-600 hover:underline">
                      {item.toolTitle}
                    </Link>
                    <span>·</span>
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
                      <Clock className="h-2.5 w-2.5" />
                      {tr("recent.expiresIn", { time: remaining })}
                    </span>
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-1.5">
                <a
                  href={getDownloadUrl(item.jobId)}
                  download={item.outputFilename}
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 font-semibold text-white transition hover:bg-emerald-700"
                >
                  <Download className="h-3.5 w-3.5" />
                  {tr("recent.download")}
                </a>
                <button
                  type="button"
                  onClick={() => removeRecentJob(item.jobId)}
                  aria-label={tr("quota.close")}
                  className="rounded-lg p-1 text-slate-400 transition hover:bg-slate-200/70 hover:text-slate-700"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
