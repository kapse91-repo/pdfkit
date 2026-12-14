"""End-to-end API and unit tests for all 10 Phase 1 PDFKit tools."""

from __future__ import annotations

import io
import json
import shutil
import zipfile

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tests.conftest import make_sample_image, make_sample_pdf


def _run_and_download(
    client: TestClient,
    slug: str,
    files: list[tuple[str, tuple[str, bytes, str]]],
    options: dict[str, object] | None = None,
) -> tuple[dict[str, object], bytes]:
    response = client.post(
        f"/api/run/{slug}",
        files=files,
        data={"options": json.dumps(options or {})},
    )
    assert response.status_code == 202, response.text
    job_id = response.json()["job_id"]

    status_res = client.get(f"/api/jobs/{job_id}")
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["status"] == "completed", status_data

    dl_res = client.get(f"/api/download/{job_id}")
    assert dl_res.status_code == 200
    return status_data, dl_res.content


def test_health_and_tools_catalog(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["tools_count"] >= 10

    tools_res = client.get("/api/tools")
    assert tools_res.status_code == 200
    slugs = {item["slug"] for item in tools_res.json()["tools"]}
    phase1_slugs = {
        "merge",
        "split",
        "rotate",
        "delete-pages",
        "extract-pages",
        "reorder",
        "images-to-pdf",
        "pdf-to-images",
        "compress",
        "page-numbers",
    }
    assert phase1_slugs.issubset(slugs)


def test_unknown_tool_and_invalid_job_errors(client: TestClient) -> None:
    res = client.post(
        "/api/run/does-not-exist",
        files=[("files", ("a.pdf", make_sample_pdf(1), "application/pdf"))],
    )
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "tool_not_found"

    bad_job = client.get("/api/jobs/not-a-uuid")
    assert bad_job.status_code == 400
    assert bad_job.json()["error"]["code"] == "invalid_job_id"

    missing_job = client.get("/api/jobs/00000000-0000-4000-8000-000000000000")
    assert missing_job.status_code == 404


def test_merge_tool(client: TestClient) -> None:
    pdf_a = make_sample_pdf(2, prefix="DocA")
    pdf_b = make_sample_pdf(3, prefix="DocB")
    status, out = _run_and_download(
        client,
        "merge",
        [
            ("files", ("a.pdf", pdf_a, "application/pdf")),
            ("files", ("b.pdf", pdf_b, "application/pdf")),
        ],
    )
    assert status["output_filename"] == "merged.pdf"
    doc = fitz.open(stream=out, filetype="pdf")
    assert len(doc) == 5
    assert "DocA 1" in doc[0].get_text()
    assert "DocB 3" in doc[4].get_text()


def test_split_tool_all_and_ranges(client: TestClient) -> None:
    pdf = make_sample_pdf(4)
    status, out_zip = _run_and_download(
        client,
        "split",
        [("files", ("doc.pdf", pdf, "application/pdf"))],
        {"mode": "all"},
    )
    assert status["output_filename"] == "split_pages.zip"
    with zipfile.ZipFile(io.BytesIO(out_zip)) as archive:
        names = archive.namelist()
        assert len(names) == 4
        first_doc = fitz.open(stream=archive.read(names[0]), filetype="pdf")
        assert len(first_doc) == 1

    _, range_zip = _run_and_download(
        client,
        "split",
        [("files", ("doc.pdf", pdf, "application/pdf"))],
        {"mode": "ranges", "ranges": "1-2, 3-4"},
    )
    with zipfile.ZipFile(io.BytesIO(range_zip)) as archive:
        assert len(archive.namelist()) == 2


def test_rotate_tool(client: TestClient) -> None:
    pdf = make_sample_pdf(3)
    _, out = _run_and_download(
        client,
        "rotate",
        [("files", ("doc.pdf", pdf, "application/pdf"))],
        {"angle": "90", "pages": "1, 3"},
    )
    doc = fitz.open(stream=out, filetype="pdf")
    assert doc[0].rotation == 90
    assert doc[1].rotation == 0
    assert doc[2].rotation == 90


def test_delete_pages_tool(client: TestClient) -> None:
    pdf = make_sample_pdf(3)
    _, out = _run_and_download(
        client,
        "delete-pages",
        [("files", ("doc.pdf", pdf, "application/pdf"))],
        {"pages": "2"},
    )
    doc = fitz.open(stream=out, filetype="pdf")
    assert len(doc) == 2
    assert "Page 1" in doc[0].get_text()
    assert "Page 3" in doc[1].get_text()


def test_extract_pages_tool(client: TestClient) -> None:
    pdf = make_sample_pdf(4)
    _, out = _run_and_download(
        client,
        "extract-pages",
        [("files", ("doc.pdf", pdf, "application/pdf"))],
        {"pages": "4, 2"},
    )
    doc = fitz.open(stream=out, filetype="pdf")
    assert len(doc) == 2
    assert "Page 4" in doc[0].get_text()
    assert "Page 2" in doc[1].get_text()


def test_reorder_tool(client: TestClient) -> None:
    pdf = make_sample_pdf(3)
    _, out = _run_and_download(
        client,
        "reorder",
        [("files", ("doc.pdf", pdf, "application/pdf"))],
        {"order": "3-1"},
    )
    doc = fitz.open(stream=out, filetype="pdf")
    assert len(doc) == 3
    assert "Page 3" in doc[0].get_text()
    assert "Page 2" in doc[1].get_text()
    assert "Page 1" in doc[2].get_text()


def test_images_to_pdf_handles_formats_exif_and_alpha(client: TestClient) -> None:
    # Wide JPEG (160x80) with EXIF orientation 6 (90 deg rotation -> becomes portrait 80x160)
    jpg_exif = make_sample_image("JPEG", size=(160, 80), exif_orientation=6)
    # Transparent RGBA PNG (alpha=0 red -> must flatten onto pure white)
    png_alpha = make_sample_image("PNG", mode="RGBA", size=(100, 100), color=(255, 0, 0, 0))
    webp_img = make_sample_image("WEBP", size=(100, 100), color=(20, 140, 220))
    heic_img = make_sample_image("HEIF", size=(100, 100), color=(40, 180, 90))

    _, out = _run_and_download(
        client,
        "images-to-pdf",
        [
            ("files", ("rotated.jpg", jpg_exif, "image/jpeg")),
            ("files", ("alpha.png", png_alpha, "image/png")),
            ("files", ("pic.webp", webp_img, "image/webp")),
            ("files", ("phone.heic", heic_img, "image/heic")),
        ],
        {"page_size": "a4", "orientation": "auto", "margin": "small"},
    )
    doc = fitz.open(stream=out, filetype="pdf")
    assert len(doc) == 4
    # First page after EXIF orientation=6 is portrait (width < height)
    assert doc[0].rect.width < doc[0].rect.height

    # Verify transparent PNG flattened to white background (center pixel near 255,255,255)
    pix = doc[1].get_pixmap(alpha=False)
    pil_rendered = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    r, g, b = pil_rendered.getpixel((pix.width // 2, pix.height // 2))
    assert (r, g, b) == (255, 255, 255)


def test_pdf_to_images_tool(client: TestClient) -> None:
    pdf = make_sample_pdf(2)
    status, out_zip = _run_and_download(
        client,
        "pdf-to-images",
        [("files", ("doc.pdf", pdf, "application/pdf"))],
        {"format": "png", "dpi": "150"},
    )
    assert status["output_filename"] == "pdf_images.zip"
    with zipfile.ZipFile(io.BytesIO(out_zip)) as archive:
        names = archive.namelist()
        assert names == ["page_001.png", "page_002.png"]
        img = Image.open(io.BytesIO(archive.read(names[0])))
        assert img.format == "PNG"


@pytest.mark.skipif(shutil.which("gs") is None, reason="Ghostscript binary not installed locally")
def test_compress_tool(client: TestClient) -> None:
    pdf = make_sample_pdf(2)
    status, out = _run_and_download(
        client,
        "compress",
        [("files", ("doc.pdf", pdf, "application/pdf"))],
        {"level": "medium"},
    )
    assert status["output_filename"] == "compressed.pdf"
    doc = fitz.open(stream=out, filetype="pdf")
    assert len(doc) == 2


def test_page_numbers_tool(client: TestClient) -> None:
    pdf = make_sample_pdf(3)
    _, out = _run_and_download(
        client,
        "page-numbers",
        [("files", ("doc.pdf", pdf, "application/pdf"))],
        {
            "position": "bottom-center",
            "start_number": 10,
            "font_size": 12,
            "format_style": "x_of_y",
        },
    )
    doc = fitz.open(stream=out, filetype="pdf")
    assert len(doc) == 3
    assert "10 / 12" in doc[0].get_text()
    assert "12 / 12" in doc[2].get_text()
