"""Encrypt a PDF with AES-256 user/owner passwords and permissions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pikepdf

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError


@tool(
    slug="protect",
    title="Protect PDF",
    category="security",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "user_password",
            "label": "Open Password",
            "type": "password",
            "default": "",
            "required": True,
            "placeholder": "Password required to open the PDF",
        },
        {
            "name": "owner_password",
            "label": "Permissions Password (Optional)",
            "type": "password",
            "default": "",
            "placeholder": "Defaults to Open Password if empty",
        },
        {
            "name": "allow_printing",
            "label": "Allow Printing",
            "type": "boolean",
            "default": True,
        },
        {
            "name": "allow_copying",
            "label": "Allow Text Copying",
            "type": "boolean",
            "default": False,
        },
    ],
    description="Password-protect a PDF using AES-256 encryption and usage permissions.",
)
def protect_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Encrypt a PDF using ``pikepdf`` AES-256 (``R=6``)."""
    user_pw = str(options.get("user_password") or "")
    if not user_pw:
        raise ValidationError("Open password is required.", status_code=422, code="missing_password")
    owner_pw = str(options.get("owner_password") or "") or user_pw
    allow_printing = bool(options.get("allow_printing", True))
    allow_copying = bool(options.get("allow_copying", False))

    output_path = output_dir / "protected.pdf"
    progress_cb(30, "Applying AES-256 encryption")

    permissions = pikepdf.Permissions(
        print_lowres=allow_printing,
        print_highres=allow_printing,
        extract=allow_copying,
        modify_assembly=False,
        modify_annotation=False,
        modify_form=False,
        modify_other=False,
    )

    try:
        with pikepdf.open(str(input_paths[0])) as pdf:
            pdf.save(
                str(output_path),
                encryption=pikepdf.Encryption(
                    user=user_pw,
                    owner=owner_pw,
                    R=6,
                    allow=permissions,
                ),
            )
    except pikepdf.PasswordError as exc:
        raise ValidationError(
            "PDF is already password-protected. Unlock it first.",
            status_code=422,
            code="already_encrypted",
        ) from exc

    progress_cb(95, "Finalizing protected PDF")
    return ToolResult(
        output_path=output_path,
        filename="protected.pdf",
        media_type="application/pdf",
    )
