"""Generate and stamp a QR code onto selected pages of a PDF."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import fitz
import segno

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError
from tools.organize._pages import parse_page_selection

_MM_TO_PT = 72.0 / 25.4


def _compute_qr_rect(page_rect: fitz.Rect, position: str, size_pt: float) -> fitz.Rect:
    margin = 20.0
    if position.endswith("-left"):
        x0 = page_rect.x0 + margin
        x1 = x0 + size_pt
    else:
        x1 = page_rect.x1 - margin
        x0 = x1 - size_pt

    if position.startswith("top-"):
        y0 = page_rect.y0 + margin
        y1 = y0 + size_pt
    else:
        y1 = page_rect.y1 - margin
        y0 = y1 - size_pt

    return fitz.Rect(x0, y0, x1, y1)


@tool(
    slug="qr-barcode",
    title="Add QR Code to PDF",
    category="utility",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "content",
            "label": "QR Code Text / URL",
            "type": "text",
            "default": "",
            "required": True,
            "placeholder": "https://example.com or verification ID",
        },
        {
            "name": "position",
            "label": "Placement",
            "type": "select",
            "default": "bottom-right",
            "choices": [
                {"value": "bottom-right", "label": "Bottom Right"},
                {"value": "bottom-left", "label": "Bottom Left"},
                {"value": "top-right", "label": "Top Right"},
                {"value": "top-left", "label": "Top Left"},
            ],
        },
        {
            "name": "size_mm",
            "label": "QR Size (mm)",
            "type": "number",
            "default": 25,
            "min": 10,
            "max": 80,
            "step": 1,
        },
        {
            "name": "pages",
            "label": "Pages",
            "type": "text",
            "default": "1",
            "placeholder": "1, all, or 1-3",
        },
    ],
    description="Generate a crisp QR code and stamp it onto selected PDF pages.",
)
def stamp_qr_code(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Render a QR code PNG via ``segno`` and embed it on selected PDF pages."""
    content = str(options.get("content") or "").strip()
    if not content:
        raise ValidationError("QR code content is required.", status_code=422, code="empty_qr_content")

    position = str(options.get("position") or "bottom-right")
    size_pt = float(options.get("size_mm") or 25) * _MM_TO_PT

    qr = segno.make(content, error="m")
    qr_buf = io.BytesIO()
    qr.save(qr_buf, kind="png", scale=6, border=2)
    qr_bytes = qr_buf.getvalue()

    output_path = output_dir / "with_qr.pdf"
    with fitz.open(str(input_paths[0])) as doc:
        total = len(doc)
        target_indices = set(parse_page_selection(str(options.get("pages") or "1"), total))
        for idx in sorted(target_indices):
            page = doc[idx]
            rect = _compute_qr_rect(page.rect, position, size_pt)
            page.insert_image(rect, stream=qr_bytes)
            progress_cb(int(((idx + 1) / max(1, total)) * 90), f"Stamped QR on page {idx + 1}")
        doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="with_qr.pdf",
        media_type="application/pdf",
    )
