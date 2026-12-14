"""Add text annotations or highlight matching text on PDF pages."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError
from tools.organize._pages import parse_page_selection

_COLORS: dict[str, tuple[float, float, float]] = {
    "black": (0.1, 0.1, 0.1),
    "red": (0.82, 0.12, 0.2),
    "blue": (0.1, 0.35, 0.8),
    "green": (0.1, 0.55, 0.25),
    "yellow": (1.0, 0.92, 0.2),
}


@tool(
    slug="edit-pdf",
    title="Edit PDF (Text & Highlight)",
    category="edit",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "action",
            "label": "Edit Action",
            "type": "select",
            "default": "add_text",
            "choices": [
                {"value": "add_text", "label": "Insert Text at Position"},
                {"value": "highlight", "label": "Highlight Matching Text"},
            ],
        },
        {
            "name": "text",
            "label": "Text",
            "type": "text",
            "default": "",
            "required": True,
            "placeholder": "Text to insert or search & highlight",
        },
        {
            "name": "pages",
            "label": "Target Pages",
            "type": "text",
            "default": "1",
            "placeholder": "1, all, or 1-3",
        },
        {
            "name": "x_percent",
            "label": "Horizontal Position (%)",
            "type": "number",
            "default": 10,
            "min": 0,
            "max": 95,
            "step": 1,
            "description": "Used for Insert Text mode.",
        },
        {
            "name": "y_percent",
            "label": "Vertical Position (%)",
            "type": "number",
            "default": 15,
            "min": 0,
            "max": 95,
            "step": 1,
            "description": "Used for Insert Text mode.",
        },
        {
            "name": "font_size",
            "label": "Font Size",
            "type": "number",
            "default": 14,
            "min": 6,
            "max": 72,
            "step": 1,
        },
        {
            "name": "color",
            "label": "Color",
            "type": "select",
            "default": "black",
            "choices": [
                {"value": "black", "label": "Black"},
                {"value": "red", "label": "Red"},
                {"value": "blue", "label": "Blue"},
                {"value": "green", "label": "Green"},
                {"value": "yellow", "label": "Yellow (Highlight)"},
            ],
        },
    ],
    description="Insert custom text or highlight matching phrases on selected PDF pages.",
)
def edit_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Insert text or add highlight annotations onto selected PDF pages."""
    text = str(options.get("text") or "").strip()
    if not text:
        raise ValidationError("Text is required.", status_code=422, code="empty_edit_text")

    action = str(options.get("action") or "add_text")
    x_pct = float(options.get("x_percent") or 10)
    y_pct = float(options.get("y_percent") or 15)
    font_size = float(options.get("font_size") or 14)
    color = _COLORS.get(str(options.get("color") or "black"), _COLORS["black"])

    output_path = output_dir / "edited.pdf"
    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        target_indices = set(parse_page_selection(str(options.get("pages") or "1"), total_pages))

        for idx in sorted(target_indices):
            page = doc[idx]
            rect = page.rect
            if action == "highlight":
                hl_color = _COLORS["yellow"] if options.get("color") == "black" else color
                for match_rect in page.search_for(text):
                    annot = page.add_highlight_annot(match_rect)
                    annot.set_colors(stroke=hl_color)
                    annot.update()
            else:
                x0 = rect.x0 + (rect.width * (x_pct / 100.0))
                y0 = rect.y0 + (rect.height * (y_pct / 100.0))
                box = fitz.Rect(x0, y0, max(x0 + 40.0, rect.x1 - 20.0), rect.y1 - 20.0)
                page.insert_textbox(
                    box,
                    text,
                    fontsize=font_size,
                    fontname="helv",
                    color=color,
                )
            progress_cb(int(((idx + 1) / max(1, total_pages)) * 90), f"Edited page {idx + 1}")

        doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="edited.pdf",
        media_type="application/pdf",
    )
