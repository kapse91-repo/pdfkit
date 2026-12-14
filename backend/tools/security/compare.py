"""Compare two PDF files visually or by extracted text differences."""

from __future__ import annotations

import difflib
import io
from pathlib import Path
from typing import Any

import fitz
from PIL import Image, ImageChops

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError


def _render_page_image(page: fitz.Page, dpi: int = 120) -> Image.Image:
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def _compare_visual(doc_a: fitz.Document, doc_b: fitz.Document, output_path: Path, progress_cb: ProgressCallback) -> None:
    max_pages = max(len(doc_a), len(doc_b))
    out = fitz.open()
    for idx in range(max_pages):
        img_a = _render_page_image(doc_a[idx]) if idx < len(doc_a) else None
        img_b = _render_page_image(doc_b[idx]) if idx < len(doc_b) else None

        if img_a is not None and img_b is not None:
            w = max(img_a.width, img_b.width)
            h = max(img_a.height, img_b.height)
            canvas_a = Image.new("RGB", (w, h), (255, 255, 255))
            canvas_b = Image.new("RGB", (w, h), (255, 255, 255))
            canvas_a.paste(img_a, (0, 0))
            canvas_b.paste(img_b, (0, 0))

            diff = ImageChops.difference(canvas_a, canvas_b).convert("L")
            mask = diff.point(lambda val: 180 if val > 12 else 0)
            highlight = Image.new("RGB", (w, h), (225, 29, 72))
            overlay = canvas_b.copy()
            overlay.paste(highlight, (0, 0), mask)
        else:
            src = img_a or img_b
            assert src is not None
            w, h = src.size
            overlay = Image.new("RGB", (w, h), (255, 235, 238))
            overlay.paste(src, (0, 0))

        buf = io.BytesIO()
        overlay.save(buf, format="PNG")
        page = out.new_page(width=overlay.width * 0.75, height=overlay.height * 0.75)
        page.insert_image(page.rect, stream=buf.getvalue())
        progress_cb(int(((idx + 1) / max(1, max_pages)) * 90), f"Compared page {idx + 1} of {max_pages}")

    out.save(str(output_path), deflate=True)
    out.close()


def _compare_text(doc_a: fitz.Document, doc_b: fitz.Document, output_path: Path, progress_cb: ProgressCallback) -> None:
    lines: list[str] = [
        f"PDF Comparison Report",
        f"File A pages: {len(doc_a)} | File B pages: {len(doc_b)}",
        "",
    ]
    max_pages = max(len(doc_a), len(doc_b))
    for idx in range(max_pages):
        text_a = doc_a[idx].get_text("text").splitlines() if idx < len(doc_a) else []
        text_b = doc_b[idx].get_text("text").splitlines() if idx < len(doc_b) else []
        diff = list(
            difflib.unified_diff(
                text_a,
                text_b,
                fromfile=f"A:page_{idx + 1}",
                tofile=f"B:page_{idx + 1}",
                lineterm="",
            )
        )
        lines.append(f"=== Page {idx + 1} ===")
        if diff:
            lines.extend(diff[:80])
        else:
            lines.append("(No text differences)")
        lines.append("")
        progress_cb(int(((idx + 1) / max(1, max_pages)) * 85), f"Diffed page {idx + 1}")

    story = fitz.Story(
        html="<pre style='font-family:monospace;font-size:9pt;white-space:pre-wrap;'>"
        + "\n".join(line.replace("&", "&amp;").replace("<", "&lt;") for line in lines)
        + "</pre>"
    )
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (36, 36, -36, -36)
    writer = fitz.DocumentWriter(str(output_path))
    try:
        more = True
        while more:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev, None)
            writer.end_page()
    finally:
        writer.close()


@tool(
    slug="compare",
    title="Compare PDFs",
    category="security",
    accepts=["pdf"],
    multiple=True,
    options=[
        {
            "name": "output_mode",
            "label": "Comparison Mode",
            "type": "select",
            "default": "visual_pdf",
            "choices": [
                {"value": "visual_pdf", "label": "Visual Highlight PDF"},
                {"value": "text_report", "label": "Text Diff Report PDF"},
            ],
        }
    ],
    description="Upload 2 PDFs to highlight visual or textual differences page by page.",
)
def compare_pdfs(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Compare exactly two uploaded PDF files and output ``comparison.pdf``."""
    if len(input_paths) != 2:
        raise ValidationError(
            "Please upload exactly 2 PDF files to compare.",
            status_code=400,
            code="two_files_required",
        )

    mode = str(options.get("output_mode") or "visual_pdf")
    output_path = output_dir / "comparison.pdf"

    with fitz.open(str(input_paths[0])) as doc_a, fitz.open(str(input_paths[1])) as doc_b:
        if mode == "text_report":
            _compare_text(doc_a, doc_b, output_path, progress_cb)
        else:
            _compare_visual(doc_a, doc_b, output_path, progress_cb)

    return ToolResult(
        output_path=output_path,
        filename="comparison.pdf",
        media_type="application/pdf",
    )
