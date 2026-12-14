"""Linearize PDFs for Fast Web View (progressive streaming in browsers)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pikepdf

from core.registry import ProgressCallback, ToolResult, tool


@tool(
    slug="linearize",
    title="Linearize PDF (Fast Web View)",
    category="optimize",
    accepts=["pdf"],
    multiple=False,
    options=[],
    description="Optimize PDF byte layout for Fast Web View progressive loading.",
)
def linearize_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Linearize a PDF using ``pikepdf`` (`linearize=True`)."""
    del options
    output_path = output_dir / "linearized.pdf"
    progress_cb(35, "Linearizing PDF for fast web view")
    with pikepdf.open(str(input_paths[0])) as pdf:
        pdf.save(str(output_path), linearize=True)

    progress_cb(95, "Linearization complete")
    return ToolResult(
        output_path=output_path,
        filename="linearized.pdf",
        media_type="application/pdf",
    )
