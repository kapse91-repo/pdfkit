"""Convert PowerPoint presentations (.pptx, .ppt) to PDF using LibreOffice."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.registry import ProgressCallback, ToolResult, tool
from tools.convert._libreoffice import convert_to_pdf_with_libreoffice


@tool(
    slug="ppt-to-pdf",
    title="PowerPoint to PDF",
    category="convert",
    accepts=["pptx", "ppt"],
    multiple=False,
    options=[],
    description="Convert PowerPoint (.pptx, .ppt) slides into a PDF.",
)
def ppt_to_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Convert a PowerPoint presentation to ``slides.pdf`` via LibreOffice."""
    del options
    progress_cb(25, "Converting presentation with LibreOffice")
    output_path = convert_to_pdf_with_libreoffice(input_paths[0], output_dir, "slides.pdf")
    progress_cb(95, "Finalizing PDF")
    return ToolResult(
        output_path=output_path,
        filename="slides.pdf",
        media_type="application/pdf",
    )
