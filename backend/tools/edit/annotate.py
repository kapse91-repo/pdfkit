"""Add sticky notes, underlines, or strikeout annotations to PDF pages."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError
from tools.organize._pages import parse_page_selection


@tool(
    slug="annotate",
    title="Annotate PDF",
    category="edit",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "kind",
            "label": "Annotation Type",
            "type": "select",
            "default": "note",
            "choices": [
                {"value": "note", "label": "Sticky Note Comment"},
                {"value": "underline", "label": "Underline Matching Text"},
                {"value": "strikeout", "label": "Strikeout Matching Text"},
            ],
        },
        {
            "name": "text",
            "label": "Comment / Search Text",
            "type": "text",
            "default": "",
            "required": True,
            "placeholder": "Comment for sticky note, or phrase to underline/strikeout",
        },
        {
            "name": "pages",
            "label": "Pages",
            "type": "text",
            "default": "1",
            "placeholder": "1, all, or 1-3",
        },
    ],
    description="Add sticky-note comments, underlines, or strikeout annotations to a PDF.",
)
def annotate_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Insert sticky notes, underlines, or strikeouts on selected PDF pages."""
    kind = str(options.get("kind") or "note")
    text = str(options.get("text") or "").strip()
    if not text:
        raise ValidationError("Annotation text is required.", status_code=422, code="empty_annotation")

    output_path = output_dir / "annotated.pdf"
    with fitz.open(str(input_paths[0])) as doc:
        total = len(doc)
        target_indices = set(parse_page_selection(str(options.get("pages") or "1"), total))

        for idx in sorted(target_indices):
            page = doc[idx]
            if kind == "note":
                page.add_text_annot(fitz.Point(36, 48), text)
            else:
                for rect in page.search_for(text):
                    if kind == "strikeout":
                        page.add_strikeout_annot(rect)
                    else:
                        page.add_underline_annot(rect)
            progress_cb(int(((idx + 1) / max(1, total)) * 90), f"Annotated page {idx + 1}")

        doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="annotated.pdf",
        media_type="application/pdf",
    )
