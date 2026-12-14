"""Convert HTML files to PDF safely using PyMuPDF Story."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool

_SCRIPT_RE = re.compile(r"<\s*script\b[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL)
_EXTERNAL_URL_RE = re.compile(
    r"""(src|href|action|data)\s*=\s*(["'])\s*(?:file:|javascript:|https?:|//)[^"']*\2""",
    re.IGNORECASE,
)
_CSS_URL_RE = re.compile(
    r"""url\(\s*["']?\s*(?:file:|https?:|//)[^)]*\)""",
    re.IGNORECASE,
)


def _sanitize_html(raw_html: str) -> str:
    """Strip scripts and external/local file URLs before rendering to prevent SSRF/LFI."""
    cleaned = _SCRIPT_RE.sub("", raw_html)
    cleaned = _EXTERNAL_URL_RE.sub(r"\1=\2#\2", cleaned)
    cleaned = _CSS_URL_RE.sub("none", cleaned)
    return cleaned


@tool(
    slug="html-to-pdf",
    title="HTML to PDF",
    category="convert",
    accepts=["html"],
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
    description="Convert an HTML file into a formatted PDF document.",
)
def html_to_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Sanitize uploaded HTML and render it to ``webpage.pdf`` via PyMuPDF Story."""
    page_size = str(options.get("page_size") or "a4").lower()
    mediabox = fitz.paper_rect("letter" if page_size == "letter" else "a4")
    where = mediabox + (36, 36, -36, -36)

    progress_cb(20, "Sanitizing HTML input")
    raw_text = input_paths[0].read_text(encoding="utf-8", errors="replace")
    cleaned_html = _sanitize_html(raw_text)

    output_path = output_dir / "webpage.pdf"
    progress_cb(55, "Rendering HTML to PDF")
    story = fitz.Story(html=cleaned_html)
    writer = fitz.DocumentWriter(str(output_path))
    try:
        more = True
        pages_written = 0
        while more and pages_written < 500:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev, None)
            writer.end_page()
            pages_written += 1
    finally:
        writer.close()

    progress_cb(95, "Finalizing PDF")
    return ToolResult(
        output_path=output_path,
        filename="webpage.pdf",
        media_type="application/pdf",
    )
