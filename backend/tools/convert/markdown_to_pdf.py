"""Convert Markdown (.md) files into styled PDF documents."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz
import markdown

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="markdown-to-pdf",
    title="Markdown to PDF",
    category="convert",
    accepts=["md", "txt"],
    multiple=False,
    options=[
        {
            "name": "page_size",
            "label": "Page Size",
            "type": "select",
            "default": "a4",
            "choices": [
                {"value": "a4", "label": "A4"},
                {"value": "letter", "label": "US Letter"},
            ],
        }
    ],
    description="Render Markdown headings, lists, tables, and code blocks into a clean PDF.",
)
def markdown_to_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Convert a Markdown document to ``markdown.pdf`` via ``markdown`` + PyMuPDF Story."""
    page_size = str(options.get("page_size") or "a4").lower()
    mediabox = fitz.paper_rect("letter" if page_size == "letter" else "a4")
    where = mediabox + (40, 40, -40, -40)

    raw_md = input_paths[0].read_text(encoding="utf-8", errors="replace")
    progress_cb(30, "Rendering Markdown to HTML")
    body_html = markdown.markdown(raw_md, extensions=["tables", "fenced_code"])
    styled_html = (
        "<html><head><style>"
        "body{font-family:sans-serif;font-size:10.5pt;line-height:1.5;color:#1e293b;}"
        "pre,code{font-family:monospace;background:#f1f5f9;padding:2px 4px;}"
        "table{border-collapse:collapse;width:100%;margin:8px 0;}"
        "th,td{border:1px solid #cbd5e1;padding:6px;text-align:left;}"
        "</style></head><body>"
        f"{body_html}</body></html>"
    )

    output_path = output_dir / "markdown.pdf"
    progress_cb(65, "Generating PDF pages")
    story = fitz.Story(html=styled_html)
    writer = fitz.DocumentWriter(str(output_path))
    try:
        more = True
        pages = 0
        while more and pages < 300:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev, None)
            writer.end_page()
            pages += 1
    finally:
        writer.close()

    return ToolResult(
        output_path=output_path,
        filename="markdown.pdf",
        media_type="application/pdf",
    )
