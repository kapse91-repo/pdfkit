"""Convert Excel spreadsheets (.xlsx, .xls) to PDF using LibreOffice."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.registry import ProgressCallback, ToolResult, tool
from tools.convert._libreoffice import convert_to_pdf_with_libreoffice


@tool(
    slug="excel-to-pdf",
    title="Excel to PDF",
    category="convert",
    accepts=["xlsx", "xls"],
    multiple=False,
    options=[],
    description="Convert Excel (.xlsx, .xls) spreadsheets into a PDF.",
)
def excel_to_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Convert an Excel spreadsheet to ``spreadsheet.pdf`` via LibreOffice."""
    del options
    progress_cb(25, "Converting Excel workbook with LibreOffice")
    output_path = convert_to_pdf_with_libreoffice(input_paths[0], output_dir, "spreadsheet.pdf")
    progress_cb(95, "Finalizing PDF")
    return ToolResult(
        output_path=output_path,
        filename="spreadsheet.pdf",
        media_type="application/pdf",
    )
