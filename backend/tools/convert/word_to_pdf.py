"""Convert Word documents (.docx, .doc) to PDF using LibreOffice."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.registry import ProgressCallback, ToolResult, tool
from tools.convert._libreoffice import convert_to_pdf_with_libreoffice


@tool(
    slug="word-to-pdf",
    title="Word to PDF",
    category="convert",
    accepts=["docx", "doc"],
    multiple=False,
    options=[],
    description="Convert Word (.docx, .doc) documents into a PDF.",
)
def word_to_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Convert a Word document to ``document.pdf`` via LibreOffice."""
    del options
    progress_cb(25, "Converting Word document with LibreOffice")
    output_path = convert_to_pdf_with_libreoffice(input_paths[0], output_dir, "document.pdf")
    progress_cb(95, "Finalizing PDF")
    return ToolResult(
        output_path=output_path,
        filename="document.pdf",
        media_type="application/pdf",
    )
