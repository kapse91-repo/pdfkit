"""Convert PDF documents to archival PDF/A-2b format via Ghostscript."""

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
    slug="pdf-to-pdfa",
    title="PDF to PDF/A",
    category="convert",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "conformance",
            "label": "PDF/A Level",
            "type": "select",
            "default": "2",
            "choices": [
                {"value": "2", "label": "PDF/A-2b (Recommended)"},
                {"value": "1", "label": "PDF/A-1b"},
                {"value": "3", "label": "PDF/A-3b"},
            ],
        }
    ],
    description="Convert a PDF into ISO-standard archival PDF/A format.",
)
def convert_to_pdfa(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Convert a PDF to archival PDF/A using Ghostscript without shell invocation."""
    level = str(options.get("conformance") or "2")
    if level not in {"1", "2", "3"}:
        level = "2"

    input_path = input_paths[0]
    output_path = output_dir / "archival_pdfa.pdf"
    progress_cb(25, f"Converting to PDF/A-{level}b")

    cmd = [
        "gs",
        f"-dPDFA={level}",
        "-dBATCH",
        "-dNOPAUSE",
        "-dQUIET",
        "-sColorConversionStrategy=RGB",
        "-sProcessColorModel=DeviceRGB",
        "-dPDFACompatibilityPolicy=1",
        "-sDEVICE=pdfwrite",
        f"-sOutputFile={output_path}",
        str(input_path),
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
        raise ValidationError("PDF/A conversion timed out.", status_code=504, code="pdfa_timeout") from exc

    if proc.returncode != 0 or not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"Ghostscript PDF/A conversion failed (exit {proc.returncode})")

    progress_cb(95, "Finalizing PDF/A file")
    return ToolResult(
        output_path=output_path,
        filename="archival_pdfa.pdf",
        media_type="application/pdf",
    )
