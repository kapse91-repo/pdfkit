"""Split a PDF into separate documents by page ranges, intervals, or single pages."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter

from core.registry import ProgressCallback, ToolResult, tool
from tools.organize._pages import parse_split_groups


@tool(
    slug="split",
    title="Split PDF",
    category="organize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "mode",
            "label": "Split Mode",
            "type": "select",
            "default": "all",
            "choices": [
                {"value": "all", "label": "Every Single Page"},
                {"value": "every_n", "label": "Every N Pages"},
                {"value": "ranges", "label": "Custom Page Ranges"},
            ],
        },
        {
            "name": "every_n",
            "label": "Pages per File",
            "type": "number",
            "default": 1,
            "min": 1,
            "max": 500,
            "step": 1,
            "description": "Used when Split Mode is 'Every N Pages'.",
        },
        {
            "name": "ranges",
            "label": "Page Ranges",
            "type": "text",
            "default": "",
            "placeholder": "e.g. 1-2, 3-5",
            "description": "Comma-separated ranges when Split Mode is 'Custom Page Ranges'.",
        },
    ],
    description="Split a PDF into individual pages, fixed-size chunks, or custom ranges.",
)
def split_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Split a PDF file and return either a single PDF or a ZIP archive of PDFs."""
    reader = PdfReader(str(input_paths[0]))
    total_pages = len(reader.pages)
    mode = str(options.get("mode") or "all")

    if mode == "ranges":
        groups = parse_split_groups(str(options.get("ranges") or ""), total_pages)
    elif mode == "every_n":
        chunk_size = max(1, int(options.get("every_n") or 1))
        groups = [
            list(range(start, min(start + chunk_size, total_pages)))
            for start in range(0, total_pages, chunk_size)
        ]
    else:
        groups = [[idx] for idx in range(total_pages)]

    part_paths: list[Path] = []
    parts_dir = output_dir / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)

    for idx, page_indices in enumerate(groups, start=1):
        writer = PdfWriter()
        for page_idx in page_indices:
            writer.add_page(reader.pages[page_idx])
        part_path = parts_dir / f"split_part_{idx:03d}.pdf"
        with part_path.open("wb") as handle:
            writer.write(handle)
        part_paths.append(part_path)
        progress_cb(int((idx / len(groups)) * 85), f"Created part {idx} of {len(groups)}")

    if len(part_paths) == 1:
        single_out = output_dir / "split.pdf"
        part_paths[0].replace(single_out)
        return ToolResult(
            output_path=single_out,
            filename="split.pdf",
            media_type="application/pdf",
        )

    zip_path = output_dir / "split_pages.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for part_path in part_paths:
            archive.write(part_path, arcname=part_path.name)

    progress_cb(95, "Packaged split PDFs into ZIP")
    return ToolResult(
        output_path=zip_path,
        filename="split_pages.zip",
        media_type="application/zip",
    )
