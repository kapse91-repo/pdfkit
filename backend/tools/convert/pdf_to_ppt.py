"""Convert PDF pages into a PowerPoint (.pptx) presentation."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import fitz
from pptx import Presentation
from pptx.util import Pt

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="pdf-to-ppt",
    title="PDF to PowerPoint",
    category="convert",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "dpi",
            "label": "Slide Render DPI",
            "type": "select",
            "default": "150",
            "choices": [
                {"value": "100", "label": "100 DPI (Smaller File)"},
                {"value": "150", "label": "150 DPI (Standard)"},
                {"value": "200", "label": "200 DPI (High Quality)"},
            ],
        }
    ],
    description="Convert each PDF page into a matching-aspect PowerPoint (.pptx) slide.",
)
def pdf_to_ppt(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Render each PDF page onto a PowerPoint slide preserving dimensions."""
    dpi = int(options.get("dpi") or 150)
    matrix = fitz.Matrix(dpi / 72.0, dpi / 72.0)

    prs = Presentation()
    blank_layout = prs.slide_layouts[6]

    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        if total_pages > 0:
            first_rect = doc[0].rect
            prs.slide_width = Pt(first_rect.width)
            prs.slide_height = Pt(first_rect.height)

        for idx, page in enumerate(doc, start=1):
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            img_stream = io.BytesIO(pix.tobytes("png"))
            slide = prs.slides.add_slide(blank_layout)
            slide.shapes.add_picture(
                img_stream,
                0,
                0,
                width=prs.slide_width,
                height=prs.slide_height,
            )
            progress_cb(
                int((idx / max(1, total_pages)) * 85),
                f"Rendered slide {idx} of {total_pages}",
            )

    output_path = output_dir / "slides.pptx"
    prs.save(str(output_path))
    progress_cb(95, "Finalizing PowerPoint presentation")
    return ToolResult(
        output_path=output_path,
        filename="slides.pptx",
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )
