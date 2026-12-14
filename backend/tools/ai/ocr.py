"""Add a searchable text layer to scanned PDFs (English and Hindi OCR)."""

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
        return max(30, int(raw))
    except ValueError:
        return 120


def _ocr_skip_text_pages(
    input_path: Path,
    output_path: Path,
    language: str,
    progress_cb: ProgressCallback,
) -> None:
    """Run Tesseract OCR only on pages lacking embedded text, preserving vector pages."""
    with fitz.open(str(input_path)) as src_doc, fitz.open() as out_doc:
        total_pages = len(src_doc)
        for idx, page in enumerate(src_doc, start=1):
            if page.get_text("text").strip():
                out_doc.insert_pdf(src_doc, from_page=idx - 1, to_page=idx - 1)
            else:
                pix = page.get_pixmap(dpi=200, alpha=False)
                ocr_pdf_bytes = pix.pdfocr_tobytes(language=language)
                with fitz.open(stream=ocr_pdf_bytes, filetype="pdf") as ocr_page_doc:
                    out_doc.insert_pdf(ocr_page_doc)
            progress_cb(int((idx / max(1, total_pages)) * 90), f"OCR processed page {idx} of {total_pages}")
        out_doc.save(str(output_path), deflate=True)


@tool(
    slug="ocr",
    title="OCR PDF (Hindi + English)",
    category="ai",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "language",
            "label": "OCR Language",
            "type": "select",
            "default": "eng+hin",
            "choices": [
                {"value": "eng+hin", "label": "English + Hindi"},
                {"value": "eng", "label": "English Only"},
                {"value": "hin", "label": "Hindi Only"},
            ],
        },
        {
            "name": "mode",
            "label": "OCR Mode",
            "type": "select",
            "default": "skip_text",
            "choices": [
                {"value": "skip_text", "label": "OCR Image Pages Only (Preserve Existing Text)"},
                {"value": "force_ocr", "label": "Force OCR on All Pages (OCRmyPDF)"},
            ],
        },
    ],
    description="Make scanned PDFs searchable using Tesseract OCR for English and Hindi.",
)
def ocr_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Run OCR on a PDF using Tesseract / OCRmyPDF and write ``ocr_searchable.pdf``."""
    language = str(options.get("language") or "eng+hin")
    mode = str(options.get("mode") or "skip_text")
    input_path = input_paths[0]
    output_path = output_dir / "ocr_searchable.pdf"

    if mode == "force_ocr":
        progress_cb(20, "Running OCRmyPDF across all pages")
        cmd = [
            "ocrmypdf",
            "-l",
            language,
            "--force-ocr",
            "--output-type",
            "pdf",
            str(input_path),
            str(output_path),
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
            raise ValidationError("OCR timed out.", status_code=504, code="ocr_timeout") from exc

        if proc.returncode != 0 or not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError(f"OCRmyPDF failed (exit {proc.returncode})")
    else:
        _ocr_skip_text_pages(input_path, output_path, language, progress_cb)

    progress_cb(95, "Finalizing searchable PDF")
    return ToolResult(
        output_path=output_path,
        filename="ocr_searchable.pdf",
        media_type="application/pdf",
    )
