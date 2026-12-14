"""Configure granular PDF usage permissions (print, copy, modify, annotate)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pikepdf

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError


@tool(
    slug="permissions",
    title="PDF Permissions",
    category="security",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "owner_password",
            "label": "Permissions Owner Password",
            "type": "password",
            "default": "",
            "required": True,
            "placeholder": "Password required to change permissions",
        },
        {
            "name": "allow_printing",
            "label": "Allow Printing",
            "type": "boolean",
            "default": True,
        },
        {
            "name": "allow_copying",
            "label": "Allow Text & Image Copying",
            "type": "boolean",
            "default": False,
        },
        {
            "name": "allow_modifying",
            "label": "Allow Document Editing",
            "type": "boolean",
            "default": False,
        },
        {
            "name": "allow_annotations",
            "label": "Allow Comments & Form Filling",
            "type": "boolean",
            "default": True,
        },
    ],
    description="Restrict printing, copying, editing, and commenting on a PDF (no open password).",
)
def set_pdf_permissions(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Restrict PDF permissions with an owner password while leaving viewing open."""
    owner_pw = str(options.get("owner_password") or "")
    if not owner_pw:
        raise ValidationError("Owner password is required.", status_code=422, code="missing_password")

    perms = pikepdf.Permissions(
        print_lowres=bool(options.get("allow_printing", True)),
        print_highres=bool(options.get("allow_printing", True)),
        extract=bool(options.get("allow_copying", False)),
        modify_assembly=bool(options.get("allow_modifying", False)),
        modify_other=bool(options.get("allow_modifying", False)),
        modify_annotation=bool(options.get("allow_annotations", True)),
        modify_form=bool(options.get("allow_annotations", True)),
    )

    output_path = output_dir / "permissions_set.pdf"
    progress_cb(35, "Applying PDF permissions")
    try:
        with pikepdf.open(str(input_paths[0])) as pdf:
            pdf.save(
                str(output_path),
                encryption=pikepdf.Encryption(user="", owner=owner_pw, R=6, allow=perms),
            )
    except pikepdf.PasswordError as exc:
        raise ValidationError(
            "PDF is already password-protected. Unlock it first.",
            status_code=422,
            code="already_encrypted",
        ) from exc

    return ToolResult(
        output_path=output_path,
        filename="permissions_set.pdf",
        media_type="application/pdf",
    )
