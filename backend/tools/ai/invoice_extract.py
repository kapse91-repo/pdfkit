"""Extract structured invoice fields and line items from PDFs via AI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from core.registry import ProgressCallback, ToolResult, tool
from tools.ai._llm import call_openai_chat, extract_pdf_text_pages, parse_llm_json


@tool(
    slug="invoice-extract",
    title="AI Invoice Extract",
    category="ai",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "output_format",
            "label": "Output Format",
            "type": "select",
            "default": "json",
            "choices": [
                {"value": "json", "label": "JSON (.json)"},
                {"value": "xlsx", "label": "Excel (.xlsx)"},
            ],
        }
    ],
    description="Extract vendor, dates, totals, taxes, and line items from PDF invoices.",
)
def ai_invoice_extract(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Extract structured invoice fields from a PDF via ``OPENAI_API_KEY``."""
    output_format = str(options.get("output_format") or "json")
    progress_cb(20, "Extracting invoice text")
    pages = extract_pdf_text_pages(input_paths[0], ocr_fallback=True)
    combined = "\n\n".join(f"[Page {p}]\n{txt}" for p, txt in pages)

    system_prompt = (
        "Extract invoice data into strict JSON with schema: "
        '{"vendor_name": "string|null", "invoice_number": "string|null", '
        '"invoice_date": "string|null", "due_date": "string|null", '
        '"currency": "string|null", "subtotal": "number|string|null", '
        '"tax": "number|string|null", "total": "number|string|null", '
        '"line_items": [{"description": "string", "quantity": "number|string|null", '
        '"unit_price": "number|string|null", "amount": "number|string|null"}]}. '
        "Return ONLY valid JSON."
    )
    progress_cb(60, "Extracting invoice fields with AI")
    raw_json = call_openai_chat(system_prompt, combined, json_mode=True, temperature=0.0)
    parsed = parse_llm_json(raw_json)

    if output_format == "xlsx":
        wb = Workbook()
        summary_ws = wb.active
        summary_ws.title = "Invoice_Summary"
        summary_ws.append(["Field", "Value"])
        for field in (
            "vendor_name",
            "invoice_number",
            "invoice_date",
            "due_date",
            "currency",
            "subtotal",
            "tax",
            "total",
        ):
            summary_ws.append([field, parsed.get(field) if parsed.get(field) is not None else ""])

        items_ws = wb.create_sheet("Line_Items")
        items_ws.append(["Description", "Quantity", "Unit Price", "Amount"])
        for item in parsed.get("line_items") or []:
            if isinstance(item, dict):
                items_ws.append(
                    [
                        item.get("description") or "",
                        item.get("quantity") if item.get("quantity") is not None else "",
                        item.get("unit_price") if item.get("unit_price") is not None else "",
                        item.get("amount") if item.get("amount") is not None else "",
                    ]
                )

        output_path = output_dir / "invoice.xlsx"
        wb.save(str(output_path))
        return ToolResult(
            output_path=output_path,
            filename="invoice.xlsx",
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    output_path = output_dir / "invoice.json"
    output_path.write_text(json.dumps(parsed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return ToolResult(output_path=output_path, filename="invoice.json", media_type="application/json")
