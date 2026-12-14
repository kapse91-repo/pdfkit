"""Render PDF pages to PNG or JPEG images packaged in a ZIP archive."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="pdf-to-images",
    title="PDF to Images",
    category="convert",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "format",
            "label": "Image Format",
            "type": "select",
            "default": "png",
            "choices": [
                {"value": "png", "label": "PNG (Lossless)"},
                {"value": "jpg", "label": "JPEG"},
            ],
        },
        {
            "name": "dpi",
            "label": "Resolution (DPI)",
            "type": "select",
            "default": "150",
            "choices": [
                {"value": "72", "label": "72 DPI (Screen)"},
                {"value": "150", "label": "150 DPI (Standard)"},
                {"value": "300", "label": "300 DPI (High Quality)"},
            ],
        },
    ],
    description="Export every page of a PDF as PNG or JPEG images in a ZIP file.",
)
def pdf_to_images(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Render each page of a PDF at the requested DPI and bundle into a ZIP archive."""
    img_format = str(options.get("format") or "png").lower()
    dpi = int(options.get("dpi") or 150)
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)

    frames_dir = output_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    rendered_paths: list[Path] = []

    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        for idx, page in enumerate(doc, start=1):
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            ext = "jpg" if img_format == "jpg" else "png"
            out_img = frames_dir / f"page_{idx:03d}.{ext}"
            if ext == "jpg":
                pix.save(str(out_img), output="jpeg", jpg_quality=90)
            else:
                pix.save(str(out_img))
            rendered_paths.append(out_img)
            progress_cb(int((idx / max(1, total_pages)) * 85), f"Rendered page {idx} of {total_pages}")

    zip_path = output_dir / "pdf_images.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for frame in rendered_paths:
            archive.write(frame, arcname=frame.name)

    progress_cb(95, "Created ZIP archive")
    return ToolResult(
        output_path=zip_path,
        filename="pdf_images.zip",
        media_type="application/zip",
    )
