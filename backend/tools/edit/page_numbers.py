"""Stamp customizable page numbers onto PDF pages."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool


def _format_label(index_zero_based: int, total_pages: int, start_number: int, style: str) -> str:
    current = start_number + index_zero_based
    if style == "page_x":
        return f"Page {current}"
    if style == "x_of_y":
        last_num = start_number + total_pages - 1
        return f"{current} / {last_num}"
    return str(current)


def _compute_box_and_align(rect: fitz.Rect, position: str, font_size: float) -> tuple[fitz.Rect, int]:
    margin = 24.0
    box_height = max(24.0, font_size * 1.8)

    if position.startswith("top-"):
        y0 = rect.y0 + margin
        y1 = y0 + box_height
    else:
        y1 = rect.y1 - margin
        y0 = y1 - box_height

    if position.endswith("-left"):
        align = fitz.TEXT_ALIGN_LEFT
    elif position.endswith("-right"):
        align = fitz.TEXT_ALIGN_RIGHT
    else:
        align = fitz.TEXT_ALIGN_CENTER

    box = fitz.Rect(rect.x0 + margin, y0, rect.x1 - margin, y1)
    return box, align


@tool(
    slug="page-numbers",
    title="Add Page Numbers",
    category="edit",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "position",
            "label": "Position",
            "type": "select",
            "default": "bottom-center",
            "choices": [
                {"value": "bottom-center", "label": "Bottom Center"},
                {"value": "bottom-right", "label": "Bottom Right"},
                {"value": "bottom-left", "label": "Bottom Left"},
                {"value": "top-center", "label": "Top Center"},
                {"value": "top-right", "label": "Top Right"},
                {"value": "top-left", "label": "Top Left"},
            ],
        },
        {
            "name": "start_number",
            "label": "Starting Number",
            "type": "number",
            "default": 1,
            "min": 1,
            "max": 10000,
            "step": 1,
        },
        {
            "name": "font_size",
            "label": "Font Size",
            "type": "number",
            "default": 12,
            "min": 6,
            "max": 48,
            "step": 1,
        },
        {
            "name": "format_style",
            "label": "Number Format",
            "type": "select",
            "default": "number",
            "choices": [
                {"value": "number", "label": "1, 2, 3"},
                {"value": "page_x", "label": "Page 1, Page 2"},
                {"value": "x_of_y", "label": "1 / N"},
            ],
        },
    ],
    description="Add formatted page numbers to every page of a PDF.",
)
def add_page_numbers(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Insert page numbers onto every page of a PDF and write ``numbered.pdf``."""
    position = str(options.get("position") or "bottom-center")
    start_number = int(options.get("start_number") or 1)
    font_size = float(options.get("font_size") or 12)
    style = str(options.get("format_style") or "number")

    output_path = output_dir / "numbered.pdf"
    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        for idx, page in enumerate(doc):
            label = _format_label(idx, total_pages, start_number, style)
            box, align = _compute_box_and_align(page.rect, position, font_size)
            page.insert_textbox(
                box,
                label,
                fontsize=font_size,
                fontname="helv",
                color=(0.15, 0.15, 0.15),
                align=align,
            )
            progress_cb(int(((idx + 1) / max(1, total_pages)) * 90), f"Numbered page {idx + 1} of {total_pages}")
        doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="numbered.pdf",
        media_type="application/pdf",
    )
