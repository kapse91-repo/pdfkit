"""Extract specific pages from a PDF document."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter

from core.registry import ProgressCallback, ToolResult, tool
from tools.organize._pages import parse_page_selection


@tool(
    slug="extract-pages",
    title="Extract Pages",
    category="organize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "pages",
            "label": "Pages to Extract",
            "type": "text",
            "default": "1",
            "required": True,
            "placeholder": "e.g. 1-3, 5",
        }
    ],
    description="Save only selected pages from a PDF into a new document.",
)
def extract_pages(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Extract specified 1-based pages from a PDF into ``extracted.pdf``."""
    reader = PdfReader(str(input_paths[0]))
    total_pages = len(reader.pages)
    selected = parse_page_selection(str(options.get("pages") or ""), total_pages)

    writer = PdfWriter()
    for count, idx in enumerate(selected, start=1):
        writer.add_page(reader.pages[idx])
        progress_cb(int((count / len(selected)) * 90), f"Extracted page {count} of {len(selected)}")

    output_path = output_dir / "extracted.pdf"
    with output_path.open("wb") as handle:
        writer.write(handle)

    return ToolResult(
        output_path=output_path,
        filename="extracted.pdf",
        media_type="application/pdf",
    )
