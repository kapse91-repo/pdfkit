"""Add clickable hyperlinks or remove all links from PDF pages."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError
from tools.organize._pages import parse_page_selection


@tool(
    slug="links",
    title="Manage PDF Links",
    category="edit",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "action",
            "label": "Link Action",
            "type": "select",
            "default": "add",
            "choices": [
                {"value": "add", "label": "Add Clickable Link on Matching Text"},
                {"value": "remove_all", "label": "Remove All Hyperlinks"},
            ],
        },
        {
            "name": "match_text",
            "label": "Target Text to Link",
            "type": "text",
            "default": "",
            "placeholder": "e.g. Visit Website (required for Add mode)",
        },
        {
            "name": "url",
            "label": "Destination URL",
            "type": "text",
            "default": "",
            "placeholder": "https://example.com",
        },
        {
            "name": "pages",
            "label": "Pages",
            "type": "text",
            "default": "all",
            "placeholder": "all or 1-3",
        },
    ],
    description="Attach clickable HTTPS links to phrases or strip all hyperlinks from a PDF.",
)
def manage_pdf_links(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Add URI link annotations to matching text or remove existing links."""
    action = str(options.get("action") or "add")
    match_text = str(options.get("match_text") or "").strip()
    url = str(options.get("url") or "").strip()

    if action == "add":
        if not match_text:
            raise ValidationError("Target text is required to add a link.", status_code=422, code="empty_match_text")
        if not (url.startswith("https://") or url.startswith("http://")):
            raise ValidationError("URL must start with https:// or http://.", status_code=422, code="invalid_url")

    output_path = output_dir / "links_updated.pdf"
    with fitz.open(str(input_paths[0])) as doc:
        total = len(doc)
        target_indices = set(parse_page_selection(str(options.get("pages") or "all"), total))

        for idx in sorted(target_indices):
            page = doc[idx]
            if action == "remove_all":
                for link in list(page.get_links()):
                    page.delete_link(link)
            else:
                for rect in page.search_for(match_text):
                    page.insert_link({"kind": fitz.LINK_URI, "from": rect, "uri": url})
            progress_cb(int(((idx + 1) / max(1, total)) * 90), f"Processed page {idx + 1}")

        doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="links_updated.pdf",
        media_type="application/pdf",
    )
