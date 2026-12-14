"""Edit or clear PDF document metadata fields."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="metadata",
    title="Edit PDF Metadata",
    category="edit",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "action",
            "label": "Metadata Action",
            "type": "select",
            "default": "update",
            "choices": [
                {"value": "update", "label": "Update Metadata Fields"},
                {"value": "clear", "label": "Clear All Metadata"},
            ],
        },
        {
            "name": "title",
            "label": "Title",
            "type": "text",
            "default": "",
            "placeholder": "Document title (leave empty to keep existing)",
        },
        {
            "name": "author",
            "label": "Author",
            "type": "text",
            "default": "",
            "placeholder": "Author name",
        },
        {
            "name": "subject",
            "label": "Subject",
            "type": "text",
            "default": "",
            "placeholder": "Subject / summary",
        },
        {
            "name": "keywords",
            "label": "Keywords",
            "type": "text",
            "default": "",
            "placeholder": "Comma-separated keywords",
        },
        {
            "name": "creator",
            "label": "Creator Application",
            "type": "text",
            "default": "",
            "placeholder": "e.g. PDFKit",
        },
    ],
    description="Update or remove PDF metadata properties (Title, Author, Subject, Keywords).",
)
def edit_metadata(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Update or clear PDF metadata dictionary and XMP stream."""
    action = str(options.get("action") or "update")
    output_path = output_dir / "metadata_updated.pdf"
    progress_cb(35, "Updating PDF metadata")

    with fitz.open(str(input_paths[0])) as doc:
        if action == "clear":
            doc.set_metadata({})
            doc.del_xml_metadata()
        else:
            current = dict(doc.metadata or {})
            for key in ("title", "author", "subject", "keywords", "creator"):
                val = str(options.get(key) or "").strip()
                if val:
                    current[key] = val
            doc.set_metadata(current)
        doc.save(str(output_path))

    progress_cb(95, "Finalizing PDF")
    return ToolResult(
        output_path=output_path,
        filename="metadata_updated.pdf",
        media_type="application/pdf",
    )
