"""Permanently redact matching words or phrases from a PDF document."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError
from tools.organize._pages import parse_page_selection


@tool(
    slug="redact",
    title="Redact PDF",
    category="security",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "terms",
            "label": "Terms to Redact",
            "type": "text",
            "default": "",
            "required": True,
            "placeholder": "Comma-separated text, e.g. SSN, Secret, 1234",
        },
        {
            "name": "case_sensitive",
            "label": "Case Sensitive",
            "type": "boolean",
            "default": False,
        },
        {
            "name": "pages",
            "label": "Pages",
            "type": "text",
            "default": "all",
            "placeholder": "all or 1-3, 5",
        },
    ],
    description="Irreversibly remove sensitive words or phrases and cover them with black bars.",
)
def redact_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Search and permanently apply PDF redactions for specified terms."""
    raw_terms = str(options.get("terms") or "")
    terms = [term.strip() for term in raw_terms.split(",") if term.strip()]
    if not terms:
        raise ValidationError(
            "Provide at least one term to redact.",
            status_code=422,
            code="empty_redact_terms",
        )

    case_sensitive = bool(options.get("case_sensitive", False))
    flags = 0 if case_sensitive else fitz.TEXT_DEHYPHENATE
    output_path = output_dir / "redacted.pdf"

    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        target_indices = set(parse_page_selection(str(options.get("pages") or "all"), total_pages))

        for idx in sorted(target_indices):
            page = doc[idx]
            added = False
            for term in terms:
                if case_sensitive:
                    matches = page.search_for(term, flags=flags)
                    for rect in matches:
                        if term in page.get_textbox(rect):
                            page.add_redact_annot(rect, fill=(0, 0, 0))
                            added = True
                else:
                    for rect in page.search_for(term, flags=flags):
                        page.add_redact_annot(rect, fill=(0, 0, 0))
                        added = True
            if added:
                page.apply_redactions()
            progress_cb(int(((idx + 1) / max(1, total_pages)) * 90), f"Redacted page {idx + 1}")

        doc.save(str(output_path), garbage=3, deflate=True)

    return ToolResult(
        output_path=output_path,
        filename="redacted.pdf",
        media_type="application/pdf",
    )
