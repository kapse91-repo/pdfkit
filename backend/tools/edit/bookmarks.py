"""Add, auto-generate, or clear PDF outline bookmarks."""

from __future__ import annotations

from pathlib import Path
from statistics import median
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError


def _parse_bookmark_entries(raw: str, total_pages: int) -> list[list[Any]]:
    entries: list[list[Any]] = []
    for chunk in raw.replace("\n", ";").split(";"):
        part = chunk.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValidationError(
                f"Invalid bookmark entry '{part}'. Expected 'page: Title'.",
                status_code=422,
                code="invalid_bookmark_entry",
            )
        page_str, title = part.split(":", 1)
        try:
            page_num = int(page_str.strip())
        except ValueError as exc:
            raise ValidationError(
                f"Invalid page number '{page_str.strip()}' in bookmarks.",
                status_code=422,
                code="invalid_bookmark_page",
            ) from exc
        if page_num < 1 or page_num > total_pages:
            raise ValidationError(
                f"Bookmark page {page_num} is out of bounds (1-{total_pages}).",
                status_code=422,
                code="bookmark_out_of_bounds",
            )
        cleaned_title = title.strip()
        if cleaned_title:
            entries.append([1, cleaned_title, page_num])

    if not entries:
        raise ValidationError("No valid bookmark entries provided.", status_code=422, code="empty_bookmarks")
    return entries


def _auto_detect_toc(doc: fitz.Document) -> list[list[Any]]:
    all_sizes: list[float] = []
    page_spans: list[tuple[int, float, str]] = []
    for page_num, page in enumerate(doc, start=1):
        blocks = page.get_text("dict").get("blocks", [])
        for block in blocks:
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                if not spans:
                    continue
                text = "".join(span.get("text", "") for span in spans).strip()
                if not text or len(text) > 100:
                    continue
                max_size = max(float(span.get("size", 0)) for span in spans)
                all_sizes.append(max_size)
                page_spans.append((page_num, max_size, text))

    if not all_sizes:
        return [[1, f"Page {idx}", idx] for idx in range(1, len(doc) + 1)]

    threshold = median(all_sizes) * 1.15
    seen_pages: set[int] = set()
    toc: list[list[Any]] = []
    for page_num, size, text in page_spans:
        if size >= threshold and page_num not in seen_pages:
            toc.append([1, text, page_num])
            seen_pages.add(page_num)

    if not toc:
        toc = [[1, f"Page {idx}", idx] for idx in range(1, len(doc) + 1)]
    return toc


@tool(
    slug="bookmarks",
    title="PDF Bookmarks",
    category="edit",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "action",
            "label": "Bookmark Action",
            "type": "select",
            "default": "add",
            "choices": [
                {"value": "add", "label": "Set Bookmarks from List"},
                {"value": "auto", "label": "Auto-Generate from Headings"},
                {"value": "clear", "label": "Remove All Bookmarks"},
            ],
        },
        {
            "name": "entries",
            "label": "Bookmark Entries (page: Title)",
            "type": "text",
            "default": "",
            "placeholder": "e.g. 1: Introduction; 3: Chapter 1; 7: Conclusion",
            "description": "Used when Action is 'Set Bookmarks from List'.",
        },
    ],
    description="Add custom outline bookmarks, auto-detect headings, or clear bookmarks.",
)
def manage_bookmarks(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Set, auto-generate, or clear a PDF's outline table of contents."""
    action = str(options.get("action") or "add")
    output_path = output_dir / "bookmarked.pdf"

    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        progress_cb(30, "Processing PDF bookmarks")
        if action == "clear":
            doc.set_toc([])
        elif action == "auto":
            doc.set_toc(_auto_detect_toc(doc))
        else:
            toc = _parse_bookmark_entries(str(options.get("entries") or ""), total_pages)
            doc.set_toc(toc)
        doc.save(str(output_path))

    progress_cb(95, "Finalizing PDF")
    return ToolResult(
        output_path=output_path,
        filename="bookmarked.pdf",
        media_type="application/pdf",
    )
