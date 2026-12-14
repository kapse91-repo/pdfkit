"""Enhance document photos into clean, readable scan-style PDFs."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import img2pdf
from PIL import Image, ImageEnhance, ImageOps
from pillow_heif import register_heif_opener

from core.registry import ProgressCallback, ToolResult, tool

register_heif_opener()


def _enhance_scan_page(image_path: Path, mode: str) -> bytes:
    with Image.open(image_path) as raw_img:
        img = ImageOps.exif_transpose(raw_img)
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba.convert("RGB"), mask=rgba.getchannel("A"))
            rgb = bg
        else:
            rgb = img.convert("RGB")

        if mode == "bw":
            gray = ImageOps.grayscale(rgb)
            boosted = ImageEnhance.Contrast(gray).enhance(2.0)
            out_img = ImageOps.autocontrast(boosted, cutoff=2).convert("RGB")
        else:
            boosted = ImageEnhance.Contrast(rgb).enhance(1.35)
            boosted = ImageEnhance.Sharpness(boosted).enhance(1.4)
            out_img = ImageOps.autocontrast(boosted, cutoff=1)

        buf = io.BytesIO()
        out_img.save(buf, format="PNG", dpi=(150, 150))
        return buf.getvalue()


@tool(
    slug="scan-to-pdf",
    title="Scan to PDF",
    category="utility",
    accepts=["jpg", "png", "webp", "heic"],
    multiple=True,
    options=[
        {
            "name": "enhancement",
            "label": "Scan Filter",
            "type": "select",
            "default": "bw",
            "choices": [
                {"value": "bw", "label": "High-Contrast Black & White"},
                {"value": "color", "label": "Enhanced Color Document"},
            ],
        }
    ],
    description="Turn camera photos of receipts or pages into crisp, high-contrast A4 PDFs.",
)
def scan_to_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Enhance uploaded document photos and pack onto A4 PDF pages."""
    mode = str(options.get("enhancement") or "bw")
    pages_bytes: list[bytes] = []
    total = len(input_paths)
    for idx, img_path in enumerate(input_paths, start=1):
        pages_bytes.append(_enhance_scan_page(img_path, mode))
        progress_cb(int((idx / max(1, total)) * 80), f"Enhanced page {idx} of {total}")

    layout_fun = img2pdf.get_layout_fun(
        (img2pdf.mm_to_pt(210.0), img2pdf.mm_to_pt(297.0)),
    )
    output_path = output_dir / "scanned.pdf"
    output_path.write_bytes(img2pdf.convert(pages_bytes, layout_fun=layout_fun))
    progress_cb(95, "Finalizing scan PDF")
    return ToolResult(
        output_path=output_path,
        filename="scanned.pdf",
        media_type="application/pdf",
    )
