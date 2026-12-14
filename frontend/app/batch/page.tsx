"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Download, FileUp, Loader2, Plus, Trash2, XCircle } from "lucide-react";
import { useLocale } from "@/components/LocaleProvider";
import { RecentJobsCard } from "@/components/RecentJobsCard";
import { UpgradeModal } from "@/components/UpgradeModal";
import {
  fetchJobStatus,
  fetchTools,
  getDownloadUrl,
  isUpgradeRequiredError,
  JobStatusResponse,
  runBatch,
  ToolMetadata,
} from "@/lib/api";
import { recordRecentJob } from "@/lib/recentJobs";

interface BatchStepState {
  slug: string;
  options: Record<string, string | number | boolean | null>;
}

function defaultOptsForTool(tool: ToolMetadata): Record<string, string | number | boolean | null> {
  const out: Record<string, string | number | boolean | null> = {};
  for (const opt of tool.options) {
    out[opt.name] = opt.default;
  }
  return out;
}

export default function BatchPage() {
  const { tr } = useLocale();
  const [tools, setTools] = useState<ToolMetadata[]>([]);
  const [steps, setSteps] = useState<BatchStepState[]>([]);
  const [files, setFiles] = useState<File[]>([]);
  const [job, setJob] = useState<JobStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [upgradeReason, setUpgradeReason] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetchTools()
      .then((list) => {
        const pdfTools = list.filter((item) => item.accepts.includes("pdf"));
        setTools(pdfTools);
        const rotate = pdfTools.find((item) => item.slug === "rotate") ?? pdfTools[0];
        if (rotate) {
          setSteps([{ slug: rotate.slug, options: defaultOptsForTool(rotate) }]);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : tr("home.loadError")));
  }, [tr]);

  useEffect(() => {
    if (!job || job.status === "completed" || job.status === "failed") return;
    const timer = window.setInterval(async () => {
      try {
        const latest = await fetchJobStatus(job.job_id);
        setJob(latest);
        if (latest.status === "completed" || latest.status === "failed") {
          window.clearInterval(timer);
          if (latest.status === "completed") {
            recordRecentJob({
              jobId: latest.job_id,
              slug: "batch",
              toolTitle: tr("recent.batchLabel"),
              outputFilename: latest.output_filename ?? "batch-result.pdf",
            });
          }
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
        window.clearInterval(timer);
      }
    }, 400);
    return () => window.clearInterval(timer);
  }, [job, tr]);

  const addStep = () => {
    const fallback = tools.find((item) => item.slug === "compress") ?? tools[0];
    if (!fallback) return;
    setSteps((prev) => [...prev, { slug: fallback.slug, options: defaultOptsForTool(fallback) }]);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (files.length === 0) {
      setError(tr("tool.errorNoFiles"));
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const started = await runBatch(files, steps);
      setJob(started);
    } catch (err) {
      const msg = err instanceof Error ? err.message : tr("tool.errorUnknown");
      setError(msg);
      if (isUpgradeRequiredError(err)) {
        setUpgradeReason(msg);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <h1 className="text-2xl font-extrabold text-slate-900 dark:text-white sm:text-3xl">
        {tr("batch.title")}
      </h1>
      <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-300">{tr("batch.subtitle")}</p>

      <form onSubmit={handleSubmit} className="mt-6 space-y-6">
        <label className="flex cursor-pointer flex-col items-center rounded-2xl border-2 border-dashed border-slate-300 bg-white p-6 text-center transition hover:border-brand-500/70 dark:border-slate-700 dark:bg-slate-900">
          <FileUp className="h-8 w-8 text-brand-500" />
          <span className="mt-2 text-sm font-semibold text-slate-900 dark:text-white">
            {files.length > 0 ? files.map((f) => f.name).join(", ") : tr("tool.dropzoneTitle")}
          </span>
          <input
            type="file"
            accept=".pdf,application/pdf"
            multiple
            onChange={(e) => {
              if (e.target.files) setFiles(Array.from(e.target.files));
            }}
            className="hidden"
          />
        </label>

        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
              {tr("batch.stepsTitle")}
            </h2>
            <button
              type="button"
              onClick={addStep}
              className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200"
            >
              <Plus className="h-3.5 w-3.5" />
              {tr("batch.addStep")}
            </button>
          </div>

          {steps.map((step, idx) => {
            const meta = tools.find((item) => item.slug === step.slug);
            return (
              <div
                key={idx}
                className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-950/60"
              >
                <div className="flex items-center justify-between gap-3">
                  <span className="text-xs font-bold uppercase text-brand-600 dark:text-brand-100">
                    {tr("batch.stepNumber", { num: idx + 1 })}
                  </span>
                  <select
                    value={step.slug}
                    onChange={(e) => {
                      const nextMeta = tools.find((item) => item.slug === e.target.value);
                      if (!nextMeta) return;
                      setSteps((prev) =>
                        prev.map((s, sIdx) =>
                          sIdx === idx
                            ? { slug: nextMeta.slug, options: defaultOptsForTool(nextMeta) }
                            : s
                        )
                      );
                    }}
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-900"
                  >
                    {tools.map((item) => (
                      <option key={item.slug} value={item.slug}>
                        {item.title}
                      </option>
                    ))}
                  </select>
                  {steps.length > 1 && (
                    <button
                      type="button"
                      onClick={() => setSteps((prev) => prev.filter((_, sIdx) => sIdx !== idx))}
                      className="rounded-lg p-1.5 text-slate-500 hover:text-red-600"
                      aria-label={tr("batch.removeStep")}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>

                {meta && meta.options.length > 0 && (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {meta.options.map((opt) => (
                      <div key={opt.name} className="space-y-1">
                        <label className="block text-[11px] font-semibold uppercase text-slate-600 dark:text-slate-400">
                          {opt.label}
                        </label>
                        {opt.type === "select" ? (
                          <select
                            value={String(step.options[opt.name] ?? opt.default ?? "")}
                            onChange={(e) =>
                              setSteps((prev) =>
                                prev.map((s, sIdx) =>
                                  sIdx === idx
                                    ? { ...s, options: { ...s.options, [opt.name]: e.target.value } }
                                    : s
                                )
                              )
                            }
                            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
                          >
                            {opt.choices.map((c) => (
                              <option key={c.value} value={c.value}>
                                {c.label}
                              </option>
                            ))}
                          </select>
                        ) : opt.type === "boolean" ? (
                          <input
                            type="checkbox"
                            checked={Boolean(step.options[opt.name] ?? opt.default)}
                            onChange={(e) =>
                              setSteps((prev) =>
                                prev.map((s, sIdx) =>
                                  sIdx === idx
                                    ? { ...s, options: { ...s.options, [opt.name]: e.target.checked } }
                                    : s
                                )
                              )
                            }
                          />
                        ) : (
                          <input
                            type={opt.type === "number" ? "number" : opt.type === "password" ? "password" : "text"}
                            value={String(step.options[opt.name] ?? opt.default ?? "")}
                            placeholder={opt.placeholder ?? ""}
                            onChange={(e) =>
                              setSteps((prev) =>
                                prev.map((s, sIdx) =>
                                  sIdx === idx
                                    ? { ...s, options: { ...s.options, [opt.name]: e.target.value } }
                                    : s
                                )
                              )
                            }
                            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
                          />
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300">
            <XCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {job && (
          <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between text-sm font-semibold">
              <span className="flex items-center gap-2">
                {job.status === "completed" ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                ) : job.status === "failed" ? (
                  <XCircle className="h-4 w-4 text-red-500" />
                ) : (
                  <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
                )}
                <span>{job.error || job.message}</span>
              </span>
              <span className="text-xs text-slate-500">{job.progress}%</span>
            </div>
            {job.status === "completed" && (
              <a
                href={getDownloadUrl(job.job_id)}
                download={job.output_filename ?? undefined}
                className="mt-4 inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700"
              >
                <Download className="h-4 w-4" />
                {tr("tool.downloadResult")}
              </a>
            )}
          </div>
        )}

        <button
          type="submit"
          disabled={submitting || files.length === 0}
          className="inline-flex items-center gap-2 rounded-xl bg-brand-500 px-6 py-3 text-sm font-semibold text-white hover:bg-brand-600 disabled:opacity-50"
        >
          {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
          {tr("batch.runPipeline")}
        </button>
      </form>

      <div className="mt-8">
        <RecentJobsCard compact />
      </div>

      <UpgradeModal
        open={upgradeReason !== null}
        reason={upgradeReason}
        onClose={() => setUpgradeReason(null)}
      />
    </div>
  );
}
