"""Shared LibreOffice headless conversion helper with isolated profile and timeout."""

from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from pathlib import Path

from core.validate import ValidationError


def get_subprocess_timeout() -> int:
    """Return configured subprocess timeout in seconds (default 120)."""
    raw = os.getenv("PDFKIT_SUBPROCESS_TIMEOUT_SECONDS", "120")
    try:
        return max(15, int(raw))
    except ValueError:
        return 120


def convert_to_pdf_with_libreoffice(
    input_path: Path,
    output_dir: Path,
    target_filename: str,
) -> Path:
    """Convert an office or HTML file to PDF using LibreOffice with an isolated user profile."""
    profile_dir = output_dir / f".lo_profile_{uuid.uuid4().hex}"
    staging_dir = output_dir / f".lo_out_{uuid.uuid4().hex}"
    profile_dir.mkdir(parents=True, exist_ok=True)
    staging_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        "soffice",
        "--headless",
        "--norestore",
        "--nolockcheck",
        f"-env:UserInstallation=file://{profile_dir}",
        "--convert-to",
        "pdf",
        "--outdir",
        str(staging_dir),
        str(input_path),
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=get_subprocess_timeout(),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(profile_dir, ignore_errors=True)
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise ValidationError(
            "Document conversion timed out.",
            status_code=504,
            code="conversion_timeout",
        ) from exc

    try:
        generated = staging_dir / f"{input_path.stem}.pdf"
        if proc.returncode != 0 or not generated.exists() or generated.stat().st_size == 0:
            raise RuntimeError(f"LibreOffice conversion failed (exit {proc.returncode})")
        final_path = output_dir / target_filename
        generated.replace(final_path)
        return final_path
    finally:
        shutil.rmtree(profile_dir, ignore_errors=True)
        shutil.rmtree(staging_dir, ignore_errors=True)
