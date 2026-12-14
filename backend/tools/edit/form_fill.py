"""Fill AcroForm fields in a PDF and optionally flatten form widgets."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError


def _parse_field_values(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    if not cleaned:
        raise ValidationError("Provide field values to fill.", status_code=422, code="empty_form_values")

    if cleaned.startswith("{"):
        try:
            loaded = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise ValidationError("Invalid JSON for field values.", status_code=422, code="invalid_form_json") from exc
        if not isinstance(loaded, dict):
            raise ValidationError("Form values JSON must be an object.", status_code=422, code="invalid_form_json")
        return loaded

    parsed: dict[str, Any] = {}
    for chunk in cleaned.replace("\n", ";").split(";"):
        part = chunk.strip()
        if not part or "=" not in part:
            continue
        key, value = part.split("=", 1)
        key = key.strip()
        val = value.strip()
        if key:
            if val.lower() in {"true", "false"}:
                parsed[key] = val.lower() == "true"
            else:
                parsed[key] = val

    if not parsed:
        raise ValidationError(
            "Use JSON ({\"name\": \"Alice\"}) or key=value pairs (name=Alice; city=Indore).",
            status_code=422,
            code="invalid_form_values",
        )
    return parsed


@tool(
    slug="form-fill",
    title="Fill PDF Forms",
    category="edit",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "field_values",
            "label": "Field Values (JSON or key=value)",
            "type": "text",
            "default": "",
            "required": True,
            "placeholder": "e.g. full_name=Aditya; agree=true or {\"full_name\": \"Aditya\"}",
        },
        {
            "name": "flatten",
            "label": "Flatten Form Fields",
            "type": "boolean",
            "default": False,
        },
    ],
    description="Populate interactive PDF form fields and optionally flatten them.",
)
def fill_pdf_form(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Populate PDF AcroForm widgets matching supplied field names."""
    values = _parse_field_values(str(options.get("field_values") or ""))
    lower_lookup = {k.lower(): v for k, v in values.items()}
    flatten = bool(options.get("flatten", False))

    output_path = output_dir / "filled_form.pdf"
    matched_count = 0

    with fitz.open(str(input_paths[0])) as doc:
        total_pages = len(doc)
        for idx, page in enumerate(doc, start=1):
            for widget in page.widgets() or []:
                field_name = (widget.field_name or "").strip()
                if field_name in values:
                    val = values[field_name]
                elif field_name.lower() in lower_lookup:
                    val = lower_lookup[field_name.lower()]
                else:
                    continue

                if widget.field_type == fitz.PDF_WIDGET_TYPE_CHECKBOX:
                    widget.field_value = bool(val)
                else:
                    widget.field_value = str(val)
                widget.update()
                matched_count += 1
            progress_cb(int((idx / max(1, total_pages)) * 85), f"Scanned page {idx}")

        if matched_count == 0:
            raise ValidationError(
                "No matching form fields were found in this PDF.",
                status_code=422,
                code="no_matching_form_fields",
            )

        if flatten:
            doc.bake()

        doc.save(str(output_path))

    return ToolResult(
        output_path=output_path,
        filename="filled_form.pdf",
        media_type="application/pdf",
    )
