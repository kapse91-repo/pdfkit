"""Flatten interactive forms, comments, and layers into a static PDF."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="flatten",
    title="Flatten PDF",
    category="utility",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "mode",
            "label": "Flatten Mode",
            "type": "select",
            "default": "annotations_and_forms",
            "choices": [
                {"value": "annotations_and_forms", "label": "Flatten Forms & Annotations (Keep Vector Text)"},
                {"value": "rasterize", "label": "Full Page Flatten (Image-Backed Pages)"},
            ],
        }
    ],
    description="Lock form fields, signatures, and annotations permanently into static PDF pages.",
)
def flatten_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Bake forms/annotations into page content or rasterize pages into static images."""
    mode = str(options.get("mode") or "annotations_and_forms")
    output_path = output_dir / "flattened.pdf"

    if mode == "rasterize":
        with fitz.open(str(input_paths[0])) as src_doc, fitz.open() as out_doc:
            total = len(src_doc)
            for idx, page in enumerate(src_doc, start=1):
                pix = page.get_pixmap(dpi=150, alpha=False)
                new_page = out_doc.new_page(width=page.rect.width, height=page.rect.height)
                new_page.insert_image(new_page.rect, stream=pix.tobytes("png"))
                progress_cb(int((idx / max(1, total)) * 90), f"Flattened page {idx} of {total}")
            out_doc.save(str(output_path), deflate=True)
    else:
        progress_cb(35, "Baking forms and annotations")
        with fitz.open(str(input_paths[0])) as doc:
            doc.bake()
            doc.save(str(output_path), deflate=True)

    return ToolResult(
        output_path=output_path,
        filename="flattened.pdf",
        media_type="application/pdf",
    )
