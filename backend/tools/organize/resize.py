"""Resize PDF pages to standard paper sizes while preserving aspect ratio."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool

_PAGE_SIZES_PT: dict[str, tuple[float, float]] = {
    "a4": (595.28, 841.89),
    "letter": (612.0, 792.0),
    "legal": (612.0, 1008.0),
    "a3": (841.89, 1190.55),
    "a5": (419.53, 595.28),
}


@tool(
    slug="resize",
    title="Resize PDF",
    category="organize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "page_size",
            "label": "Target Page Size",
            "type": "select",
            "default": "a4",
            "choices": [
                {"value": "a4", "label": "A4"},
                {"value": "letter", "label": "US Letter"},
                {"value": "legal", "label": "US Legal"},
                {"value": "a3", "label": "A3"},
                {"value": "a5", "label": "A5"},
            ],
        },
        {
            "name": "orientation",
            "label": "Orientation",
            "type": "select",
            "default": "preserve",
            "choices": [
                {"value": "preserve", "label": "Keep Original Orientation"},
                {"value": "portrait", "label": "Force Portrait"},
                {"value": "landscape", "label": "Force Landscape"},
            ],
        },
    ],
    description="Scale PDF pages proportionally to A4, Letter, Legal, A3, or A5.",
)
def resize_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Resize every page of a PDF onto a target standard page size."""
    size_key = str(options.get("page_size") or "a4").lower()
    orientation = str(options.get("orientation") or "preserve").lower()
    base_w, base_h = _PAGE_SIZES_PT.get(size_key, _PAGE_SIZES_PT["a4"])

    output_path = output_dir / "resized.pdf"
    with fitz.open(str(input_paths[0])) as src_doc, fitz.open() as out_doc:
        total_pages = len(src_doc)
        for idx, src_page in enumerate(src_doc):
            src_rect = src_page.rect
            is_landscape = orientation == "landscape" or (
                orientation == "preserve" and src_rect.width > src_rect.height
            )
            target_w, target_h = (base_h, base_w) if is_landscape else (base_w, base_h)
            dest_page = out_doc.new_page(width=target_w, height=target_h)
            dest_page.show_pdf_page(
                fitz.Rect(0, 0, target_w, target_h),
                src_doc,
                idx,
                keep_proportion=True,
            )
            progress_cb(int(((idx + 1) / max(1, total_pages)) * 90), f"Resized page {idx + 1} of {total_pages}")

        out_doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="resized.pdf",
        media_type="application/pdf",
    )
