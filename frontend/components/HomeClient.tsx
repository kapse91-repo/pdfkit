"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  Archive,
  ArrowUpDown,
  BookOpen,
  BookOpenText,
  Bookmark,
  Camera,
  ClipboardEdit,
  Code2,
  Contrast,
  Crop,
  Eraser,
  FileCheck2,
  FileCode,
  FileImage,
  FileMinus,
  FileOutput,
  FileSpreadsheet,
  FileStack,
  FileText,
  FileX2,
  Gauge,
  GitCompare,
  Hash,
  Highlighter,
  KeyRound,
  Languages,
  Layers,
  LayoutGrid,
  Link2,
  Lock,
  Maximize2,
  MessageSquareText,
  Minimize2,
  PanelTop,
  PenTool,
  Presentation,
  QrCode,
  ReceiptText,
  RotateCw,
  ScanText,
  Scissors,
  Search,
  ShieldCheck,
  Sparkles,
  Stamp,
  Table2,
  Tags,
  Unlock,
  UserSquare2,
  Wrench,
  Zap,
} from "lucide-react";
import { useLocale } from "@/components/LocaleProvider";
import { RecentJobsCard } from "@/components/RecentJobsCard";
import { fetchTools, ToolMetadata } from "@/lib/api";

const CATEGORY_ORDER = ["organize", "convert", "optimize", "edit", "security", "ai", "utility"];

function getToolIcon(slug: string) {
  switch (slug) {
    case "merge":
      return FileStack;
    case "split":
      return Scissors;
    case "rotate":
      return RotateCw;
    case "delete-pages":
      return FileMinus;
    case "extract-pages":
      return FileOutput;
    case "reorder":
      return ArrowUpDown;
    case "crop":
      return Crop;
    case "resize":
      return Maximize2;
    case "images-to-pdf":
    case "pdf-to-images":
      return FileImage;
    case "word-to-pdf":
    case "pdf-to-word":
      return FileText;
    case "excel-to-pdf":
    case "pdf-to-excel":
      return FileSpreadsheet;
    case "ppt-to-pdf":
    case "pdf-to-ppt":
      return Presentation;
    case "html-to-pdf":
      return Code2;
    case "pdf-to-pdfa":
      return Archive;
    case "compress":
      return Minimize2;
    case "repair":
      return Wrench;
    case "page-numbers":
      return Hash;
    case "watermark":
      return Stamp;
    case "header-footer":
      return PanelTop;
    case "edit-pdf":
      return PenTool;
    case "form-fill":
      return ClipboardEdit;
    case "metadata":
      return Tags;
    case "bookmarks":
      return Bookmark;
    case "protect":
      return Lock;
    case "unlock":
      return Unlock;
    case "e-sign":
      return FileCheck2;
    case "redact":
      return Eraser;
    case "sanitize":
      return ShieldCheck;
    case "compare":
      return GitCompare;
    case "ocr":
      return ScanText;
    case "summarize":
      return BookOpenText;
    case "chat-with-pdf":
      return MessageSquareText;
    case "translate":
      return Languages;
    case "table-extract":
      return Table2;
    case "invoice-extract":
      return ReceiptText;
    case "blank-page-remove":
      return FileX2;
    case "nup-layout":
      return LayoutGrid;
    case "booklet":
      return BookOpen;
    case "markdown-to-pdf":
    case "text-to-pdf":
    case "pdf-to-text":
      return FileText;
    case "ebook-to-pdf":
      return BookOpen;
    case "pdf-to-html":
      return FileCode;
    case "links":
      return Link2;
    case "annotate":
      return Highlighter;
    case "permissions":
      return KeyRound;
    case "linearize":
      return Zap;
    case "grayscale":
      return Contrast;
    case "target-size":
      return Gauge;
    case "qr-barcode":
      return QrCode;
    case "passport-photo":
      return UserSquare2;
    case "scan-to-pdf":
      return Camera;
    case "flatten":
      return Layers;
    default:
      return Sparkles;
  }
}

export function HomeClient() {
  const { tr, catLabel } = useLocale();
  const [tools, setTools] = useState<ToolMetadata[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string>("all");

  const loadTools = async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await fetchTools();
      setTools(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : tr("home.loadError"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadTools();
  }, []);

  const categories = useMemo(() => {
    const present = Array.from(new Set(tools.map((item) => item.category)));
    return present.sort((a, b) => {
      const idxA = CATEGORY_ORDER.indexOf(a);
      const idxB = CATEGORY_ORDER.indexOf(b);
      return (idxA === -1 ? 999 : idxA) - (idxB === -1 ? 999 : idxB);
    });
  }, [tools]);

  const filteredTools = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return tools.filter((tool) => {
      const matchesCategory =
        selectedCategory === "all" || tool.category === selectedCategory;
      if (!matchesCategory) {
        return false;
      }
      if (!normalizedQuery) {
        return true;
      }
      return (
        tool.title.toLowerCase().includes(normalizedQuery) ||
        tool.description.toLowerCase().includes(normalizedQuery) ||
        tool.slug.toLowerCase().includes(normalizedQuery) ||
        tool.category.toLowerCase().includes(normalizedQuery)
      );
    });
  }, [tools, query, selectedCategory]);

  const groupedTools = useMemo(() => {
    const groups = new Map<string, ToolMetadata[]>();
    for (const tool of filteredTools) {
      const current = groups.get(tool.category) ?? [];
      current.push(tool);
      groups.set(tool.category, current);
    }
    return Array.from(groups.entries()).sort(([catA], [catB]) => {
      const idxA = CATEGORY_ORDER.indexOf(catA);
      const idxB = CATEGORY_ORDER.indexOf(catB);
      return (idxA === -1 ? 999 : idxA) - (idxB === -1 ? 999 : idxB);
    });
  }, [filteredTools]);

  return (
    <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6">
      <section className="mb-10 text-center">
        <h1 className="text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white sm:text-4xl">
          {tr("home.heroTitle")}
        </h1>
        <p className="mx-auto mt-3 max-w-2xl text-base text-slate-600 dark:text-slate-300">
          {tr("home.heroSubtitle")}
        </p>

        <div className="mx-auto mt-6 max-w-xl">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={tr("home.searchPlaceholder")}
              className="w-full rounded-xl border border-slate-300 bg-white py-3 pl-10 pr-4 text-sm text-slate-900 shadow-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
            />
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
          <button
            type="button"
            onClick={() => setSelectedCategory("all")}
            className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
              selectedCategory === "all"
                ? "bg-brand-500 text-white"
                : "bg-slate-200/80 text-slate-700 hover:bg-slate-300/80 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
            }`}
          >
            {tr("home.allCategories")}
          </button>
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setSelectedCategory(cat)}
              className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                selectedCategory === cat
                  ? "bg-brand-500 text-white"
                  : "bg-slate-200/80 text-slate-700 hover:bg-slate-300/80 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
              }`}
            >
              {catLabel(cat)}
            </button>
          ))}
        </div>
      </section>

      <div className="mb-8">
        <RecentJobsCard />
      </div>

      {loading && (
        <div className="py-12 text-center text-sm text-slate-500 dark:text-slate-400">
          {tr("home.loadingTools")}
        </div>
      )}

      {!loading && error && (
        <div className="mx-auto max-w-md rounded-2xl border border-red-200 bg-red-50 p-6 text-center dark:border-red-900/60 dark:bg-red-950/30">
          <p className="text-sm font-medium text-red-700 dark:text-red-300">{error}</p>
          <button
            type="button"
            onClick={() => void loadTools()}
            className="mt-3 rounded-lg bg-brand-500 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-600"
          >
            {tr("home.retry")}
          </button>
        </div>
      )}

      {!loading && !error && groupedTools.length === 0 && (
        <div className="py-12 text-center">
          <p className="text-sm text-slate-600 dark:text-slate-300">{tr("home.noResults")}</p>
          <button
            type="button"
            onClick={() => {
              setQuery("");
              setSelectedCategory("all");
            }}
            className="mt-3 rounded-lg border border-slate-300 px-4 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            {tr("home.clearSearch")}
          </button>
        </div>
      )}

      {!loading && !error && groupedTools.length > 0 && (
        <div className="space-y-10">
          <p className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
            {tr("home.toolsCount", { count: filteredTools.length })}
          </p>
          {groupedTools.map(([category, items]) => (
            <section key={category}>
              <h2 className="mb-4 text-lg font-bold text-slate-900 dark:text-white">
                {catLabel(category)}
              </h2>
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {items.map((tool) => {
                  const Icon = getToolIcon(tool.slug);
                  return (
                    <Link
                      key={tool.slug}
                      href={`/tools/${tool.slug}`}
                      className="group flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:-translate-y-0.5 hover:border-brand-500/60 hover:shadow-md dark:border-slate-800 dark:bg-slate-900 dark:hover:border-brand-500/70"
                    >
                      <div>
                        <div className="mb-3 flex items-center justify-between">
                          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-100">
                            <Icon className="h-5 w-5" />
                          </span>
                          <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                            {tool.multiple ? tr("home.multipleFiles") : tr("home.singleFile")}
                          </span>
                        </div>
                        <h3 className="text-base font-semibold text-slate-900 group-hover:text-brand-600 dark:text-white dark:group-hover:text-brand-100">
                          {tool.title}
                        </h3>
                        <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400">
                          {tool.description}
                        </p>
                      </div>
                      <div className="mt-4 flex flex-wrap gap-1.5">
                        {tool.accepts.map((ext) => (
                          <span
                            key={ext}
                            className="rounded-md border border-slate-200 px-2 py-0.5 text-[11px] font-semibold uppercase text-slate-500 dark:border-slate-700 dark:text-slate-400"
                          >
                            {ext}
                          </span>
                        ))}
                      </div>
                    </Link>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
