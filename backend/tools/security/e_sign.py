"""Stamp a visual electronic signature block onto a PDF document."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError
from tools.organize._pages import parse_page_selection


def _compute_stamp_rect(page_rect: fitz.Rect, position: str) -> fitz.Rect:
    stamp_w = min(210.0, page_rect.width * 0.45)
    stamp_h = 68.0
    margin = 24.0

    if position.endswith("-left"):
        x0 = page_rect.x0 + margin
        x1 = x0 + stamp_w
    else:
        x1 = page_rect.x1 - margin
        x0 = x1 - stamp_w

    if position.startswith("top-"):
        y0 = page_rect.y0 + margin
        y1 = y0 + stamp_h
    else:
        y1 = page_rect.y1 - margin
        y0 = y1 - stamp_h

    return fitz.Rect(x0, y0, x1, y1)


@tool(
    slug="e-sign",
    title="Sign PDF (e-Sign)",
    category="security",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "signer_name",
            "label": "Signer Name",
            "type": "text",
            "default": "",
            "required": True,
            "placeholder": "e.g. Aditya Kapse",
        },
        {
            "name": "reason",
            "label": "Reason / Title (Optional)",
            "type": "text",
            "default": "Approved",
            "placeholder": "e.g. Approved, Reviewed",
        },
        {
            "name": "position",
            "label": "Stamp Position",
            "type": "select",
            "default": "bottom-right",
            "choices": [
                {"value": "bottom-right", "label": "Bottom Right"},
                {"value": "bottom-left", "label": "Bottom Left"},
                {"value": "top-right", "label": "Top Right"},
                {"value": "top-left", "label": "Top Left"},
            ],
        },
        {
            "name": "pages",
            "label": "Pages to Sign",
            "type": "text",
            "default": "last",
            "placeholder": "last, all, or 1, 3-4",
        },
        {
            "name": "color",
            "label": "Ink Color",
            "type": "select",
            "default": "navy",
            "choices": [
                {"value": "navy", "label": "Navy Blue"},
                {"value": "black", "label": "Black"},
            ],
        },
    ],
    description="Place a clean visual e-signature stamp with signer name and UTC timestamp.",
)
def esign_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Stamp an electronic signature block on selected PDF pages."""
    signer = str(options.get("signer_name") or "").strip()
    if not signer:
        raise ValidationError("Signer name is required.", status_code=422, code="missing_signer")

    reason = str(options.get("reason") or "").strip()
    position = str(options.get("position") or "bottom-right")
    pages_spec = str(options.get("pages") or "last").strip()
    ink = (0.08, 0.2, 0.52) if options.get("color") == "navy" else (0.1, 0.1, 0.1)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    output_path = output_dir / "signed.pdf"
    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        if pages_spec.lower() == "last":
            target_indices = {total_pages - 1}
        else:
            target_indices = set(parse_page_selection(pages_spec, total_pages))

        for idx in sorted(target_indices):
            page = doc[idx]
            rect = _compute_stamp_rect(page.rect, position)
            shape = page.new_shape()
            shape.draw_rect(rect)
            shape.finish(color=ink, fill=(0.97, 0.98, 1.0), width=1.2, fill_opacity=0.88)
            shape.commit()

            sig_box = fitz.Rect(rect.x0 + 8, rect.y0 + 6, rect.x1 - 8, rect.y0 + 34)
            page.insert_textbox(
                sig_box,
                signer,
                fontsize=15,
                fontname="tiit",
                color=ink,
                align=fitz.TEXT_ALIGN_LEFT,
            )

            meta_lines = [f"Digitally signed on {timestamp}"]
            if reason:
                meta_lines.insert(0, f"Reason: {reason}")
            meta_box = fitz.Rect(rect.x0 + 8, rect.y0 + 34, rect.x1 - 8, rect.y1 - 4)
            page.insert_textbox(
                meta_box,
                "\n".join(meta_lines),
                fontsize=7.5,
                fontname="helv",
                color=(0.3, 0.3, 0.35),
                align=fitz.TEXT_ALIGN_LEFT,
            )
            progress_cb(int(((idx + 1) / max(1, total_pages)) * 90), f"Signed page {idx + 1}")

        doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="signed.pdf",
        media_type="application/pdf",
    )
