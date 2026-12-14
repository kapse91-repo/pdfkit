"""End-to-end API tests for the 18 additional 50+ PDFKit tools."""

from __future__ import annotations

import io
import json
import shutil
import zipfile

import fitz
import pikepdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tests.conftest import make_sample_image, make_sample_pdf


def _run_job(
    client: TestClient,
    slug: str,
    files: list[tuple[str, tuple[str, bytes, str]]],
    options: dict[str, object] | None = None,
) -> tuple[dict[str, object], bytes]:
    res = client.post(
        f"/api/run/{slug}",
        files=files,
        data={"options": json.dumps(options or {})},
    )
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]
    status = client.get(f"/api/jobs/{job_id}").json()
    assert status["status"] == "completed", status
    dl = client.get(f"/api/download/{job_id}")
    assert dl.status_code == 200
    return status, dl.content


def _make_sample_epub() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            "<rootfiles><rootfile full-path='OEBPS/content.opf' media-type='application/oebps-package+xml'/></rootfiles>"
            "</container>",
        )
        zf.writestr(
            "OEBPS/content.opf",
            '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            "<manifest><item id='ch1' href='ch1.xhtml' media-type='application/xhtml+xml'/></manifest>"
            "<spine><itemref idref='ch1'/></spine></package>",
        )
        zf.writestr(
            "OEBPS/ch1.xhtml",
            "<html><body><h1>Chapter One</h1><p>EPUB sample paragraph.</p></body></html>",
        )
    return buf.getvalue()


def test_57_tools_registered(client: TestClient) -> None:
    res = client.get("/api/tools")
    assert res.status_code == 200
    slugs = {item["slug"] for item in res.json()["tools"]}
    expected = {
        "blank-page-remove",
        "nup-layout",
        "booklet",
        "markdown-to-pdf",
        "text-to-pdf",
        "ebook-to-pdf",
        "pdf-to-text",
        "pdf-to-html",
        "links",
        "annotate",
        "permissions",
        "linearize",
        "grayscale",
        "target-size",
        "qr-barcode",
        "passport-photo",
        "scan-to-pdf",
        "flatten",
    }
    assert expected.issubset(slugs)
    assert len(slugs) >= 57


def test_organize_blank_remove_nup_and_booklet(client: TestClient) -> None:
    doc = fitz.open()
    p1 = doc.new_page(width=400, height=600)
    p1.insert_text((40, 80), "Keep Page 1")
    doc.new_page(width=400, height=600)  # blank page 2
    p3 = doc.new_page(width=400, height=600)
    p3.insert_text((40, 80), "Keep Page 3")
    pdf_with_blank = doc.tobytes()

    _, cleaned = _run_job(
        client,
        "blank-page-remove",
        [("files", ("doc.pdf", pdf_with_blank, "application/pdf"))],
        {"sensitivity": "normal"},
    )
    assert len(fitz.open(stream=cleaned, filetype="pdf")) == 2

    pdf4 = make_sample_pdf(4)
    _, nup = _run_job(
        client,
        "nup-layout",
        [("files", ("four.pdf", pdf4, "application/pdf"))],
        {"pages_per_sheet": "4", "orientation": "landscape"},
    )
    assert len(fitz.open(stream=nup, filetype="pdf")) == 1

    _, booklet = _run_job(
        client,
        "booklet",
        [("files", ("four.pdf", pdf4, "application/pdf"))],
        {"sheet_size": "a4"},
    )
    assert len(fitz.open(stream=booklet, filetype="pdf")) == 2


def test_convert_markdown_text_epub_and_pdf_exports(client: TestClient) -> None:
    md_bytes = b"# Title\n\n- Bullet A\n- Bullet B\n"
    _, md_pdf = _run_job(
        client,
        "markdown-to-pdf",
        [("files", ("readme.md", md_bytes, "text/markdown"))],
        {"page_size": "a4"},
    )
    assert "Bullet A" in fitz.open(stream=md_pdf, filetype="pdf")[0].get_text()

    txt_bytes = b"Plain text line one\nPlain text line two\n"
    _, txt_pdf = _run_job(
        client,
        "text-to-pdf",
        [("files", ("notes.txt", txt_bytes, "text/plain"))],
        {"page_size": "a4", "font_size": 11},
    )
    assert "Plain text line one" in fitz.open(stream=txt_pdf, filetype="pdf")[0].get_text()

    epub_bytes = _make_sample_epub()
    _, epub_pdf = _run_job(
        client,
        "ebook-to-pdf",
        [("files", ("book.epub", epub_bytes, "application/epub+zip"))],
        {"page_size": "a4"},
    )
    assert "EPUB sample paragraph" in fitz.open(stream=epub_pdf, filetype="pdf")[0].get_text()

    sample_pdf = make_sample_pdf(2, prefix="Export")
    _, out_txt = _run_job(
        client,
        "pdf-to-text",
        [("files", ("in.pdf", sample_pdf, "application/pdf"))],
        {"include_page_headers": True},
    )
    assert "Export 1" in out_txt.decode("utf-8")

    _, out_html = _run_job(
        client,
        "pdf-to-html",
        [("files", ("in.pdf", sample_pdf, "application/pdf"))],
    )
    html_str = out_html.decode("utf-8")
    assert "<html" in html_str and "Export 2" in html_str


def test_edit_links_annotate_and_permissions(client: TestClient) -> None:
    pdf = make_sample_pdf(1, prefix="ClickHere")
    _, linked = _run_job(
        client,
        "links",
        [("files", ("in.pdf", pdf, "application/pdf"))],
        {"action": "add", "match_text": "ClickHere", "url": "https://example.org", "pages": "1"},
    )
    links = fitz.open(stream=linked, filetype="pdf")[0].get_links()
    assert any(item.get("uri") == "https://example.org" for item in links)

    _, unlinked = _run_job(
        client,
        "links",
        [("files", ("in.pdf", linked, "application/pdf"))],
        {"action": "remove_all", "pages": "all"},
    )
    assert len(fitz.open(stream=unlinked, filetype="pdf")[0].get_links()) == 0

    _, annotated = _run_job(
        client,
        "annotate",
        [("files", ("in.pdf", pdf, "application/pdf"))],
        {"kind": "note", "text": "Review this page", "pages": "1"},
    )
    assert len(list(fitz.open(stream=annotated, filetype="pdf")[0].annots() or [])) >= 1

    _, perm_pdf = _run_job(
        client,
        "permissions",
        [("files", ("in.pdf", pdf, "application/pdf"))],
        {
            "owner_password": "owner-secret",
            "allow_printing": True,
            "allow_copying": False,
            "allow_modifying": False,
            "allow_annotations": False,
        },
    )
    with pikepdf.open(io.BytesIO(perm_pdf)) as opened:
        assert opened.is_encrypted
        assert opened.allow.extract is False


def test_optimize_linearize_grayscale_and_target_size(client: TestClient) -> None:
    doc = fitz.open()
    page = doc.new_page(width=400, height=400)
    page.draw_rect(fitz.Rect(20, 20, 200, 200), color=(1, 0, 0), fill=(1, 0, 0))
    page.insert_text((40, 250), "Color PDF")
    pdf = doc.tobytes()

    _, lin = _run_job(
        client,
        "linearize",
        [("files", ("in.pdf", pdf, "application/pdf"))],
    )
    assert len(fitz.open(stream=lin, filetype="pdf")) == 1

    if shutil.which("gs") is not None:
        _, gray = _run_job(
            client,
            "grayscale",
            [("files", ("in.pdf", pdf, "application/pdf"))],
        )
        assert len(fitz.open(stream=gray, filetype="pdf")) == 1

    _, target_out = _run_job(
        client,
        "target-size",
        [("files", ("in.pdf", pdf, "application/pdf"))],
        {"target_kb": 100},
    )
    assert len(target_out) <= 100 * 1024


def test_utility_qr_passport_scan_and_flatten(client: TestClient) -> None:
    pdf = make_sample_pdf(1)
    _, qr_pdf = _run_job(
        client,
        "qr-barcode",
        [("files", ("in.pdf", pdf, "application/pdf"))],
        {"content": "https://pdfkit.local/verify/42", "position": "bottom-right", "size_mm": 25, "pages": "1"},
    )
    assert len(fitz.open(stream=qr_pdf, filetype="pdf")[0].get_images()) >= 1

    photo = make_sample_image("PNG", mode="RGBA", size=(800, 1000), color=(60, 120, 200, 255))
    _, passport_jpg = _run_job(
        client,
        "passport-photo",
        [("files", ("photo.png", photo, "image/png"))],
        {"preset": "passport_35x45", "target_kb": 30},
    )
    assert len(passport_jpg) <= 30 * 1024
    resized_img = Image.open(io.BytesIO(passport_jpg))
    assert resized_img.size == (413, 531)

    scan_img = make_sample_image("JPEG", size=(300, 400), color=(240, 240, 235))
    _, scanned_pdf = _run_job(
        client,
        "scan-to-pdf",
        [("files", ("receipt.jpg", scan_img, "image/jpeg"))],
        {"enhancement": "bw"},
    )
    assert len(fitz.open(stream=scanned_pdf, filetype="pdf")) == 1

    # Flatten a PDF containing an annotation
    annot_doc = fitz.open()
    ap = annot_doc.new_page()
    ap.insert_text((40, 60), "Base text")
    ap.add_freetext_annot(fitz.Rect(40, 100, 200, 140), "Annotation Box")
    _, flattened = _run_job(
        client,
        "flatten",
        [("files", ("annot.pdf", annot_doc.tobytes(), "application/pdf"))],
        {"mode": "annotations_and_forms"},
    )
    assert len(list(fitz.open(stream=flattened, filetype="pdf")[0].annots() or [])) == 0
