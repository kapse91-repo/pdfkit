"""Resize and compress passport photos and signatures to target KB limits for online forms."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from core.registry import ProgressCallback, ToolResult, tool

register_heif_opener()

_PRESET_SIZES: dict[str, tuple[int, int]] = {
    "passport_35x45": (413, 531),   # 35x45 mm at 300 DPI
    "signature_35x15": (413, 177),  # 35x15 mm at 300 DPI
    "square_2x2": (600, 600),       # 2x2 in at 300 DPI
}


@tool(
    slug="passport-photo",
    title="Passport Photo & Signature Resizer",
    category="utility",
    accepts=["jpg", "png", "webp", "heic"],
    multiple=False,
    options=[
        {
            "name": "preset",
            "label": "Document Preset",
            "type": "select",
            "default": "passport_35x45",
            "choices": [
                {"value": "passport_35x45", "label": "Passport Photo (35x45 mm, 300 DPI)"},
                {"value": "signature_35x15", "label": "Signature Scan (35x15 mm, 300 DPI)"},
                {"value": "square_2x2", "label": "Square Photo (2x2 in, 300 DPI)"},
            ],
        },
        {
            "name": "target_kb",
            "label": "Max File Size (KB)",
            "type": "number",
            "default": 45,
            "min": 10,
            "max": 500,
            "step": 5,
            "description": "Ideal 20-50 KB for Indian govt portals (UPSC, SSC, NEET, Passport).",
        },
    ],
    description="Crop, standardize dimensions, and compress photos/signatures under 20-50 KB.",
)
def resize_passport_photo(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Resize an image to a standard photo/signature preset and fit under ``target_kb``."""
    preset = str(options.get("preset") or "passport_35x45")
    target_bytes = max(10, int(options.get("target_kb") or 45)) * 1024
    target_size = _PRESET_SIZES.get(preset, _PRESET_SIZES["passport_35x45"])

    progress_cb(25, "Normalizing and resizing image")
    with Image.open(input_paths[0]) as raw_img:
        img = ImageOps.exif_transpose(raw_img)
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba.convert("RGB"), mask=rgba.getchannel("A"))
            rgb = bg
        else:
            rgb = img.convert("RGB")

        fitted = ImageOps.fit(rgb, target_size, method=Image.Resampling.LANCZOS)

    best_bytes = b""
    for quality in range(95, 10, -5):
        buf = io.BytesIO()
        fitted.save(buf, format="JPEG", quality=quality, optimize=True, dpi=(300, 300))
        data = buf.getvalue()
        best_bytes = data
        if len(data) <= target_bytes:
            break

    # If still over target_bytes at quality 15, downscale slightly while keeping aspect ratio
    scale = 0.85
    current = fitted
    while len(best_bytes) > target_bytes and current.width > 120 and current.height > 60:
        new_w = max(80, int(current.width * scale))
        new_h = max(40, int(current.height * scale))
        current = current.resize((new_w, new_h), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        current.save(buf, format="JPEG", quality=60, optimize=True, dpi=(300, 300))
        best_bytes = buf.getvalue()

    output_path = output_dir / "resized_photo.jpg"
    output_path.write_bytes(best_bytes)
    progress_cb(95, "Finalizing JPEG")
    return ToolResult(
        output_path=output_path,
        filename="resized_photo.jpg",
        media_type="image/jpeg",
    )
