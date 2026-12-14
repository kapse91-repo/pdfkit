"""Add a customizable text watermark to PDF pages."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError

_COLORS: dict[str, tuple[float, float, float]] = {
    "gray": (0.45, 0.45, 0.45),
    "red": (0.8, 0.12, 0.2),
    "blue": (0.12, 0.32, 0.78),
    "black": (0.1, 0.1, 0.1),
}


@tool(
    slug="watermark",
    title="Add Watermark",
    category="edit",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "text",
            "label": "Watermark Text",
            "type": "text",
            "default": "CONFIDENTIAL",
            "required": True,
            "placeholder": "e.g. CONFIDENTIAL or DRAFT",
        },
        {
            "name": "position",
            "label": "Placement",
            "type": "select",
            "default": "diagonal",
            "choices": [
                {"value": "diagonal", "label": "Diagonal Center"},
                {"value": "center", "label": "Horizontal Center"},
                {"value": "top", "label": "Top Center"},
                {"value": "bottom", "label": "Bottom Center"},
            ],
        },
        {
            "name": "opacity",
            "label": "Opacity (0.05 - 1.0)",
            "type": "number",
            "default": 0.25,
            "min": 0.05,
            "max": 1.0,
            "step": 0.05,
        },
        {
            "name": "font_size",
            "label": "Font Size",
            "type": "number",
            "default": 42,
            "min": 10,
            "max": 120,
            "step": 2,
        },
        {
            "name": "color",
            "label": "Color",
            "type": "select",
            "default": "gray",
            "choices": [
                {"value": "gray", "label": "Gray"},
                {"value": "red", "label": "Red"},
                {"value": "blue", "label": "Blue"},
                {"value": "black", "label": "Black"},
            ],
        },
    ],
    description="Stamp a semi-transparent text watermark across all pages of a PDF.",
)
def add_watermark(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Apply a text watermark with configurable placement, opacity, size, and color."""
    text = str(options.get("text") or "").strip()
    if not text:
        raise ValidationError("Watermark text is required.", status_code=422, code="empty_watermark")

    position = str(options.get("position") or "diagonal")
    opacity = float(options.get("opacity") or 0.25)
    font_size = float(options.get("font_size") or 42)
    color = _COLORS.get(str(options.get("color") or "gray"), _COLORS["gray"])

    output_path = output_dir / "watermarked.pdf"
    font = fitz.Font("helv")
    text_width = font.text_length(text, fontsize=font_size)

    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        for idx, page in enumerate(doc, start=1):
            rect = page.rect
            center_x = (rect.x0 + rect.x1) / 2.0
            if position == "top":
                origin_y = rect.y0 + font_size + 28.0
            elif position == "bottom":
                origin_y = rect.y1 - 28.0
            else:
                origin_y = ((rect.y0 + rect.y1) / 2.0) + (font_size * 0.35)

            origin_x = center_x - (text_width / 2.0)
            writer = fitz.TextWriter(rect)
            writer.append((origin_x, origin_y), text, font=font, fontsize=font_size)

            if position == "diagonal":
                pivot = fitz.Point(center_x, (rect.y0 + rect.y1) / 2.0)
                writer.write_text(
                    page,
                    color=color,
                    opacity=opacity,
                    morph=(pivot, fitz.Matrix(45)),
                )
            else:
                writer.write_text(page, color=color, opacity=opacity)

            progress_cb(int((idx / max(1, total_pages)) * 90), f"Watermarked page {idx} of {total_pages}")
        doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="watermarked.pdf",
        media_type="application/pdf",
    )
