"""Repair damaged or malformed PDF cross-reference tables and streams."""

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


@tool(
    slug="repair",
    title="Repair PDF",
    category="optimize",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "mode",
            "label": "Repair Strategy",
            "type": "select",
            "default": "standard",
            "choices": [
                {"value": "standard", "label": "Standard (qpdf xref rebuild)"},
                {"value": "aggressive", "label": "Deep Rebuild (PyMuPDF clean)"},
            ],
        }
    ],
    description="Recover corrupted cross-reference tables and broken PDF structures.",
)
def repair_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Repair a malformed PDF using ``qpdf`` or deep PyMuPDF object reconstruction."""
    mode = str(options.get("mode") or "standard")
    input_path = input_paths[0]
    output_path = output_dir / "repaired.pdf"

    if mode == "standard":
        progress_cb(30, "Rebuilding PDF structure with qpdf")
        try:
            proc = subprocess.run(
                ["qpdf", "--warning-exit-0", str(input_path), str(output_path)],
                capture_output=True,
                text=True,
                timeout=_get_timeout(),
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValidationError("PDF repair timed out.", status_code=504, code="repair_timeout") from exc

        if proc.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0:
            progress_cb(95, "Repair complete")
            return ToolResult(
                output_path=output_path,
                filename="repaired.pdf",
                media_type="application/pdf",
            )

    progress_cb(55, "Running deep object reconstruction")
    with fitz.open(str(input_path)) as doc:
        doc.save(str(output_path), garbage=4, clean=True, deflate=True)

    progress_cb(95, "Repair complete")
    return ToolResult(
        output_path=output_path,
        filename="repaired.pdf",
        media_type="application/pdf",
    )
