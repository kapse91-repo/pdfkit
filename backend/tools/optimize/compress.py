"""Compress PDF files using Ghostscript presets."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError

_GS_PRESETS = {
    "low": "/printer",
    "medium": "/ebook",
    "high": "/screen",
}


def _get_subprocess_timeout() -> int:
    raw = os.getenv("PDFKIT_SUBPROCESS_TIMEOUT_SECONDS", "120")
    try:
        return max(10, int(raw))
    except ValueError:
        return 120


@tool(
    slug="compress",
    title="Compress PDF",
    category="optimize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "level",
            "label": "Compression Level",
            "type": "select",
            "default": "medium",
            "choices": [
                {"value": "low", "label": "Low (High Quality, 300 DPI)"},
                {"value": "medium", "label": "Medium (Balanced, 150 DPI)"},
                {"value": "high", "label": "High (Smallest Size, 72 DPI)"},
            ],
        }
    ],
    description="Reduce PDF file size using Ghostscript quality presets.",
)
def compress_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Compress a PDF via Ghostscript subprocess without shell invocation."""
    level = str(options.get("level") or "medium").lower()
    preset = _GS_PRESETS.get(level, "/ebook")
    input_path = input_paths[0]
    output_path = output_dir / "compressed.pdf"

    progress_cb(20, "Running Ghostscript compression")
    cmd = [
        "gs",
        "-sDEVICE=pdfwrite",
        "-dCompatibilityLevel=1.4",
        f"-dPDFSETTINGS={preset}",
        "-dNOPAUSE",
        "-dQUIET",
        "-dBATCH",
        f"-sOutputFile={output_path}",
        str(input_path),
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=_get_subprocess_timeout(),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValidationError(
            "PDF compression timed out.",
            status_code=504,
            code="compression_timeout",
        ) from exc

    if proc.returncode != 0 or not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"Ghostscript failed with exit code {proc.returncode}")

    progress_cb(95, "Compression complete")
    return ToolResult(
        output_path=output_path,
        filename="compressed.pdf",
        media_type="application/pdf",
    )
