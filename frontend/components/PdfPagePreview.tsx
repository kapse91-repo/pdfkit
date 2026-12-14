"use client";

import React, { useEffect, useMemo, useState } from "react";
import { ArrowLeft, ArrowRight, Check, Eye, GripVertical, Loader2, RotateCcw } from "lucide-react";
import { useLocale } from "@/components/LocaleProvider";
import { fetchPdfPreview, PdfPagePreviewItem, PdfPreviewResponse } from "@/lib/api";

function parseSelectedSet(spec: string | undefined, totalPages: number): Set<number> {
  const out = new Set<number>();
  if (!spec) return out;
  const cleaned = spec.trim().toLowerCase();
  if (!cleaned) return out;
  if (cleaned === "all") {
    for (let i = 1; i <= totalPages; i += 1) out.add(i);
    return out;
  }
  for (const part of cleaned.split(",")) {
    const token = part.trim();
    if (!token) continue;
    if (token.includes("-")) {
      const [aRaw, bRaw] = token.split("-", 2);
      const a = Number.parseInt(aRaw, 10);
      const b = Number.parseInt(bRaw, 10);
      if (!Number.isNaN(a) && !Number.isNaN(b)) {
        const start = Math.max(1, Math.min(a, b));
        const end = Math.min(totalPages, Math.max(a, b));
        for (let p = start; p <= end; p += 1) out.add(p);
      }
    } else {
      const num = Number.parseInt(token, 10);
      if (!Number.isNaN(num) && num >= 1 && num <= totalPages) {
        out.add(num);
      }
    }
  }
  return out;
}

export function PdfPagePreview({
  file,
  mode,
  selectedSpec,
  allowAllKeyword = false,
  onChangeSpec,
}: {
  file: File;
  mode: "select" | "reorder" | "view";
  selectedSpec?: string;
  allowAllKeyword?: boolean;
  onChangeSpec?: (nextValue: string) => void;
}) {
  const { tr } = useLocale();
  const [preview, setPreview] = useState<PdfPreviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [orderList, setOrderList] = useState<number[]>([]);
  const [dragIndex, setDragIndex] = useState<number | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setPreviewError(null);
    setPreview(null);

    fetchPdfPreview(file, 24)
      .then((res) => {
        if (!active) return;
        setPreview(res);
        setOrderList(res.pages.map((p) => p.page));
      })
      .catch((err) => {
        if (!active) return;
        setPreviewError(err instanceof Error ? err.message : tr("tool.errorUnknown"));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [file, tr]);

  const pageMap = useMemo(() => {
    const map = new Map<number, PdfPagePreviewItem>();
    for (const item of preview?.pages ?? []) {
      map.set(item.page, item);
    }
    return map;
  }, [preview]);

  const selectedSet = useMemo(
    () => parseSelectedSet(selectedSpec, preview?.total_pages ?? 0),
    [selectedSpec, preview?.total_pages]
  );

  const commitOrder = (nextOrder: number[]) => {
    setOrderList(nextOrder);
    if (!onChangeSpec || !preview) return;
    const suffix =
      preview.total_pages > preview.rendered_pages
        ? `,${preview.rendered_pages + 1}-${preview.total_pages}`
        : "";
    onChangeSpec(`${nextOrder.join(",")}${suffix}`);
  };

  const moveOrderItem = (fromIdx: number, delta: -1 | 1) => {
    const targetIdx = fromIdx + delta;
    if (targetIdx < 0 || targetIdx >= orderList.length) return;
    const copy = [...orderList];
    const [moved] = copy.splice(fromIdx, 1);
    copy.splice(targetIdx, 0, moved);
    commitOrder(copy);
  };

  const toggleSelectPage = (pageNum: number) => {
    if (!onChangeSpec || !preview) return;
    const next = new Set(selectedSet);
    if (next.has(pageNum)) {
      next.delete(pageNum);
    } else {
      next.add(pageNum);
    }
    const sorted = Array.from(next).sort((a, b) => a - b);
    if (allowAllKeyword && sorted.length === preview.total_pages) {
      onChangeSpec("all");
      return;
    }
    onChangeSpec(sorted.join(","));
  };

  const subtitle =
    mode === "reorder"
      ? tr("preview.reorderHint")
      : mode === "select"
        ? tr("preview.selectHint")
        : tr("preview.viewHint");

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <Eye className="h-4 w-4 text-brand-500" />
            {tr("preview.title")}
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            {subtitle}
            {preview
              ? ` · ${tr("preview.showingOf", {
                  shown: preview.rendered_pages,
                  total: preview.total_pages,
                })}`
              : ""}
          </p>
        </div>

        {preview && mode === "select" && onChangeSpec && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() =>
                onChangeSpec(allowAllKeyword ? "all" : `1-${preview.total_pages}`)
              }
              className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              {tr("preview.selectAll")}
            </button>
            <button
              type="button"
              onClick={() => onChangeSpec("")}
              className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              {tr("preview.clearSelection")}
            </button>
          </div>
        )}

        {preview && mode === "reorder" && (
          <button
            type="button"
            onClick={() => commitOrder(preview.pages.map((p) => p.page))}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <RotateCcw className="h-3 w-3" />
            {tr("preview.resetOrder")}
          </button>
        )}
      </div>

      {loading && (
        <div className="flex items-center justify-center gap-2 py-8 text-xs text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin text-brand-500" />
          <span>{tr("preview.loading")}</span>
        </div>
      )}

      {!loading && previewError && (
        <p className="rounded-xl bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800">
          {previewError}
        </p>
      )}

      {!loading && !previewError && preview && (
        <div className="grid grid-cols-3 gap-3 sm:grid-cols-4 md:grid-cols-6">
          {(mode === "reorder" ? orderList : preview.pages.map((p) => p.page)).map(
            (pageNum, idx) => {
              const item = pageMap.get(pageNum);
              if (!item) return null;
              const isSelected = mode === "select" && selectedSet.has(pageNum);

              return (
                <div
                  key={`${pageNum}-${idx}`}
                  draggable={mode === "reorder"}
                  onDragStart={() => {
                    if (mode === "reorder") setDragIndex(idx);
                  }}
                  onDragOver={(e) => {
                    if (mode === "reorder") e.preventDefault();
                  }}
                  onDrop={(e) => {
                    if (mode !== "reorder" || dragIndex === null || dragIndex === idx) return;
                    e.preventDefault();
                    const copy = [...orderList];
                    const [moved] = copy.splice(dragIndex, 1);
                    copy.splice(idx, 0, moved);
                    setDragIndex(null);
                    commitOrder(copy);
                  }}
                  onClick={() => {
                    if (mode === "select") toggleSelectPage(pageNum);
                  }}
                  role={mode === "select" ? "button" : undefined}
                  tabIndex={mode === "select" ? 0 : undefined}
                  onKeyDown={(e) => {
                    if (mode === "select" && (e.key === "Enter" || e.key === " ")) {
                      e.preventDefault();
                      toggleSelectPage(pageNum);
                    }
                  }}
                  className={`group relative flex flex-col items-center rounded-xl border p-2 transition ${
                    mode === "select"
                      ? isSelected
                        ? "cursor-pointer border-brand-500 bg-rose-50/50 ring-2 ring-brand-500/20"
                        : "cursor-pointer border-slate-200 bg-slate-50/60 hover:border-brand-500/50"
                      : mode === "reorder"
                        ? "cursor-grab border-slate-200 bg-slate-50/60 active:cursor-grabbing"
                        : "border-slate-200 bg-slate-50/60"
                  }`}
                >
                  {isSelected && (
                    <span className="absolute right-1.5 top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-brand-500 text-white shadow-sm">
                      <Check className="h-3 w-3" />
                    </span>
                  )}

                  {mode === "reorder" && (
                    <span className="absolute left-1.5 top-1.5 rounded bg-white/90 p-0.5 text-slate-400 shadow-sm">
                      <GripVertical className="h-3 w-3" />
                    </span>
                  )}

                  <div className="flex h-24 w-full items-center justify-center overflow-hidden rounded-lg border border-slate-200/80 bg-white">
                    <img
                      src={item.thumbnail}
                      alt={tr("preview.pageLabel", { num: pageNum })}
                      className="max-h-full max-w-full object-contain"
                    />
                  </div>

                  <span className="mt-1.5 text-[11px] font-semibold text-slate-700">
                    {tr("preview.pageLabel", { num: pageNum })}
                  </span>

                  {mode === "reorder" && (
                    <div className="mt-1 flex items-center gap-1">
                      <button
                        type="button"
                        disabled={idx === 0}
                        onClick={() => moveOrderItem(idx, -1)}
                        aria-label={tr("tool.moveUp")}
                        className="rounded border border-slate-200 bg-white p-0.5 text-slate-600 hover:bg-slate-100 disabled:opacity-30"
                      >
                        <ArrowLeft className="h-3 w-3" />
                      </button>
                      <button
                        type="button"
                        disabled={idx === orderList.length - 1}
                        onClick={() => moveOrderItem(idx, 1)}
                        aria-label={tr("tool.moveDown")}
                        className="rounded border border-slate-200 bg-white p-0.5 text-slate-600 hover:bg-slate-100 disabled:opacity-30"
                      >
                        <ArrowRight className="h-3 w-3" />
                      </button>
                    </div>
                  )}
                </div>
              );
            }
          )}
        </div>
      )}
    </div>
  );
}
