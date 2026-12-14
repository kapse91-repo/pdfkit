"""Convert PDF pages into a clean, self-contained HTML document."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="pdf-to-html",
    title="PDF to HTML",
    category="convert",
    accepts=["pdf"],
    multiple=False,
    options=[],
    description="Export PDF pages into an HTML web document.",
)
def pdf_to_html(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Convert each PDF page into structured HTML wrapped in a single ``document.html``."""
    del options
    sections: list[str] = []
    with fitz.open(str(input_paths[0])) as doc:
        total = len(doc)
        for idx, page in enumerate(doc, start=1):
            page_html = page.get_text("html")
            sections.append(f"<section data-page='{idx}'>{page_html}</section>")
            progress_cb(int((idx / max(1, total)) * 90), f"Converted page {idx} of {total}")

    full_html = (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'/>"
        "<title>PDFKit Export</title>"
        "<style>body{font-family:sans-serif;max-width:900px;margin:24px auto;padding:0 16px;}"
        "section{border-bottom:1px solid #e2e8f0;padding-bottom:24px;margin-bottom:24px;}</style>"
        "</head><body>"
        + "\n".join(sections)
        + "</body></html>\n"
    )
    output_path = output_dir / "document.html"
    output_path.write_text(full_html, encoding="utf-8")
    return ToolResult(
        output_path=output_path,
        filename="document.html",
        media_type="text/html; charset=utf-8",
    )
