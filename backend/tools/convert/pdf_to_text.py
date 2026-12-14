"""Extract plain UTF-8 text from PDF pages."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="pdf-to-text",
    title="PDF to Text",
    category="convert",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "include_page_headers",
            "label": "Include Page Separators",
            "type": "boolean",
            "default": True,
        }
    ],
    description="Extract all embedded text from a PDF into a clean .txt file.",
)
def pdf_to_text(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Extract UTF-8 text from every PDF page into ``extracted.txt``."""
    include_headers = bool(options.get("include_page_headers", True))
    chunks: list[str] = []

    with fitz.open(str(input_paths[0])) as doc:
        total = len(doc)
        for idx, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            if include_headers:
                chunks.append(f"--- Page {idx} ---\n{text}")
            else:
                chunks.append(text)
            progress_cb(int((idx / max(1, total)) * 90), f"Extracted page {idx} of {total}")

    output_path = output_dir / "extracted.txt"
    output_path.write_text("\n\n".join(chunks) + "\n", encoding="utf-8")
    return ToolResult(
        output_path=output_path,
        filename="extracted.txt",
        media_type="text/plain; charset=utf-8",
    )
