"""Compress a PDF toward a target maximum file size in KB."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError


def _get_timeout() -> int:
    raw = os.getenv("PDFKIT_SUBPROCESS_TIMEOUT_SECONDS", "120")
    try:
        return max(15, int(raw))
    except ValueError:
        return 120


def _run_gs(input_path: Path, output_path: Path, preset: str, image_dpi: int) -> bool:
    cmd = [
        "gs",
        "-sDEVICE=pdfwrite",
        "-dCompatibilityLevel=1.4",
        f"-dPDFSETTINGS={preset}",
        "-dDownsampleColorImages=true",
        f"-dColorImageResolution={image_dpi}",
        "-dDownsampleGrayImages=true",
        f"-dGrayImageResolution={image_dpi}",
        "-dNOPAUSE",
        "-dQUIET",
        "-dBATCH",
        f"-sOutputFile={output_path}",
        str(input_path),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=_get_timeout(), check=False)
    except subprocess.TimeoutExpired as exc:
        raise ValidationError("Target-size compression timed out.", status_code=504, code="compress_timeout") from exc
    return proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0


@tool(
    slug="target-size",
    title="Compress to Target Size (KB)",
    category="optimize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "target_kb",
            "label": "Target Max Size (KB)",
            "type": "number",
            "default": 200,
            "min": 20,
            "max": 20000,
            "step": 10,
        }
    ],
    description="Iteratively compress a PDF to fit under a chosen KB size limit (e.g. 200 KB).",
)
def compress_to_target_size(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Try progressive Ghostscript presets and DPI levels to fit under ``target_kb``."""
    target_bytes = max(20, int(options.get("target_kb") or 200)) * 1024
    input_path = input_paths[0]
    best_path = output_dir / "target_compressed.pdf"

    if input_path.stat().st_size <= target_bytes:
        best_path.write_bytes(input_path.read_bytes())
        return ToolResult(output_path=best_path, filename="target_compressed.pdf", media_type="application/pdf")

    attempts = [("/ebook", 150), ("/screen", 96), ("/screen", 72), ("/screen", 48)]
    smallest_size = input_path.stat().st_size
    best_path.write_bytes(input_path.read_bytes())

    for idx, (preset, dpi) in enumerate(attempts, start=1):
        candidate = output_dir / f".try_{idx}.pdf"
        if _run_gs(input_path, candidate, preset, dpi):
            size = candidate.stat().st_size
            if size < smallest_size:
                smallest_size = size
                candidate.replace(best_path)
            else:
                candidate.unlink(missing_ok=True)
            if smallest_size <= target_bytes:
                break
        progress_cb(int((idx / len(attempts)) * 75), f"Compression pass {idx}")

    # Final fallback: rasterize pages to compact JPEG-backed PDF if still over target_bytes
    if smallest_size > target_bytes:
        progress_cb(85, "Applying compact raster fallback")
        with fitz.open(str(input_path)) as src_doc, fitz.open() as out_doc:
            for page in src_doc:
                pix = page.get_pixmap(dpi=72, alpha=False)
                out_page = out_doc.new_page(width=page.rect.width, height=page.rect.height)
                out_page.insert_image(out_page.rect, stream=pix.tobytes("jpeg", jpg_quality=45))
            raster_candidate = output_dir / ".try_raster.pdf"
            out_doc.save(str(raster_candidate), deflate=True)
            if raster_candidate.stat().st_size < smallest_size:
                raster_candidate.replace(best_path)
            else:
                raster_candidate.unlink(missing_ok=True)

    return ToolResult(
        output_path=best_path,
        filename="target_compressed.pdf",
        media_type="application/pdf",
    )
