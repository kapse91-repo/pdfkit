"""Convert plain text (.txt) files into formatted PDF documents."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="text-to-pdf",
    title="Text to PDF",
    category="convert",
    accepts=["txt"],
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
        },
        {
            "name": "font_size",
            "label": "Font Size",
            "type": "number",
            "default": 11,
            "min": 8,
            "max": 24,
            "step": 1,
        },
    ],
    description="Convert a plain UTF-8 text file into a readable PDF document.",
)
def text_to_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Convert plain text to ``text.pdf`` via PyMuPDF Story."""
    page_size = str(options.get("page_size") or "a4").lower()
    font_size = float(options.get("font_size") or 11)
    mediabox = fitz.paper_rect("letter" if page_size == "letter" else "a4")
    where = mediabox + (40, 40, -40, -40)

    raw_text = input_paths[0].read_text(encoding="utf-8", errors="replace")
    progress_cb(30, "Formatting text pages")
    lines_html = "".join(
        f"<p style='margin:0 0 4pt 0;'>{html.escape(line)}</p>" if line.strip() else "<br/>"
        for line in raw_text.splitlines()
    )
    doc_html = (
        f"<html><body style='font-family:monospace;font-size:{font_size}pt;line-height:1.4;'>"
        f"{lines_html or '<p></p>'}</body></html>"
    )

    output_path = output_dir / "text.pdf"
    story = fitz.Story(html=doc_html)
    writer = fitz.DocumentWriter(str(output_path))
    try:
        more = True
        pages = 0
        while more and pages < 400:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev, None)
            writer.end_page()
            pages += 1
    finally:
        writer.close()

    progress_cb(95, "Finalizing PDF")
    return ToolResult(
        output_path=output_path,
        filename="text.pdf",
        media_type="application/pdf",
    )
