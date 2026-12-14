"""Sanitize a PDF by removing metadata, JavaScript, embedded files, and annotations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="sanitize",
    title="Sanitize PDF",
    category="security",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "remove_metadata",
            "label": "Remove Metadata & XMP",
            "type": "boolean",
            "default": True,
        },
        {
            "name": "remove_javascript",
            "label": "Remove JavaScript & Actions",
            "type": "boolean",
            "default": True,
        },
        {
            "name": "remove_attachments",
            "label": "Remove Embedded Files",
            "type": "boolean",
            "default": True,
        },
        {
            "name": "remove_annotations",
            "label": "Remove Comments & Annotations",
            "type": "boolean",
            "default": True,
        },
        {
            "name": "remove_links",
            "label": "Remove Hyperlinks",
            "type": "boolean",
            "default": False,
        },
    ],
    description="Strip hidden metadata, scripts, attachments, and annotations from a PDF.",
)
def sanitize_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Scrub sensitive metadata, scripts, embedded files, and annotations from a PDF."""
    rm_meta = bool(options.get("remove_metadata", True))
    rm_js = bool(options.get("remove_javascript", True))
    rm_files = bool(options.get("remove_attachments", True))
    rm_annots = bool(options.get("remove_annotations", True))
    rm_links = bool(options.get("remove_links", False))

    output_path = output_dir / "sanitized.pdf"
    progress_cb(25, "Scrubbing active and hidden PDF content")

    with fitz.open(str(input_paths[0])) as doc:
        doc.scrub(
            attached_files=rm_files,
            clean_pages=False,
            embedded_files=rm_files,
            hidden_text=False,
            javascript=rm_js,
            metadata=rm_meta,
            redactions=False,
            redact_images=0,
            remove_links=rm_links,
            reset_fields=False,
            reset_responses=True,
            thumbnails=True,
            xml_metadata=rm_meta,
        )
        if rm_meta:
            doc.set_metadata({})
        if rm_annots:
            for page in doc:
                for annot in list(page.annots() or []):
                    page.delete_annot(annot)
        progress_cb(85, "Saving sanitized PDF")
        doc.save(str(output_path), garbage=4, deflate=True)

    return ToolResult(
        output_path=output_path,
        filename="sanitized.pdf",
        media_type="application/pdf",
    )
