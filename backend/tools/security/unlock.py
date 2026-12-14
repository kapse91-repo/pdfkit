"""Remove password protection from a PDF using the user's supplied password."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pikepdf

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError


@tool(
    slug="unlock",
    title="Unlock PDF",
    category="security",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "password",
            "label": "PDF Password",
            "type": "password",
            "default": "",
            "required": True,
            "placeholder": "Enter the PDF's current password",
        }
    ],
    description="Decrypt a password-protected PDF when you know the correct password.",
)
def unlock_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Unlock a PDF using the user's correct password (never cracks passwords)."""
    password = str(options.get("password") or "")
    if not password:
        raise ValidationError("Password is required.", status_code=422, code="missing_password")

    output_path = output_dir / "unlocked.pdf"
    progress_cb(30, "Verifying password and decrypting PDF")

    try:
        with pikepdf.open(str(input_paths[0]), password=password) as pdf:
            pdf.save(str(output_path))
    except pikepdf.PasswordError as exc:
        raise ValidationError(
            "Incorrect password for this PDF.",
            status_code=422,
            code="incorrect_password",
        ) from exc

    progress_cb(95, "Finalizing unlocked PDF")
    return ToolResult(
        output_path=output_path,
        filename="unlocked.pdf",
        media_type="application/pdf",
    )
