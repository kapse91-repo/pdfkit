"""Crop margins from PDF pages."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError
from tools.organize._pages import parse_page_selection

_MM_TO_PT = 72.0 / 25.4


@tool(
    slug="crop",
    title="Crop PDF",
    category="organize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "top_mm",
            "label": "Top Crop (mm)",
            "type": "number",
            "default": 10,
            "min": 0,
            "max": 150,
            "step": 1,
        },
        {
            "name": "right_mm",
            "label": "Right Crop (mm)",
            "type": "number",
            "default": 10,
            "min": 0,
            "max": 150,
            "step": 1,
        },
        {
            "name": "bottom_mm",
            "label": "Bottom Crop (mm)",
            "type": "number",
            "default": 10,
            "min": 0,
            "max": 150,
            "step": 1,
        },
        {
            "name": "left_mm",
            "label": "Left Crop (mm)",
            "type": "number",
            "default": 10,
            "min": 0,
            "max": 150,
            "step": 1,
        },
        {
            "name": "pages",
            "label": "Pages to Crop",
            "type": "text",
            "default": "all",
            "placeholder": "all or 1-3, 5",
        },
    ],
    description="Trim margins from all or selected pages of a PDF in millimeters.",
)
def crop_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Apply millimeter crop insets to selected PDF pages."""
    top_pt = float(options.get("top_mm") or 0) * _MM_TO_PT
    right_pt = float(options.get("right_mm") or 0) * _MM_TO_PT
    bottom_pt = float(options.get("bottom_mm") or 0) * _MM_TO_PT
    left_pt = float(options.get("left_mm") or 0) * _MM_TO_PT

    output_path = output_dir / "cropped.pdf"
    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        target_indices = set(parse_page_selection(str(options.get("pages") or "all"), total_pages))

        for idx, page in enumerate(doc):
            if idx in target_indices:
                box = page.cropbox
                new_rect = fitz.Rect(
                    box.x0 + left_pt,
                    box.y0 + top_pt,
                    box.x1 - right_pt,
                    box.y1 - bottom_pt,
                )
                if new_rect.width < 10.0 or new_rect.height < 10.0:
                    raise ValidationError(
                        f"Crop margins exceed page {idx + 1} dimensions.",
                        status_code=422,
                        code="invalid_crop_margins",
                    )
                page.set_cropbox(new_rect)
            progress_cb(int(((idx + 1) / max(1, total_pages)) * 90), f"Cropped page {idx + 1} of {total_pages}")

        doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="cropped.pdf",
        media_type="application/pdf",
    )
