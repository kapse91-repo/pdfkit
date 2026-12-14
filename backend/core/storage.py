"""Storage management, path safety, and automatic expiration cleanup for PDFKit."""

from __future__ import annotations

import logging
import os
import re
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger("pdfkit.storage")

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def get_storage_dir() -> Path:
    """Return the configured root storage directory, ensuring it exists."""
    raw = os.getenv("PDFKIT_STORAGE_DIR", "/tmp/pdfkit_storage")
    path = Path(raw).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_retention_minutes() -> int:
    """Return file retention period in minutes from environment (default 30)."""
    raw = os.getenv("PDFKIT_RETENTION_MINUTES", "30")
    try:
        minutes = int(raw)
        return max(1, minutes)
    except ValueError:
        return 30


def validate_uuid(value: str) -> str:
    """Validate that ``value`` is a canonical UUID string and return it normalized."""
    parsed = uuid.UUID(value)
    return str(parsed)


def sanitize_filename(filename: str | None, fallback: str = "file") -> str:
    """Sanitize a user-supplied filename to prevent path traversal and unsafe characters."""
    if not filename:
        return fallback
    name = filename.replace("\x00", "").replace("\\", "/")
    name = Path(name).name
    name = _SAFE_FILENAME_RE.sub("_", name).strip("._")
    if not name or name in {".", ".."}:
        return fallback
    if len(name) > 120:
        stem = Path(name).stem[:90]
        suffix = Path(name).suffix[:20]
        name = f"{stem}{suffix}" or fallback
    return name


def safe_resolve(base_dir: Path, target: Path) -> Path:
    """Resolve ``target`` and verify it stays strictly within ``base_dir``."""
    base_resolved = base_dir.resolve()
    target_resolved = target.resolve()
    if not target_resolved.is_relative_to(base_resolved):
        raise ValueError("Path traversal detected outside allowed directory")
    return target_resolved


@dataclass(frozen=True)
class JobWorkspace:
    """Isolated per-job directory structure."""

    job_id: str
    root_dir: Path
    input_dir: Path
    output_dir: Path


def get_jobs_root() -> Path:
    """Return the root directory containing all job workspaces."""
    jobs_root = get_storage_dir() / "jobs"
    jobs_root.mkdir(parents=True, exist_ok=True)
    return jobs_root


def create_job_workspace(job_id: str | None = None) -> JobWorkspace:
    """Create isolated ``input`` and ``output`` directories for a UUID job."""
    validated_id = validate_uuid(job_id) if job_id else str(uuid.uuid4())
    jobs_root = get_jobs_root()
    root_dir = safe_resolve(jobs_root, jobs_root / validated_id)
    input_dir = safe_resolve(root_dir, root_dir / "input")
    output_dir = safe_resolve(root_dir, root_dir / "output")
    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    marker = safe_resolve(root_dir, root_dir / ".created")
    marker.write_text(str(time.time()), encoding="utf-8")
    return JobWorkspace(
        job_id=validated_id,
        root_dir=root_dir,
        input_dir=input_dir,
        output_dir=output_dir,
    )


def delete_job_workspace(job_id: str) -> None:
    """Delete a job workspace safely if it exists."""
    try:
        validated_id = validate_uuid(job_id)
    except ValueError:
        return
    jobs_root = get_jobs_root()
    target = safe_resolve(jobs_root, jobs_root / validated_id)
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)


def generate_uuid_path(directory: Path, extension: str) -> Path:
    """Generate a collision-free UUID filename inside ``directory``."""
    clean_ext = extension.strip().lstrip(".").lower()
    clean_ext = re.sub(r"[^a-z0-9]", "", clean_ext)
    filename = f"{uuid.uuid4()}.{clean_ext}" if clean_ext else str(uuid.uuid4())
    return safe_resolve(directory, directory / filename)


def cleanup_expired_files(max_age_minutes: int | None = None) -> int:
    """Delete job workspaces older than ``max_age_minutes`` (default 30 min).

    Returns the number of deleted job directories.
    """
    retention = max_age_minutes if max_age_minutes is not None else get_retention_minutes()
    cutoff = time.time() - (retention * 60)
    jobs_root = get_jobs_root()
    deleted_count = 0

    for entry in jobs_root.iterdir():
        if not entry.is_dir():
            continue
        try:
            validate_uuid(entry.name)
        except ValueError:
            continue

        marker = entry / ".created"
        try:
            if marker.exists():
                created_ts = float(marker.read_text(encoding="utf-8").strip())
            else:
                created_ts = entry.stat().st_mtime
        except (OSError, ValueError):
            created_ts = entry.stat().st_mtime

        if created_ts < cutoff:
            shutil.rmtree(entry, ignore_errors=True)
            deleted_count += 1

    if deleted_count > 0:
        logger.info(
            "Cleaned up expired job workspaces",
            extra={"deleted_count": deleted_count, "retention_minutes": retention},
        )
    return deleted_count
