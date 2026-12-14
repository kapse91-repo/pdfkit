"""Convert color PDFs to grayscale using Ghostscript."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError


def _get_timeout() -> int:
    raw = os.getenv("PDFKIT_SUBPROCESS_TIMEOUT_SECONDS", "120")
    try:
        return max(15, int(raw))
    except ValueError:
        return 120


@tool(
    slug="grayscale",
    title="PDF to Grayscale",
    category="optimize",
    accepts=["pdf"],
    multiple=False,
    options=[],
    description="Convert all text, vectors, and images in a PDF to black-and-white grayscale.",
)
def grayscale_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Convert PDF colorspace to DeviceGray via Ghostscript without shell invocation."""
    del options
    output_path = output_dir / "grayscale.pdf"
    progress_cb(25, "Converting PDF to grayscale")

    cmd = [
        "gs",
        "-sDEVICE=pdfwrite",
        "-sColorConversionStrategy=Gray",
        "-dProcessColorModel=/DeviceGray",
        "-dCompatibilityLevel=1.4",
        "-dNOPAUSE",
        "-dQUIET",
        "-dBATCH",
        f"-sOutputFile={output_path}",
        str(input_paths[0]),
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=_get_timeout(),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValidationError("Grayscale conversion timed out.", status_code=504, code="grayscale_timeout") from exc

    if proc.returncode != 0 or not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"Ghostscript grayscale failed (exit {proc.returncode})")

    return ToolResult(
        output_path=output_path,
        filename="grayscale.pdf",
        media_type="application/pdf",
    )
