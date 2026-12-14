"""Add customizable headers and footers to PDF pages."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError

_ALIGN_MAP = {
    "left": fitz.TEXT_ALIGN_LEFT,
    "center": fitz.TEXT_ALIGN_CENTER,
    "right": fitz.TEXT_ALIGN_RIGHT,
}


def _render_template(template: str, page_num: int, total_pages: int) -> str:
    return template.replace("{page}", str(page_num)).replace("{total}", str(total_pages))


@tool(
    slug="header-footer",
    title="Header & Footer",
    category="edit",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "header_text",
            "label": "Header Text",
            "type": "text",
            "default": "",
            "placeholder": "Optional (supports {page} and {total})",
        },
        {
            "name": "footer_text",
            "label": "Footer Text",
            "type": "text",
            "default": "Page {page} of {total}",
            "placeholder": "Optional (supports {page} and {total})",
        },
        {
            "name": "align",
            "label": "Alignment",
            "type": "select",
            "default": "center",
            "choices": [
                {"value": "left", "label": "Left"},
                {"value": "center", "label": "Center"},
                {"value": "right", "label": "Right"},
            ],
        },
        {
            "name": "font_size",
            "label": "Font Size",
            "type": "number",
            "default": 10,
            "min": 6,
            "max": 24,
            "step": 1,
        },
    ],
    description="Stamp custom header and/or footer text onto every page of a PDF.",
)
def add_header_footer(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Insert header and footer text blocks onto each page of a PDF."""
    header_tpl = str(options.get("header_text") or "").strip()
    footer_tpl = str(options.get("footer_text") or "").strip()
    if not header_tpl and not footer_tpl:
        raise ValidationError(
            "Provide at least Header Text or Footer Text.",
            status_code=422,
            code="empty_header_footer",
        )

    align = _ALIGN_MAP.get(str(options.get("align") or "center"), fitz.TEXT_ALIGN_CENTER)
    font_size = float(options.get("font_size") or 10)
    margin = 24.0
    box_height = max(20.0, font_size * 1.8)

    output_path = output_dir / "header_footer.pdf"
    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        for idx, page in enumerate(doc, start=1):
            rect = page.rect
            if header_tpl:
                header_box = fitz.Rect(rect.x0 + margin, rect.y0 + margin, rect.x1 - margin, rect.y0 + margin + box_height)
                page.insert_textbox(
                    header_box,
                    _render_template(header_tpl, idx, total_pages),
                    fontsize=font_size,
                    fontname="helv",
                    color=(0.2, 0.2, 0.2),
                    align=align,
                )
            if footer_tpl:
                footer_box = fitz.Rect(rect.x0 + margin, rect.y1 - margin - box_height, rect.x1 - margin, rect.y1 - margin)
                page.insert_textbox(
                    footer_box,
                    _render_template(footer_tpl, idx, total_pages),
                    fontsize=font_size,
                    fontname="helv",
                    color=(0.2, 0.2, 0.2),
                    align=align,
                )
            progress_cb(int((idx / max(1, total_pages)) * 90), f"Updated page {idx} of {total_pages}")
        doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="header_footer.pdf",
        media_type="application/pdf",
    )
