"""Extract structured tables from PDF documents using an OpenAI-compatible LLM."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import fitz
from openpyxl import Workbook

from core.registry import ProgressCallback, ToolResult, tool
from tools.ai._llm import call_openai_chat, extract_pdf_text_pages, parse_llm_json
from tools.organize._pages import parse_page_selection


@tool(
    slug="table-extract",
    title="AI Table Extract",
    category="ai",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "pages",
            "label": "Pages to Extract",
            "type": "text",
            "default": "all",
            "placeholder": "all or 1-5",
        },
        {
            "name": "output_format",
            "label": "Output Format",
            "type": "select",
            "default": "xlsx",
            "choices": [
                {"value": "xlsx", "label": "Excel (.xlsx)"},
                {"value": "json", "label": "JSON (.json)"},
                {"value": "csv", "label": "CSV (.csv)"},
            ],
        },
    ],
    description="Use AI to extract clean structured tables from messy or borderless PDFs.",
)
def ai_table_extract(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Extract structured tables from PDF text via ``OPENAI_API_KEY``."""
    pages_spec = str(options.get("pages") or "all")
    output_format = str(options.get("output_format") or "xlsx")

    with fitz.open(str(input_paths[0])) as doc:
        selected = parse_page_selection(pages_spec, len(doc))

    progress_cb(20, "Extracting text from PDF")
    pages = extract_pdf_text_pages(input_paths[0], selected)
    combined = "\n\n".join(f"[Page {p}]\n{txt}" for p, txt in pages)

    system_prompt = (
        "Extract all tabular data from the document into strict JSON with schema: "
        '{"tables": [{"title": "string", "headers": ["col1", "col2"], "rows": [["v1", "v2"]]}]}. '
        "Return ONLY valid JSON."
    )
    progress_cb(55, "Extracting structured tables with AI")
    raw_json = call_openai_chat(system_prompt, combined, json_mode=True, temperature=0.0)
    parsed = parse_llm_json(raw_json)
    tables = parsed.get("tables")
    if not isinstance(tables, list):
        tables = []

    if output_format == "json":
        output_path = output_dir / "extracted_tables.json"
        output_path.write_text(json.dumps(parsed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return ToolResult(output_path=output_path, filename="extracted_tables.json", media_type="application/json")

    if output_format == "csv":
        output_path = output_dir / "extracted_tables.csv"
        with output_path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            for idx, tbl in enumerate(tables, start=1):
                if not isinstance(tbl, dict):
                    continue
                if idx > 1:
                    writer.writerow([])
                headers = tbl.get("headers") or []
                if headers:
                    writer.writerow([str(h) for h in headers])
                for row in tbl.get("rows") or []:
                    if isinstance(row, list):
                        writer.writerow([str(cell) for cell in row])
        return ToolResult(output_path=output_path, filename="extracted_tables.csv", media_type="text/csv; charset=utf-8")

    workbook = Workbook()
    default_ws = workbook.active
    created = 0
    for idx, tbl in enumerate(tables, start=1):
        if not isinstance(tbl, dict):
            continue
        title = str(tbl.get("title") or f"Table_{idx}")[:28] or f"Table_{idx}"
        safe_title = "".join(ch if ch not in r'[]:*?/\\' else "_" for ch in title)
        ws = workbook.create_sheet(safe_title)
        headers = tbl.get("headers") or []
        if headers:
            ws.append([str(h) for h in headers])
        for row in tbl.get("rows") or []:
            if isinstance(row, list):
                ws.append([cell if cell is not None else "" for cell in row])
        created += 1

    if created > 0:
        workbook.remove(default_ws)
    else:
        default_ws.title = "Tables"
        default_ws.append(["No tables detected"])

    output_path = output_dir / "extracted_tables.xlsx"
    workbook.save(str(output_path))
    return ToolResult(
        output_path=output_path,
        filename="extracted_tables.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
