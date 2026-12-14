"""Automatically detect and remove blank pages from a PDF."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError


def _is_page_blank(page: fitz.Page, white_threshold: float) -> bool:
    if page.get_text("text").strip():
        return False
    if page.get_images(full=True):
        # Still verify visual whiteness in case image itself is blank white
        pass
    pix = page.get_pixmap(dpi=50, colorspace=fitz.csGRAY, alpha=False)
    samples = pix.samples
    if not samples:
        return True
    non_white = sum(1 for byte in samples if byte < 245)
    non_white_pct = (non_white / len(samples)) * 100.0
    return non_white_pct <= white_threshold


@tool(
    slug="blank-page-remove",
    title="Remove Blank Pages",
    category="organize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "sensitivity",
            "label": "Blank Detection Sensitivity",
            "type": "select",
            "default": "normal",
            "choices": [
                {"value": "strict", "label": "Strict (Only Pure Blank Pages)"},
                {"value": "normal", "label": "Normal (Ignore Minor Scanner Dust)"},
                {"value": "aggressive", "label": "Aggressive"},
            ],
        }
    ],
    description="Detect and remove empty or near-blank pages from a PDF.",
)
def remove_blank_pages(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Remove blank pages while ensuring at least one non-blank page remains."""
    sensitivity = str(options.get("sensitivity") or "normal")
    threshold = {"strict": 0.05, "normal": 0.3, "aggressive": 1.0}.get(sensitivity, 0.3)

    output_path = output_dir / "no_blanks.pdf"
    with fitz.open(str(input_paths[0])) as src_doc, fitz.open() as out_doc:
        total = len(src_doc)
        kept = 0
        for idx, page in enumerate(src_doc, start=1):
            if not _is_page_blank(page, threshold):
                out_doc.insert_pdf(src_doc, from_page=idx - 1, to_page=idx - 1)
                kept += 1
            progress_cb(int((idx / max(1, total)) * 90), f"Checked page {idx} of {total}")

        if kept == 0:
            raise ValidationError(
                "All pages in this PDF appear blank.",
                status_code=422,
                code="all_pages_blank",
            )
        out_doc.save(str(output_path), deflate=True)

    return ToolResult(
        output_path=output_path,
        filename="no_blanks.pdf",
        media_type="application/pdf",
    )
