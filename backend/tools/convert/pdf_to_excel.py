"""Extract tables and text from PDF pages into an Excel (.xlsx) workbook."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz
from openpyxl import Workbook

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="pdf-to-excel",
    title="PDF to Excel",
    category="convert",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "sheet_mode",
            "label": "Sheet Layout",
            "type": "select",
            "default": "per_page",
            "choices": [
                {"value": "per_page", "label": "One Sheet per Page"},
                {"value": "single", "label": "Combine into Single Sheet"},
            ],
        }
    ],
    description="Extract tables (or structured text lines) from PDF into Excel (.xlsx).",
)
def pdf_to_excel(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Extract PDF tables into ``tables.xlsx`` with text-line fallback for unbordered pages."""
    sheet_mode = str(options.get("sheet_mode") or "per_page")
    workbook = Workbook()
    default_sheet = workbook.active
    single_sheet = default_sheet if sheet_mode == "single" else None
    if single_sheet is not None:
        single_sheet.title = "Extracted"

    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        for page_num, page in enumerate(doc, start=1):
            ws = single_sheet if single_sheet is not None else workbook.create_sheet(f"Page_{page_num}")
            found = page.find_tables()
            tables = list(found.tables) if found else []

            if tables:
                for table in tables:
                    for row in table.extract():
                        ws.append([cell if cell is not None else "" for cell in row])
                    ws.append([])
            else:
                for line in page.get_text("text").splitlines():
                    stripped = line.strip()
                    if stripped:
                        ws.append([stripped])

            progress_cb(
                int((page_num / max(1, total_pages)) * 85),
                f"Extracted page {page_num} of {total_pages}",
            )

    if sheet_mode != "single" and len(workbook.sheetnames) > 1:
        workbook.remove(default_sheet)

    output_path = output_dir / "tables.xlsx"
    workbook.save(str(output_path))
    progress_cb(95, "Finalizing Excel workbook")
    return ToolResult(
        output_path=output_path,
        filename="tables.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
