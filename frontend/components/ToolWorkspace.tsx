"use client";

import Link from "next/link";
import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  CheckCircle2,
  CloudDownload,
  Download,
  FileUp,
  Loader2,
  RotateCcw,
  Trash2,
  XCircle,
} from "lucide-react";
import { useLocale } from "@/components/LocaleProvider";
import { PdfPagePreview } from "@/components/PdfPagePreview";
import { RecentJobsCard } from "@/components/RecentJobsCard";
import { UpgradeModal } from "@/components/UpgradeModal";
import {
  fetchJobStatus,
  fetchTools,
  getDownloadUrl,
  importCloudAndRun,
  isUpgradeRequiredError,
  JobStatusResponse,
  runTool,
  ToolMetadata,
  ToolOption,
} from "@/lib/api";
import { recordRecentJob } from "@/lib/recentJobs";

const ACCEPT_MAP: Record<string, string> = {
  pdf: ".pdf,application/pdf",
  jpg: ".jpg,.jpeg,image/jpeg",
  jpeg: ".jpg,.jpeg,image/jpeg",
  png: ".png,image/png",
  webp: ".webp,image/webp",
  heic: ".heic,.heif,image/heic,image/heif",
  heif: ".heic,.heif,image/heic,image/heif",
  docx: ".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  doc: ".doc,application/msword",
  xlsx: ".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  xls: ".xls,application/vnd.ms-excel",
  pptx: ".pptx,application/vnd.openxmlformats-officedocument.presentationml.presentation",
  ppt: ".ppt,application/vnd.ms-powerpoint",
  html: ".html,.htm,text/html,application/xhtml+xml",
  htm: ".html,.htm,text/html,application/xhtml+xml",
  md: ".md,.markdown,text/markdown,text/plain",
  txt: ".txt,text/plain",
  epub: ".epub,application/epub+zip",
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function buildInitialOptions(optionDefs: ToolOption[]): Record<string, string | number | boolean | null> {
  const initial: Record<string, string | number | boolean | null> = {};
  for (const opt of optionDefs) {
    initial[opt.name] = opt.default;
  }
  return initial;
}

export function ToolWorkspace({ slug }: { slug: string }) {
  const { tr, catLabel } = useLocale();
  const [tool, setTool] = useState<ToolMetadata | null>(null);
  const [loadingTool, setLoadingTool] = useState(true);
  const [files, setFiles] = useState<File[]>([]);
  const [cloudUrl, setCloudUrl] = useState("");
  const [options, setOptions] = useState<Record<string, string | number | boolean | null>>({});
  const [dragging, setDragging] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [job, setJob] = useState<JobStatusResponse | null>(null);
  const [textPreview, setTextPreview] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [upgradeReason, setUpgradeReason] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoadingTool(true);
      try {
        const list = await fetchTools();
        if (!active) return;
        const found = list.find((item) => item.slug === slug) ?? null;
        setTool(found);
        if (found) {
          setOptions(buildInitialOptions(found.options));
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : tr("home.loadError"));
        }
      } finally {
        if (active) {
          setLoadingTool(false);
        }
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [slug, tr]);

  useEffect(() => {
    if (!job || job.status === "completed" || job.status === "failed") {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const latest = await fetchJobStatus(job.job_id);
        setJob(latest);
        if (latest.status === "completed" || latest.status === "failed") {
          window.clearInterval(timer);
          if (latest.status === "completed") {
            recordRecentJob({
              jobId: latest.job_id,
              slug: latest.slug,
              toolTitle: tool?.title ?? latest.slug,
              outputFilename: latest.output_filename ?? "result.pdf",
            });
          }
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
        window.clearInterval(timer);
      }
    }, 400);
    return () => window.clearInterval(timer);
  }, [job, tool?.title, tr]);

  useEffect(() => {
    if (!job || job.status !== "completed" || !job.output_filename) {
      setTextPreview(null);
      return;
    }
    const lower = job.output_filename.toLowerCase();
    const isTextOutput =
      lower.endsWith(".md") ||
      lower.endsWith(".txt") ||
      lower.endsWith(".json") ||
      lower.endsWith(".csv");
    if (!isTextOutput) {
      setTextPreview(null);
      return;
    }

    let active = true;
    fetch(getDownloadUrl(job.job_id), { cache: "no-store" })
      .then((res) => (res.ok ? res.text() : ""))
      .then((content) => {
        if (active && content) {
          setTextPreview(content.slice(0, 50000));
        }
      })
      .catch(() => undefined);

    return () => {
      active = false;
    };
  }, [job]);

  const acceptAttr = useMemo(() => {
    if (!tool) return "";
    return tool.accepts.map((ext) => ACCEPT_MAP[ext] ?? `.${ext}`).join(",");
  }, [tool]);

  const addFiles = (incoming: FileList | File[]) => {
    if (!tool) return;
    const incomingArr = Array.from(incoming);
    if (incomingArr.length === 0) return;
    setError(null);
    setJob(null);
    if (tool.multiple) {
      setFiles((prev) => [...prev, ...incomingArr].slice(0, 20));
    } else {
      setFiles([incomingArr[0]]);
    }
  };

  const moveFile = (index: number, delta: -1 | 1) => {
    setFiles((prev) => {
      const target = index + delta;
      if (target < 0 || target >= prev.length) return prev;
      const copy = [...prev];
      const [item] = copy.splice(index, 1);
      copy.splice(target, 0, item);
      return copy;
    });
  };

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tool) return;
    if (files.length === 0) {
      setError(tr("tool.errorNoFiles"));
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const started = await runTool(tool.slug, files, options);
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

  const handleCloudImport = async () => {
    if (!tool || !cloudUrl.trim()) return;
    setError(null);
    setSubmitting(true);
    try {
      const started = await importCloudAndRun(tool.slug, cloudUrl.trim(), options);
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

  const handleReset = () => {
    setFiles([]);
    setCloudUrl("");
    setJob(null);
    setTextPreview(null);
    setError(null);
    if (tool) {
      setOptions(buildInitialOptions(tool.options));
    }
  };

  if (loadingTool) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-16 text-center text-sm text-slate-500 dark:text-slate-400">
        {tr("home.loadingTools")}
      </div>
    );
  }

  if (!tool) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          {tr("tool.notFoundTitle")}
        </h1>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
          {tr("tool.notFoundBody")}
        </p>
        <Link
          href="/"
          className="mt-6 inline-flex items-center gap-2 rounded-xl bg-brand-500 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-600"
        >
          <ArrowLeft className="h-4 w-4" />
          {tr("tool.backToTools")}
        </Link>
      </div>
    );
  }

  const isRunning = submitting || (job !== null && (job.status === "queued" || job.status === "processing"));
  const singlePdfFile =
    files.length === 1 && files[0].name.toLowerCase().endsWith(".pdf") ? files[0] : null;
  const orderOption = tool.options.find((opt) => opt.name === "order");
  const pagesOption = tool.options.find((opt) => opt.name === "pages");
  const splitRangesActive =
    tool.slug === "split" &&
    String(options.mode ?? "all") === "ranges" &&
    tool.options.some((opt) => opt.name === "ranges");

  const previewMode: "reorder" | "select" | "view" = orderOption
    ? "reorder"
    : pagesOption || splitRangesActive
      ? "select"
      : "view";
  const targetOptionName = orderOption
    ? "order"
    : pagesOption
      ? "pages"
      : splitRangesActive
        ? "ranges"
        : null;

  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">
      <Link
        href="/"
        className="mb-6 inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 transition hover:text-brand-600 dark:text-slate-400 dark:hover:text-brand-100"
      >
        <ArrowLeft className="h-4 w-4" />
        {tr("tool.backToTools")}
      </Link>

      <div className="mb-6">
        <span className="inline-block rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-600 dark:bg-brand-500/15 dark:text-brand-100">
          {catLabel(tool.category)}
        </span>
        <h1 className="mt-2 text-2xl font-extrabold text-slate-900 dark:text-white sm:text-3xl">
          {tool.title}
        </h1>
        <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-300">
          {tool.description}
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-6">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            if (e.dataTransfer.files) {
              addFiles(e.dataTransfer.files);
            }
          }}
          onClick={() => fileInputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          className={`cursor-pointer rounded-2xl border-2 border-dashed p-8 text-center transition ${
            dragging
              ? "border-brand-500 bg-brand-50/70 dark:bg-brand-500/10"
              : "border-slate-300 bg-white hover:border-brand-500/70 dark:border-slate-700 dark:bg-slate-900"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept={acceptAttr}
            multiple={tool.multiple}
            onChange={(e) => {
              if (e.target.files) {
                addFiles(e.target.files);
              }
              e.target.value = "";
            }}
            className="hidden"
          />
          <FileUp className="mx-auto h-10 w-10 text-brand-500" />
          <p className="mt-3 text-sm font-semibold text-slate-900 dark:text-white">
            {tr("tool.dropzoneTitle")}
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {tool.multiple
              ? tr("tool.dropzoneHintMultiple", {
                  max: 20,
                  accepts: tool.accepts.join(", ").toUpperCase(),
                })
              : tr("tool.dropzoneHintSingle", {
                  accepts: tool.accepts.join(", ").toUpperCase(),
                })}
          </p>
        </div>

        {!tool.multiple && (
          <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <label
              htmlFor="cloud-url"
              className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-300"
            >
              <CloudDownload className="h-4 w-4 text-brand-500" />
              {tr("tool.cloudImportLabel")}
            </label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                id="cloud-url"
                type="url"
                value={cloudUrl}
                onChange={(e) => setCloudUrl(e.target.value)}
                placeholder={tr("tool.cloudImportPlaceholder")}
                className="flex-1 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-brand-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              />
              <button
                type="button"
                disabled={isRunning || !cloudUrl.trim()}
                onClick={() => void handleCloudImport()}
                className="rounded-xl border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-100 disabled:opacity-40 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                {tr("tool.cloudImportRun")}
              </button>
            </div>
          </div>
        )}

        {files.length > 0 && (
          <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white">
                {tr("tool.selectedFiles")} ({files.length})
              </h2>
              <button
                type="button"
                onClick={() => setFiles([])}
                className="text-xs font-medium text-slate-500 hover:text-red-600 dark:text-slate-400"
              >
                {tr("tool.clearAll")}
              </button>
            </div>
            <ul className="space-y-2">
              {files.map((file, idx) => (
                <li
                  key={`${file.name}-${idx}`}
                  className="flex items-center justify-between gap-3 rounded-xl border border-slate-200/80 bg-slate-50 px-3 py-2 text-sm dark:border-slate-800 dark:bg-slate-950/60"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium text-slate-800 dark:text-slate-100">
                      {file.name}
                    </p>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {formatBytes(file.size)}
                    </p>
                  </div>
                  <div className="flex items-center gap-1">
                    {tool.multiple && (
                      <>
                        <button
                          type="button"
                          onClick={() => moveFile(idx, -1)}
                          disabled={idx === 0}
                          aria-label={tr("tool.moveUp")}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-200 disabled:opacity-30 dark:hover:bg-slate-800"
                        >
                          <ArrowUp className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => moveFile(idx, 1)}
                          disabled={idx === files.length - 1}
                          aria-label={tr("tool.moveDown")}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-200 disabled:opacity-30 dark:hover:bg-slate-800"
                        >
                          <ArrowDown className="h-4 w-4" />
                        </button>
                      </>
                    )}
                    <button
                      type="button"
                      onClick={() => removeFile(idx)}
                      aria-label={tr("tool.removeFile")}
                      className="rounded-lg p-1.5 text-slate-500 hover:bg-red-100 hover:text-red-600 dark:hover:bg-red-950/50"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}

        {singlePdfFile && (
          <PdfPagePreview
            file={singlePdfFile}
            mode={previewMode}
            selectedSpec={
              targetOptionName ? String(options[targetOptionName] ?? "") : undefined
            }
            allowAllKeyword={
              targetOptionName === "pages" &&
              String(pagesOption?.default ?? "").toLowerCase() === "all"
            }
            onChangeSpec={
              targetOptionName
                ? (nextVal) =>
                    setOptions((prev) => ({ ...prev, [targetOptionName]: nextVal }))
                : undefined
            }
          />
        )}

        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-4 text-sm font-semibold text-slate-900 dark:text-white">
            {tr("tool.optionsTitle")}
          </h2>

          {tool.options.length === 0 ? (
            <p className="text-sm text-slate-500 dark:text-slate-400">{tr("tool.noOptions")}</p>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {tool.options.map((opt) => {
                const currentValue = options[opt.name] ?? opt.default ?? "";
                return (
                  <div key={opt.name} className="space-y-1.5">
                    <label
                      htmlFor={`opt-${opt.name}`}
                      className="block text-xs font-semibold uppercase tracking-wide text-slate-700 dark:text-slate-300"
                    >
                      {opt.label}
                    </label>

                    {opt.type === "select" && (
                      <select
                        id={`opt-${opt.name}`}
                        value={String(currentValue)}
                        onChange={(e) =>
                          setOptions((prev) => ({ ...prev, [opt.name]: e.target.value }))
                        }
                        className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-brand-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                      >
                        {opt.choices.map((choice) => (
                          <option key={choice.value} value={choice.value}>
                            {choice.label}
                          </option>
                        ))}
                      </select>
                    )}

                    {opt.type === "number" && (
                      <input
                        id={`opt-${opt.name}`}
                        type="number"
                        value={Number(currentValue)}
                        min={opt.min ?? undefined}
                        max={opt.max ?? undefined}
                        step={opt.step ?? 1}
                        required={opt.required}
                        onChange={(e) =>
                          setOptions((prev) => ({
                            ...prev,
                            [opt.name]: e.target.value === "" ? "" : Number(e.target.value),
                          }))
                        }
                        className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-brand-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                      />
                    )}

                    {(opt.type === "text" || opt.type === "password") && (
                      <input
                        id={`opt-${opt.name}`}
                        type={opt.type}
                        value={String(currentValue)}
                        placeholder={opt.placeholder ?? ""}
                        required={opt.required}
                        onChange={(e) =>
                          setOptions((prev) => ({ ...prev, [opt.name]: e.target.value }))
                        }
                        className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-brand-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                      />
                    )}

                    {opt.type === "boolean" && (
                      <label className="inline-flex items-center gap-2 text-sm text-slate-700 dark:text-slate-200">
                        <input
                          id={`opt-${opt.name}`}
                          type="checkbox"
                          checked={Boolean(currentValue)}
                          onChange={(e) =>
                            setOptions((prev) => ({ ...prev, [opt.name]: e.target.checked }))
                          }
                          className="h-4 w-4 rounded border-slate-300 text-brand-500 focus:ring-brand-500"
                        />
                        <span>{opt.description || opt.label}</span>
                      </label>
                    )}

                    {opt.description && opt.type !== "boolean" && (
                      <p className="text-xs text-slate-500 dark:text-slate-400">
                        {opt.description}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {error && (
          <div className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300">
            <XCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {job && (
          <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between text-sm font-semibold">
              <span className="flex items-center gap-2 text-slate-900 dark:text-white">
                {job.status === "completed" && (
                  <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                )}
                {job.status === "failed" && <XCircle className="h-4 w-4 text-red-500" />}
                {(job.status === "queued" || job.status === "processing") && (
                  <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
                )}
                <span>
                  {job.status === "completed"
                    ? tr("tool.statusCompleted")
                    : job.status === "failed"
                      ? job.error || tr("tool.statusFailed")
                      : job.status === "queued"
                        ? tr("tool.statusQueued")
                        : job.message || tr("tool.statusProcessing")}
                </span>
              </span>
              <span className="text-xs text-slate-500 dark:text-slate-400">{job.progress}%</span>
            </div>

            <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
              <div
                className={`h-full transition-all duration-300 ${
                  job.status === "failed"
                    ? "bg-red-500"
                    : job.status === "completed"
                      ? "bg-emerald-500"
                      : "bg-brand-500"
                }`}
                style={{ width: `${job.progress}%` }}
              />
            </div>

            {job.status === "completed" && (
              <>
                {textPreview && (
                  <div className="mt-4">
                    <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                      {tr("tool.resultPreview")}
                    </p>
                    <pre className="max-h-72 overflow-auto whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-800 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-200">
                      {textPreview}
                    </pre>
                  </div>
                )}
                <div className="mt-4 flex flex-wrap items-center gap-3">
                  <a
                    href={getDownloadUrl(job.job_id)}
                    download={job.output_filename ?? undefined}
                    className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-700"
                  >
                    <Download className="h-4 w-4" />
                    {tr("tool.downloadResult")}
                  </a>
                  <button
                    type="button"
                    onClick={handleReset}
                    className="inline-flex items-center gap-2 rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                  >
                    <RotateCcw className="h-4 w-4" />
                    {tr("tool.processAnother")}
                  </button>
                </div>
              </>
            )}
          </div>
        )}

        <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
          <p className="text-xs text-slate-500 dark:text-slate-400">{tr("tool.privacyNote")}</p>
          <button
            type="submit"
            disabled={isRunning || files.length === 0}
            className="inline-flex items-center gap-2 rounded-xl bg-brand-500 px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isRunning && <Loader2 className="h-4 w-4 animate-spin" />}
            {isRunning ? tr("tool.processing") : tr("tool.runAction")}
          </button>
        </div>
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
