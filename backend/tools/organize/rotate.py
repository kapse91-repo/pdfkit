"""Rotate pages in a PDF document."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter

from core.registry import ProgressCallback, ToolResult, tool
from tools.organize._pages import parse_page_selection


@tool(
    slug="rotate",
    title="Rotate PDF",
    category="organize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "angle",
            "label": "Clockwise Rotation",
            "type": "select",
            "default": "90",
            "choices": [
                {"value": "90", "label": "90 degrees"},
                {"value": "180", "label": "180 degrees"},
                {"value": "270", "label": "270 degrees"},
            ],
        },
        {
            "name": "pages",
            "label": "Pages to Rotate",
            "type": "text",
            "default": "all",
            "placeholder": "all or 1-3, 5",
        },
    ],
    description="Rotate all or selected pages of a PDF clockwise.",
)
def rotate_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Rotate selected pages clockwise by 90, 180, or 270 degrees."""
    reader = PdfReader(str(input_paths[0]))
    total_pages = len(reader.pages)
    angle = int(options.get("angle") or 90)
    target_indices = set(parse_page_selection(str(options.get("pages") or "all"), total_pages))

    writer = PdfWriter()
    for idx, page in enumerate(reader.pages):
        if idx in target_indices:
            page.rotate(angle)
        writer.add_page(page)
        progress_cb(int(((idx + 1) / total_pages) * 90), f"Processed page {idx + 1} of {total_pages}")

    output_path = output_dir / "rotated.pdf"
    with output_path.open("wb") as handle:
        writer.write(handle)

    return ToolResult(
        output_path=output_path,
        filename="rotated.pdf",
        media_type="application/pdf",
    )
