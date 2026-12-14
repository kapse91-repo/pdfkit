"""Impose PDF pages into a 2-up saddle-stitch printable booklet."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="booklet",
    title="Booklet Maker",
    category="organize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "sheet_size",
            "label": "Sheet Size",
            "type": "select",
            "default": "a4",
            "choices": [
                {"value": "a4", "label": "A4 Landscape"},
                {"value": "letter", "label": "US Letter Landscape"},
            ],
        }
    ],
    description="Arrange pages in 2-up saddle-stitch booklet order ready for double-sided printing.",
)
def make_booklet_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Reorder and pair PDF pages into 2-up booklet spreads padded to a multiple of 4."""
    sheet_size = str(options.get("sheet_size") or "a4").lower()
    sheet_w, sheet_h = (792.0, 612.0) if sheet_size == "letter" else (841.89, 595.28)
    half_w = sheet_w / 2.0
    left_rect = fitz.Rect(12, 12, half_w - 6, sheet_h - 12)
    right_rect = fitz.Rect(half_w + 6, 12, sheet_w - 12, sheet_h - 12)

    output_path = output_dir / "booklet.pdf"
    with fitz.open(str(input_paths[0])) as src_doc, fitz.open() as out_doc:
        total = len(src_doc)
        padded = ((total + 3) // 4) * 4
        # Standard saddle-stitch spread pairs: (back, front), (inside-left, inside-right), ...
        left_idx = 0
        right_idx = padded - 1
        spreads: list[tuple[int, int]] = []
        front = True
        while left_idx < right_idx:
            if front:
                spreads.append((right_idx, left_idx))
            else:
                spreads.append((left_idx, right_idx))
            left_idx += 1
            right_idx -= 1
            front = not front

        for idx, (l_page, r_page) in enumerate(spreads, start=1):
            sheet = out_doc.new_page(width=sheet_w, height=sheet_h)
            if l_page < total:
                sheet.show_pdf_page(left_rect, src_doc, l_page, keep_proportion=True)
            if r_page < total:
                sheet.show_pdf_page(right_rect, src_doc, r_page, keep_proportion=True)
            progress_cb(int((idx / max(1, len(spreads))) * 90), f"Built spread {idx} of {len(spreads)}")

        out_doc.save(str(output_path), deflate=True)

    return ToolResult(
        output_path=output_path,
        filename="booklet.pdf",
        media_type="application/pdf",
    )
