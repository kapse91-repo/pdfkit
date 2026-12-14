"""Arrange multiple PDF pages onto each output sheet (N-up layout)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool

_GRID_CONFIG = {
    "2": (2, 1),
    "4": (2, 2),
    "6": (3, 2),
    "9": (3, 3),
}


@tool(
    slug="nup-layout",
    title="Multi-Page Layout (N-up)",
    category="organize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "pages_per_sheet",
            "label": "Pages per Sheet",
            "type": "select",
            "default": "2",
            "choices": [
                {"value": "2", "label": "2 Pages per Sheet (2-up)"},
                {"value": "4", "label": "4 Pages per Sheet (2x2)"},
                {"value": "6", "label": "6 Pages per Sheet (3x2)"},
                {"value": "9", "label": "9 Pages per Sheet (3x3)"},
            ],
        },
        {
            "name": "orientation",
            "label": "Sheet Orientation",
            "type": "select",
            "default": "auto",
            "choices": [
                {"value": "auto", "label": "Auto"},
                {"value": "landscape", "label": "Landscape"},
                {"value": "portrait", "label": "Portrait"},
            ],
        },
    ],
    description="Combine 2, 4, 6, or 9 PDF pages onto each sheet in a clean grid.",
)
def nup_layout_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Impose multiple source PDF pages onto A4 sheets in an N-up grid."""
    per_sheet = str(options.get("pages_per_sheet") or "2")
    cols, rows = _GRID_CONFIG.get(per_sheet, (2, 1))
    orientation = str(options.get("orientation") or "auto")
    if orientation == "auto":
        is_landscape = cols > rows
    else:
        is_landscape = orientation == "landscape"

    sheet_w, sheet_h = (841.89, 595.28) if is_landscape else (595.28, 841.89)
    margin = 16.0
    gap = 8.0
    cell_w = (sheet_w - (2 * margin) - ((cols - 1) * gap)) / cols
    cell_h = (sheet_h - (2 * margin) - ((rows - 1) * gap)) / rows
    capacity = cols * rows

    output_path = output_dir / "nup_layout.pdf"
    with fitz.open(str(input_paths[0])) as src_doc, fitz.open() as out_doc:
        total = len(src_doc)
        for start in range(0, total, capacity):
            sheet = out_doc.new_page(width=sheet_w, height=sheet_h)
            for offset in range(capacity):
                src_idx = start + offset
                if src_idx >= total:
                    break
                r = offset // cols
                c = offset % cols
                x0 = margin + c * (cell_w + gap)
                y0 = margin + r * (cell_h + gap)
                cell_rect = fitz.Rect(x0, y0, x0 + cell_w, y0 + cell_h)
                sheet.show_pdf_page(cell_rect, src_doc, src_idx, keep_proportion=True)
            progress_cb(int((min(start + capacity, total) / max(1, total)) * 90), "Composing N-up sheets")
        out_doc.save(str(output_path), deflate=True)

    return ToolResult(
        output_path=output_path,
        filename="nup_layout.pdf",
        media_type="application/pdf",
    )
