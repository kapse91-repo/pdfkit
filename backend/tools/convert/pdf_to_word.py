"""Convert PDF documents to editable Word (.docx) files."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pdf2docx import Converter

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="pdf-to-word",
    title="PDF to Word",
    category="convert",
    accepts=["pdf"],
    multiple=False,
    options=[],
    description="Convert a PDF document into an editable Word (.docx) file.",
)
def pdf_to_word(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Convert a PDF file to ``converted.docx`` using ``pdf2docx``."""
    del options
    output_path = output_dir / "converted.docx"
    progress_cb(25, "Converting PDF to Word")
    converter = Converter(str(input_paths[0]))
    try:
        converter.convert(str(output_path))
    finally:
        converter.close()

    progress_cb(95, "Finalizing Word document")
    return ToolResult(
        output_path=output_path,
        filename="converted.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
