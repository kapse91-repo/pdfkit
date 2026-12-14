"""Delete selected pages from a PDF document."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError
from tools.organize._pages import parse_page_selection


@tool(
    slug="delete-pages",
    title="Delete Pages",
    category="organize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "pages",
            "label": "Pages to Delete",
            "type": "text",
            "default": "",
            "required": True,
            "placeholder": "e.g. 2, 4-6",
        }
    ],
    description="Remove specific pages or page ranges from a PDF.",
)
def delete_pages(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Delete specified pages from a PDF while keeping at least one page."""
    reader = PdfReader(str(input_paths[0]))
    total_pages = len(reader.pages)
    to_delete = set(parse_page_selection(str(options.get("pages") or ""), total_pages))

    if len(to_delete) >= total_pages:
        raise ValidationError(
            "Cannot delete all pages from the PDF.",
            status_code=422,
            code="cannot_delete_all_pages",
        )

    writer = PdfWriter()
    for idx, page in enumerate(reader.pages):
        if idx not in to_delete:
            writer.add_page(page)
        progress_cb(int(((idx + 1) / total_pages) * 90), f"Processed page {idx + 1} of {total_pages}")

    output_path = output_dir / "pages_deleted.pdf"
    with output_path.open("wb") as handle:
        writer.write(handle)

    return ToolResult(
        output_path=output_path,
        filename="pages_deleted.pdf",
        media_type="application/pdf",
    )
