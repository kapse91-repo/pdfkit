"""Upload streaming, magic-byte + MIME validation, and option schema checks."""

from __future__ import annotations

import json
import os
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from fastapi import UploadFile

from core.registry import ToolOption
from core.storage import generate_uuid_path, sanitize_filename

CHUNK_SIZE = 64 * 1024  # 64 KiB streaming chunks

_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGICS = (b"PK\x03\x04", b"PK\x05\x06")
_HTML_MARKER_RE = re.compile(
    r"<!doctype\s+html\b|<\s*(?:html|head|body|title|meta|style|div|p|h[1-6]|table|section|article|span)\b[^>]*>",
    re.IGNORECASE,
)

_HEIF_BRANDS = {
    b"heic",
    b"heix",
    b"hevc",
    b"hevx",
    b"heim",
    b"heis",
    b"hevm",
    b"hevs",
    b"mif1",
    b"msf1",
}

_FORMAT_SPECS: dict[str, dict[str, Any]] = {
    "pdf": {
        "mimes": {"application/pdf"},
        "ext": "pdf",
    },
    "jpg": {
        "mimes": {"image/jpeg", "image/jpg", "image/pjpeg"},
        "ext": "jpg",
    },
    "jpeg": {
        "mimes": {"image/jpeg", "image/jpg", "image/pjpeg"},
        "ext": "jpg",
    },
    "png": {
        "mimes": {"image/png"},
        "ext": "png",
    },
    "webp": {
        "mimes": {"image/webp"},
        "ext": "webp",
    },
    "heic": {
        "mimes": {"image/heic", "image/heif", "image/heic-sequence", "image/heif-sequence"},
        "ext": "heic",
    },
    "heif": {
        "mimes": {"image/heic", "image/heif", "image/heic-sequence", "image/heif-sequence"},
        "ext": "heif",
    },
    "docx": {
        "mimes": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
        "ext": "docx",
    },
    "doc": {
        "mimes": {"application/msword"},
        "ext": "doc",
    },
    "xlsx": {
        "mimes": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
        "ext": "xlsx",
    },
    "xls": {
        "mimes": {"application/vnd.ms-excel"},
        "ext": "xls",
    },
    "pptx": {
        "mimes": {"application/vnd.openxmlformats-officedocument.presentationml.presentation"},
        "ext": "pptx",
    },
    "ppt": {
        "mimes": {"application/vnd.ms-powerpoint"},
        "ext": "ppt",
    },
    "html": {
        "mimes": {"text/html", "application/xhtml+xml"},
        "ext": "html",
    },
    "htm": {
        "mimes": {"text/html", "application/xhtml+xml"},
        "ext": "html",
    },
    "md": {
        "mimes": {"text/markdown", "text/x-markdown", "text/plain"},
        "ext": "md",
    },
    "txt": {
        "mimes": {"text/plain"},
        "ext": "txt",
    },
    "epub": {
        "mimes": {"application/epub+zip"},
        "ext": "epub",
    },
}


class ValidationError(Exception):
    """Domain validation error converted to structured JSON responses by the API."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        code: str = "validation_error",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details or {}


@dataclass(frozen=True)
class ValidatedFile:
    """Metadata for an uploaded file after streaming and validation."""

    path: Path
    original_name: str
    detected_type: str
    mime_type: str
    size_bytes: int


def get_max_file_size_bytes() -> int:
    """Return max per-file upload size in bytes (default 25 MB)."""
    raw = os.getenv("PDFKIT_MAX_FILE_SIZE_MB", "25")
    try:
        mb = max(1, int(raw))
    except ValueError:
        mb = 25
    return mb * 1024 * 1024


def get_max_files() -> int:
    """Return max number of uploaded files per request (default 20)."""
    raw = os.getenv("PDFKIT_MAX_FILES", "20")
    try:
        return max(1, int(raw))
    except ValueError:
        return 20


def detect_magic_type(header: bytes) -> str | None:
    """Detect canonical file type strictly from leading magic bytes."""
    if not header:
        return None
    if header.startswith(b"%PDF-") or b"%PDF-" in header[:1024]:
        return "pdf"
    if len(header) >= 3 and header[:3] == b"\xff\xd8\xff":
        return "jpg"
    if len(header) >= 8 and header[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "webp"
    if len(header) >= 12 and header[4:8] == b"ftyp" and header[8:12] in _HEIF_BRANDS:
        return "heic"
    if len(header) >= 4 and header[:4] in _ZIP_MAGICS:
        return "ooxml_zip"
    if len(header) >= 8 and header[:8] == _OLE2_MAGIC:
        return "ole2"
    if b"\x00" not in header:
        try:
            text_sample = header[:4096].decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return None
        if _HTML_MARKER_RE.search(text_sample):
            return "html"
        return "text"
    return None


def _canonical_accepts(accepts: Sequence[str]) -> set[str]:
    """Normalize accepted format names (e.g. ``jpeg`` -> ``jpg``, ``heif`` -> ``heic``)."""
    normalized: set[str] = set()
    for item in accepts:
        lower = item.strip().lower()
        if lower == "jpeg":
            normalized.add("jpg")
        elif lower == "heif":
            normalized.add("heic")
        elif lower == "htm":
            normalized.add("html")
        else:
            normalized.add(lower)
    return normalized


def _detect_ooxml_subtype(zip_path: Path) -> str | None:
    """Inspect an OOXML ZIP archive to identify ``docx``, ``xlsx``, or ``pptx``."""
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            names = set(archive.namelist())
    except (zipfile.BadZipFile, OSError):
        return None

    if "word/document.xml" in names:
        return "docx"
    if "xl/workbook.xml" in names:
        return "xlsx"
    if "ppt/presentation.xml" in names:
        return "pptx"
    if "META-INF/container.xml" in names:
        return "epub"
    return None


def _resolve_initial_type(
    raw_magic: str | None,
    declared_mime: str,
    allowed_types: set[str],
    safe_name: str,
) -> str:
    """Validate chunk-1 magic signature and declared MIME before streaming the rest."""
    if not raw_magic:
        raise ValidationError(
            f"File '{safe_name}' has unsupported or invalid file content.",
            status_code=415,
            code="invalid_file_signature",
            details={"accepted": sorted(allowed_types)},
        )

    if raw_magic == "html" and "html" not in allowed_types and (allowed_types & {"md", "txt"}):
        raw_magic = "text"

    if raw_magic == "ooxml_zip":
        candidates = allowed_types & {"docx", "xlsx", "pptx", "epub"}
        if not candidates:
            raise ValidationError(
                f"File '{safe_name}' has unsupported or invalid file content.",
                status_code=415,
                code="invalid_file_signature",
                details={"accepted": sorted(allowed_types)},
            )
        matching = [c for c in candidates if declared_mime in _allowed_mimes_for_type(c)]
        if not matching:
            raise ValidationError(
                f"File '{safe_name}' has invalid MIME type '{declared_mime or 'unknown'}'.",
                status_code=415,
                code="invalid_mime_type",
            )
        return matching[0]

    if raw_magic == "text":
        candidates = allowed_types & {"md", "txt"}
        if not candidates:
            raise ValidationError(
                f"File '{safe_name}' has unsupported or invalid file content.",
                status_code=415,
                code="invalid_file_signature",
                details={"accepted": sorted(allowed_types)},
            )
        matching = [c for c in candidates if declared_mime in _allowed_mimes_for_type(c)]
        if not matching:
            raise ValidationError(
                f"File '{safe_name}' has invalid MIME type '{declared_mime or 'unknown'}'.",
                status_code=415,
                code="invalid_mime_type",
            )
        return matching[0]

    if raw_magic == "ole2":
        candidates = allowed_types & {"doc", "xls", "ppt"}
        if not candidates:
            raise ValidationError(
                f"File '{safe_name}' has unsupported or invalid file content.",
                status_code=415,
                code="invalid_file_signature",
                details={"accepted": sorted(allowed_types)},
            )
        matching = [c for c in candidates if declared_mime in _allowed_mimes_for_type(c)]
        if not matching:
            raise ValidationError(
                f"File '{safe_name}' has invalid MIME type '{declared_mime or 'unknown'}'.",
                status_code=415,
                code="invalid_mime_type",
            )
        return matching[0]

    if raw_magic not in allowed_types:
        raise ValidationError(
            f"File '{safe_name}' has unsupported or invalid file content.",
            status_code=415,
            code="invalid_file_signature",
            details={"accepted": sorted(allowed_types)},
        )

    allowed_mimes = _allowed_mimes_for_type(raw_magic)
    if declared_mime not in allowed_mimes:
        raise ValidationError(
            f"File '{safe_name}' has invalid MIME type '{declared_mime or 'unknown'}'.",
            status_code=415,
            code="invalid_mime_type",
            details={"detected_type": raw_magic, "allowed_mimes": sorted(allowed_mimes)},
        )
    return raw_magic


def _allowed_mimes_for_type(canonical_type: str) -> set[str]:
    """Return allowed MIME types for a canonical magic-byte type."""
    spec = _FORMAT_SPECS.get(canonical_type)
    if not spec:
        return set()
    return set(spec["mimes"])


async def stream_and_validate_uploads(
    files: Sequence[UploadFile],
    input_dir: Path,
    accepts: Sequence[str],
    multiple: bool,
) -> list[ValidatedFile]:
    """Stream uploaded files to ``input_dir`` while enforcing count, size, MIME, and magic bytes.

    Files are read in 64 KiB chunks so oversized payloads abort immediately without
    buffering into RAM or filling disk.
    """
    max_files = get_max_files()
    max_bytes = get_max_file_size_bytes()

    if not files:
        raise ValidationError("At least one file is required.", status_code=400, code="no_files")
    if not multiple and len(files) > 1:
        raise ValidationError(
            "This tool accepts only a single file.",
            status_code=400,
            code="multiple_files_not_allowed",
        )
    if len(files) > max_files:
        raise ValidationError(
            f"Too many files. Maximum allowed is {max_files}.",
            status_code=400,
            code="too_many_files",
            details={"max_files": max_files},
        )

    allowed_types = _canonical_accepts(accepts)
    validated: list[ValidatedFile] = []

    for upload in files:
        safe_name = sanitize_filename(upload.filename, fallback="upload")
        declared_mime = (upload.content_type or "").split(";")[0].strip().lower()

        first_chunk = await upload.read(CHUNK_SIZE)
        if not first_chunk:
            await upload.close()
            raise ValidationError(
                f"File '{safe_name}' is empty.",
                status_code=400,
                code="empty_file",
            )

        raw_magic = detect_magic_type(first_chunk[:4096])
        try:
            detected_type = _resolve_initial_type(raw_magic, declared_mime, allowed_types, safe_name)
        except ValidationError:
            await upload.close()
            raise

        ext = _FORMAT_SPECS[detected_type]["ext"]
        dest_path = generate_uuid_path(input_dir, ext)
        total_bytes = 0

        try:
            with dest_path.open("wb") as handle:
                chunk = first_chunk
                while chunk:
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise ValidationError(
                            f"File '{safe_name}' exceeds maximum size of {max_bytes // (1024 * 1024)} MB.",
                            status_code=413,
                            code="file_too_large",
                            details={"max_bytes": max_bytes},
                        )
                    handle.write(chunk)
                    chunk = await upload.read(CHUNK_SIZE)

            if raw_magic == "ooxml_zip":
                ooxml_type = _detect_ooxml_subtype(dest_path)
                if not ooxml_type or ooxml_type not in allowed_types:
                    raise ValidationError(
                        f"File '{safe_name}' is not a valid {', '.join(sorted(allowed_types)).upper()} document.",
                        status_code=415,
                        code="invalid_file_signature",
                    )
                if declared_mime not in _allowed_mimes_for_type(ooxml_type):
                    raise ValidationError(
                        f"File '{safe_name}' has invalid MIME type '{declared_mime or 'unknown'}'.",
                        status_code=415,
                        code="invalid_mime_type",
                    )
                detected_type = ooxml_type
        except Exception:
            if dest_path.exists():
                dest_path.unlink(missing_ok=True)
            raise
        finally:
            await upload.close()

        validated.append(
            ValidatedFile(
                path=dest_path,
                original_name=safe_name,
                detected_type=detected_type,
                mime_type=declared_mime,
                size_bytes=total_bytes,
            )
        )

    return validated


def validate_tool_options(
    raw_options: str | None,
    option_defs: Sequence[ToolOption],
) -> dict[str, Any]:
    """Parse JSON options string and validate all fields against the tool schema."""
    if raw_options is None or not raw_options.strip():
        parsed: dict[str, Any] = {}
    else:
        try:
            loaded = json.loads(raw_options)
        except json.JSONDecodeError as exc:
            raise ValidationError(
                "Options must be valid JSON.",
                status_code=400,
                code="invalid_options_json",
            ) from exc
        if not isinstance(loaded, dict):
            raise ValidationError(
                "Options JSON must be an object.",
                status_code=400,
                code="invalid_options_object",
            )
        parsed = loaded

    validated: dict[str, Any] = {}
    for opt in option_defs:
        value = parsed.get(opt.name, opt.default)

        if opt.required and (value is None or str(value).strip() == ""):
            raise ValidationError(
                f"Option '{opt.name}' is required.",
                status_code=422,
                code="missing_required_option",
            )

        if value is None:
            validated[opt.name] = None
            continue

        if opt.type == "select":
            str_val = str(value)
            allowed = {choice.value for choice in opt.choices}
            if allowed and str_val not in allowed:
                raise ValidationError(
                    f"Option '{opt.name}' must be one of: {', '.join(sorted(allowed))}.",
                    status_code=422,
                    code="invalid_option_choice",
                )
            validated[opt.name] = str_val
        elif opt.type == "number":
            try:
                num_val = float(value)
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    f"Option '{opt.name}' must be a number.",
                    status_code=422,
                    code="invalid_option_number",
                ) from exc
            if opt.min is not None and num_val < opt.min:
                raise ValidationError(
                    f"Option '{opt.name}' must be >= {opt.min}.",
                    status_code=422,
                    code="option_below_min",
                )
            if opt.max is not None and num_val > opt.max:
                raise ValidationError(
                    f"Option '{opt.name}' must be <= {opt.max}.",
                    status_code=422,
                    code="option_above_max",
                )
            validated[opt.name] = int(num_val) if num_val.is_integer() else num_val
        elif opt.type == "boolean":
            if isinstance(value, bool):
                validated[opt.name] = value
            elif isinstance(value, str) and value.lower() in {"true", "false", "1", "0"}:
                validated[opt.name] = value.lower() in {"true", "1"}
            else:
                raise ValidationError(
                    f"Option '{opt.name}' must be a boolean.",
                    status_code=422,
                    code="invalid_option_boolean",
                )
        else:
            text_val = str(value)
            if len(text_val) > 500:
                raise ValidationError(
                    f"Option '{opt.name}' is too long (max 500 characters).",
                    status_code=422,
                    code="option_too_long",
                )
            validated[opt.name] = text_val

    return validated
