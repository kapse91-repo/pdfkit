"""Shared pytest fixtures and sample PDF/image generators for PDFKit tests."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pillow_heif import register_heif_opener

register_heif_opener()

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
os.environ["PDFKIT_RATE_LIMIT_DEFAULT"] = "1000/minute"
os.environ["PDFKIT_RATE_LIMIT_RUN"] = "1000/minute"
os.environ["PDFKIT_FREE_DAILY_RUNS"] = "200"
os.environ["PDFKIT_FREE_AI_DAILY_RUNS"] = "50"
os.environ["PDFKIT_ALLOW_PASSWORD_REGISTER"] = "true"


def make_sample_pdf(num_pages: int = 3, prefix: str = "Page") -> bytes:
    """Generate a small multi-page PDF with searchable text."""
    doc = fitz.open()
    for idx in range(1, num_pages + 1):
        page = doc.new_page(width=400, height=600)
        page.insert_text((48, 96), f"{prefix} {idx}")
    return doc.tobytes()


def make_sample_image(
    fmt: str,
    *,
    mode: str = "RGB",
    size: tuple[int, int] = (120, 80),
    color: tuple[int, ...] = (220, 40, 40),
    exif_orientation: int | None = None,
) -> bytes:
    """Generate a small sample image in JPEG, PNG, WEBP, or HEIF format."""
    img = Image.new(mode, size, color)
    buf = io.BytesIO()
    save_kwargs: dict[str, object] = {}
    if exif_orientation is not None and fmt.upper() == "JPEG":
        exif = img.getexif()
        exif[274] = exif_orientation  # Orientation tag
        save_kwargs["exif"] = exif.tobytes()
    img.save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


@pytest.fixture()
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point storage to a clean temporary directory for each test."""
    storage_dir = tmp_path / "pdfkit_storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("PDFKIT_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("CELERY_TASK_ALWAYS_EAGER", "true")
    return storage_dir


@pytest.fixture()
def client(isolated_storage: Path) -> TestClient:
    """Return a FastAPI TestClient backed by eager Celery execution and isolated storage."""
    del isolated_storage
    from core.jobs import celery_app
    from main import app

    celery_app.conf.task_always_eager = True
    with TestClient(app) as test_client:
        yield test_client
