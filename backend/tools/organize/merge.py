"""Merge multiple PDF documents into a single PDF."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError


@tool(
    slug="merge",
    title="Merge PDF",
    category="organize",
    accepts=["pdf"],
    multiple=True,
    options=[],
    description="Combine multiple PDF files into a single document in order.",
)
def merge_pdfs(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Merge two or more PDF files sequentially into ``merged.pdf``."""
    del options
    if len(input_paths) < 2:
        raise ValidationError(
            "Please upload at least 2 PDF files to merge.",
            status_code=400,
            code="min_files_required",
        )

    writer = PdfWriter()
    total = len(input_paths)
    for idx, pdf_path in enumerate(input_paths, start=1):
        reader = PdfReader(str(pdf_path))
        for page in reader.pages:
            writer.add_page(page)
        progress_cb(int((idx / total) * 85), f"Merged file {idx} of {total}")

    output_path = output_dir / "merged.pdf"
    with output_path.open("wb") as handle:
        writer.write(handle)

    progress_cb(95, "Finalizing merged PDF")
    return ToolResult(
        output_path=output_path,
        filename="merged.pdf",
        media_type="application/pdf",
    )
