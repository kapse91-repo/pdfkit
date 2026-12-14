"""Security, upload streaming, validation, and auto-cleanup tests."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.storage import cleanup_expired_files, create_job_workspace, safe_resolve, sanitize_filename
from tests.conftest import make_sample_pdf


def test_rejects_mismatched_magic_bytes_even_with_pdf_extension(client: TestClient) -> None:
    fake_pdf = b"MZ\x90\x00not-really-a-pdf"
    res = client.post(
        "/api/run/rotate",
        files=[("files", ("evil.pdf", fake_pdf, "application/pdf"))],
        data={"options": json.dumps({"angle": "90", "pages": "all"})},
    )
    assert res.status_code == 415
    assert res.json()["error"]["code"] == "invalid_file_signature"


def test_rejects_wrong_mime_for_valid_pdf_bytes(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf(1)
    res = client.post(
        "/api/run/rotate",
        files=[("files", ("doc.pdf", pdf_bytes, "text/plain"))],
        data={"options": json.dumps({"angle": "90", "pages": "all"})},
    )
    assert res.status_code == 415
    assert res.json()["error"]["code"] == "invalid_mime_type"


def test_rejects_empty_file(client: TestClient) -> None:
    res = client.post(
        "/api/run/rotate",
        files=[("files", ("empty.pdf", b"", "application/pdf"))],
        data={"options": json.dumps({"angle": "90", "pages": "all"})},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "empty_file"


def test_streaming_size_limit_aborts_oversized_upload(
    client: TestClient,
    isolated_storage: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PDFKIT_MAX_FILE_SIZE_MB", "1")
    oversized_pdf = b"%PDF-1.4\n" + (b"0" * (1024 * 1024 + 8192))
    res = client.post(
        "/api/run/rotate",
        files=[("files", ("big.pdf", oversized_pdf, "application/pdf"))],
        data={"options": json.dumps({"angle": "90", "pages": "all"})},
    )
    assert res.status_code == 413
    assert res.json()["error"]["code"] == "file_too_large"
    jobs_dir = isolated_storage / "jobs"
    assert list(jobs_dir.iterdir()) == []


def test_rejects_multiple_files_when_tool_is_single_file(client: TestClient) -> None:
    pdf = make_sample_pdf(1)
    res = client.post(
        "/api/run/rotate",
        files=[
            ("files", ("a.pdf", pdf, "application/pdf")),
            ("files", ("b.pdf", pdf, "application/pdf")),
        ],
        data={"options": json.dumps({"angle": "90", "pages": "all"})},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "multiple_files_not_allowed"


def test_rejects_too_many_files(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PDFKIT_MAX_FILES", "2")
    pdf = make_sample_pdf(1)
    res = client.post(
        "/api/run/merge",
        files=[
            ("files", ("a.pdf", pdf, "application/pdf")),
            ("files", ("b.pdf", pdf, "application/pdf")),
            ("files", ("c.pdf", pdf, "application/pdf")),
        ],
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "too_many_files"


def test_sanitize_filename_and_path_traversal_guard(tmp_path: Path) -> None:
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("..\\..\\secret\x00.pdf") == "secret.pdf"
    assert sanitize_filename("...") == "file"

    base = tmp_path / "base"
    base.mkdir()
    outside = tmp_path / "outside.txt"
    with pytest.raises(ValueError):
        safe_resolve(base, outside)


def test_cleanup_expired_files_removes_only_expired_workspaces(isolated_storage: Path) -> None:
    del isolated_storage
    old_ws = create_job_workspace()
    fresh_ws = create_job_workspace()

    old_marker = old_ws.root_dir / ".created"
    old_marker.write_text(str(time.time() - (35 * 60)), encoding="utf-8")
    os.utime(old_ws.root_dir, (time.time() - 2100, time.time() - 2100))

    deleted = cleanup_expired_files(max_age_minutes=30)
    assert deleted == 1
    assert not old_ws.root_dir.exists()
    assert fresh_ws.root_dir.exists()
