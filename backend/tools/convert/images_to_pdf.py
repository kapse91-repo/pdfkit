"""Convert JPG, PNG, WebP, and HEIC images into a single PDF document."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import img2pdf
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from core.registry import ProgressCallback, ToolResult, tool

register_heif_opener()

_MARGIN_MM = {
    "none": 0.0,
    "small": 10.0,
    "medium": 20.0,
}

_PAGE_SIZES_PT = {
    "a4": (img2pdf.mm_to_pt(210.0), img2pdf.mm_to_pt(297.0)),
    "letter": (img2pdf.in_to_pt(8.5), img2pdf.in_to_pt(11.0)),
}


def _normalize_image_to_png_bytes(image_path: Path) -> bytes:
    """Apply EXIF orientation fix, flatten alpha to white, and export lossless RGB PNG bytes."""
    with Image.open(image_path) as img:
        transposed = ImageOps.exif_transpose(img)
        if transposed.mode in ("RGBA", "LA"):
            background = Image.new("RGB", transposed.size, (255, 255, 255))
            alpha_channel = transposed.getchannel("A")
            background.paste(transposed.convert("RGB"), mask=alpha_channel)
            rgb_img = background
        elif transposed.mode == "P" and "transparency" in transposed.info:
            rgba = transposed.convert("RGBA")
            background = Image.new("RGB", rgba.size, (255, 255, 255))
            background.paste(rgba.convert("RGB"), mask=rgba.getchannel("A"))
            rgb_img = background
        elif transposed.mode != "RGB":
            rgb_img = transposed.convert("RGB")
        else:
            rgb_img = transposed

        dpi = transposed.info.get("dpi", (96, 96))
        if not (isinstance(dpi, tuple) and len(dpi) == 2 and dpi[0] > 0 and dpi[1] > 0):
            dpi = (96, 96)

        buf = io.BytesIO()
        rgb_img.save(buf, format="PNG", dpi=dpi)
        return buf.getvalue()


def _make_layout_fn(page_size: str, orientation: str, margin_mm: float):
    """Build an ``img2pdf`` layout callback respecting page size, orientation, and margin."""
    margin_pt = img2pdf.mm_to_pt(margin_mm)

    def layout_fn(
        imgwidthpx: int,
        imgheightpx: int,
        ndpi: tuple[float, float],
    ) -> tuple[float, float, float, float]:
        xdpi = ndpi[0] if ndpi and ndpi[0] > 0 else 96.0
        ydpi = ndpi[1] if ndpi and ndpi[1] > 0 else 96.0
        img_w_pt = imgwidthpx * 72.0 / xdpi
        img_h_pt = imgheightpx * 72.0 / ydpi

        if page_size == "fit":
            return (
                img_w_pt + (2.0 * margin_pt),
                img_h_pt + (2.0 * margin_pt),
                img_w_pt,
                img_h_pt,
            )

        base_w, base_h = _PAGE_SIZES_PT.get(page_size, _PAGE_SIZES_PT["a4"])
        is_landscape = orientation == "landscape" or (
            orientation == "auto" and imgwidthpx > imgheightpx
        )
        page_w, page_h = (base_h, base_w) if is_landscape else (base_w, base_h)

        avail_w = max(1.0, page_w - (2.0 * margin_pt))
        avail_h = max(1.0, page_h - (2.0 * margin_pt))
        scale = min(avail_w / max(1.0, img_w_pt), avail_h / max(1.0, img_h_pt))
        return (page_w, page_h, img_w_pt * scale, img_h_pt * scale)

    return layout_fn


@tool(
    slug="images-to-pdf",
    title="Images to PDF",
    category="convert",
    accepts=["jpg", "png", "webp", "heic"],
    multiple=True,
    options=[
        {
            "name": "page_size",
            "label": "Page Size",
            "type": "select",
            "default": "a4",
            "choices": [
                {"value": "a4", "label": "A4"},
                {"value": "letter", "label": "US Letter"},
                {"value": "fit", "label": "Fit to Image"},
            ],
        },
        {
            "name": "orientation",
            "label": "Orientation",
            "type": "select",
            "default": "auto",
            "choices": [
                {"value": "auto", "label": "Auto (Per Image)"},
                {"value": "portrait", "label": "Portrait"},
                {"value": "landscape", "label": "Landscape"},
            ],
        },
        {
            "name": "margin",
            "label": "Page Margin",
            "type": "select",
            "default": "small",
            "choices": [
                {"value": "none", "label": "None"},
                {"value": "small", "label": "Small (10 mm)"},
                {"value": "medium", "label": "Medium (20 mm)"},
            ],
        },
    ],
    description="Convert JPG, PNG, WebP, or HEIC images into a PDF with EXIF and alpha handling.",
)
def images_to_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Convert one or more images into ``images.pdf``."""
    page_size = str(options.get("page_size") or "a4")
    orientation = str(options.get("orientation") or "auto")
    margin_key = str(options.get("margin") or "small")
    margin_mm = _MARGIN_MM.get(margin_key, 10.0)

    normalized_images: list[bytes] = []
    total = len(input_paths)
    for idx, img_path in enumerate(input_paths, start=1):
        normalized_images.append(_normalize_image_to_png_bytes(img_path))
        progress_cb(int((idx / total) * 80), f"Prepared image {idx} of {total}")

    layout_fn = _make_layout_fn(page_size, orientation, margin_mm)
    output_path = output_dir / "images.pdf"
    pdf_bytes = img2pdf.convert(normalized_images, layout_fun=layout_fn)
    output_path.write_bytes(pdf_bytes)

    progress_cb(95, "Finalizing PDF")
    return ToolResult(
        output_path=output_path,
        filename="images.pdf",
        media_type="application/pdf",
    )
