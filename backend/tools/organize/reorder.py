"""Reorder pages in a PDF document."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter

from core.registry import ProgressCallback, ToolResult, tool
from tools.organize._pages import parse_page_selection


@tool(
    slug="reorder",
    title="Reorder Pages",
    category="organize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "order",
            "label": "New Page Order",
            "type": "text",
            "default": "",
            "required": True,
            "placeholder": "e.g. 3, 1, 2 or 5-1",
        }
    ],
    description="Rearrange PDF pages in any custom order (supports reverse ranges).",
)
def reorder_pages(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Reorder pages of a PDF according to a custom 1-based page list."""
    reader = PdfReader(str(input_paths[0]))
    total_pages = len(reader.pages)
    ordered_indices = parse_page_selection(
        str(options.get("order") or ""),
        total_pages,
        allow_reverse=True,
    )

    writer = PdfWriter()
    for count, idx in enumerate(ordered_indices, start=1):
        writer.add_page(reader.pages[idx])
        progress_cb(
            int((count / len(ordered_indices)) * 90),
            f"Placed page {count} of {len(ordered_indices)}",
        )

    output_path = output_dir / "reordered.pdf"
    with output_path.open("wb") as handle:
        writer.write(handle)

    return ToolResult(
        output_path=output_path,
        filename="reordered.pdf",
        media_type="application/pdf",
    )
