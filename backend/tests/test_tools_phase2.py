"""End-to-end API and unit tests for all 13 Phase 2 PDFKit tools."""

from __future__ import annotations

import io
import json
import shutil

import fitz
import pikepdf
import pytest
from docx import Document
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from pptx import Presentation

from tests.conftest import make_sample_pdf


def _make_sample_docx() -> bytes:
    doc = Document()
    doc.add_heading("PDFKit Word Test", level=1)
    doc.add_paragraph("Sample paragraph for Word to PDF conversion.")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_sample_xlsx() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["Item", "Qty"])
    ws.append(["Notebook", 5])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_sample_pptx() -> bytes:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "PDFKit Slides Test"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _make_table_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=400, height=300)
    cols = [40, 180, 320]
    rows = [40, 80, 120]
    for y in rows:
        page.draw_line((cols[0], y), (cols[-1], y))
    for x in cols:
        page.draw_line((x, rows[0]), (x, rows[-1]))
    page.insert_text((50, 65), "Name")
    page.insert_text((190, 65), "Score")
    page.insert_text((50, 105), "Alice")
    page.insert_text((190, 105), "98")
    return doc.tobytes()


def _run_job(
    client: TestClient,
    slug: str,
    files: list[tuple[str, tuple[str, bytes, str]]],
    options: dict[str, object] | None = None,
) -> tuple[dict[str, object], bytes | None]:
    res = client.post(
        f"/api/run/{slug}",
        files=files,
        data={"options": json.dumps(options or {})},
    )
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]
    status = client.get(f"/api/jobs/{job_id}").json()
    if status["status"] != "completed":
        return status, None
    dl = client.get(f"/api/download/{job_id}")
    assert dl.status_code == 200
    return status, dl.content


def test_all_23_phase1_and_phase2_tools_registered(client: TestClient) -> None:
    res = client.get("/api/tools")
    assert res.status_code == 200
    slugs = {item["slug"] for item in res.json()["tools"]}
    expected_phase2 = {
        "word-to-pdf",
        "excel-to-pdf",
        "ppt-to-pdf",
        "html-to-pdf",
        "pdf-to-word",
        "pdf-to-excel",
        "pdf-to-ppt",
        "protect",
        "unlock",
        "watermark",
        "header-footer",
        "crop",
        "resize",
    }
    assert expected_phase2.issubset(slugs)
    assert len(slugs) >= 23


def test_rejects_mismatched_ooxml_subtype_and_fake_html(client: TestClient) -> None:
    xlsx_bytes = _make_sample_xlsx()
    res = client.post(
        "/api/run/word-to-pdf",
        files=[
            (
                "files",
                (
                    "spoofed.docx",
                    xlsx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
            )
        ],
    )
    assert res.status_code == 415
    assert res.json()["error"]["code"] == "invalid_file_signature"

    bad_html = client.post(
        "/api/run/html-to-pdf",
        files=[("files", ("fake.html", b"\x00\x01\x02binary", "text/html"))],
    )
    assert bad_html.status_code == 415


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice not installed locally")
def test_office_and_html_to_pdf_conversions(client: TestClient) -> None:
    status, word_pdf = _run_job(
        client,
        "word-to-pdf",
        [
            (
                "files",
                (
                    "sample.docx",
                    _make_sample_docx(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
            )
        ],
    )
    assert status["status"] == "completed"
    assert word_pdf and "PDFKit Word Test" in fitz.open(stream=word_pdf, filetype="pdf")[0].get_text()

    status, excel_pdf = _run_job(
        client,
        "excel-to-pdf",
        [
            (
                "files",
                (
                    "book.xlsx",
                    _make_sample_xlsx(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                ),
            )
        ],
    )
    assert status["status"] == "completed"
    assert excel_pdf and "Notebook" in fitz.open(stream=excel_pdf, filetype="pdf")[0].get_text()

    status, ppt_pdf = _run_job(
        client,
        "ppt-to-pdf",
        [
            (
                "files",
                (
                    "deck.pptx",
                    _make_sample_pptx(),
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                ),
            )
        ],
    )
    assert status["status"] == "completed"
    assert ppt_pdf and "PDFKit Slides Test" in fitz.open(stream=ppt_pdf, filetype="pdf")[0].get_text()

    html_bytes = (
        b"<!DOCTYPE html><html><body><h1>Hello PDFKit</h1>"
        b"<script>alert('xss')</script><img src='file:///etc/passwd'></body></html>"
    )
    status, html_pdf = _run_job(
        client,
        "html-to-pdf",
        [("files", ("page.html", html_bytes, "text/html"))],
    )
    assert status["status"] == "completed"
    assert html_pdf and "Hello PDFKit" in fitz.open(stream=html_pdf, filetype="pdf")[0].get_text()


def test_pdf_to_word_excel_ppt(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf(2, prefix="Slide")

    status, docx_bytes = _run_job(
        client,
        "pdf-to-word",
        [("files", ("input.pdf", pdf_bytes, "application/pdf"))],
    )
    assert status["status"] == "completed"
    assert docx_bytes is not None
    parsed_doc = Document(io.BytesIO(docx_bytes))
    full_text = "\n".join(p.text for p in parsed_doc.paragraphs)
    assert "Slide 1" in full_text

    table_pdf = _make_table_pdf()
    status, xlsx_bytes = _run_job(
        client,
        "pdf-to-excel",
        [("files", ("table.pdf", table_pdf, "application/pdf"))],
        {"sheet_mode": "per_page"},
    )
    assert status["status"] == "completed"
    assert xlsx_bytes is not None
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    ws = wb["Page_1"]
    flat_cells = [str(cell) for row in ws.iter_rows(values_only=True) for cell in row if cell is not None]
    assert any("Alice" in val for val in flat_cells)

    status, pptx_bytes = _run_job(
        client,
        "pdf-to-ppt",
        [("files", ("slides.pdf", pdf_bytes, "application/pdf"))],
        {"dpi": "100"},
    )
    assert status["status"] == "completed"
    assert pptx_bytes is not None
    prs = Presentation(io.BytesIO(pptx_bytes))
    assert len(prs.slides) == 2


def test_protect_and_unlock_roundtrip(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf(2)
    status, protected_bytes = _run_job(
        client,
        "protect",
        [("files", ("secret.pdf", pdf_bytes, "application/pdf"))],
        {"user_password": "my-secret-pw", "allow_printing": True, "allow_copying": False},
    )
    assert status["status"] == "completed"
    assert protected_bytes is not None

    with pytest.raises(pikepdf.PasswordError):
        pikepdf.open(io.BytesIO(protected_bytes))

    wrong_status, _ = _run_job(
        client,
        "unlock",
        [("files", ("secret.pdf", protected_bytes, "application/pdf"))],
        {"password": "wrong-password"},
    )
    assert wrong_status["status"] == "failed"
    assert "Incorrect password" in (wrong_status["error"] or "")

    ok_status, unlocked_bytes = _run_job(
        client,
        "unlock",
        [("files", ("secret.pdf", protected_bytes, "application/pdf"))],
        {"password": "my-secret-pw"},
    )
    assert ok_status["status"] == "completed"
    assert unlocked_bytes is not None
    with pikepdf.open(io.BytesIO(unlocked_bytes)) as opened:
        assert len(opened.pages) == 2


def test_watermark_and_header_footer(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf(2)

    status, wm_bytes = _run_job(
        client,
        "watermark",
        [("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
        {"text": "DRAFT COPY", "position": "diagonal", "opacity": 0.3, "font_size": 36, "color": "red"},
    )
    assert status["status"] == "completed"
    assert wm_bytes is not None
    assert "DRAFT COPY" in fitz.open(stream=wm_bytes, filetype="pdf")[0].get_text()

    status, hf_bytes = _run_job(
        client,
        "header-footer",
        [("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
        {"header_text": "PDFKit Header", "footer_text": "Page {page} of {total}", "align": "center", "font_size": 10},
    )
    assert status["status"] == "completed"
    assert hf_bytes is not None
    page_text = fitz.open(stream=hf_bytes, filetype="pdf")[1].get_text()
    assert "PDFKit Header" in page_text
    assert "Page 2 of 2" in page_text


def test_crop_and_resize_tools(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf(2)

    status, cropped_bytes = _run_job(
        client,
        "crop",
        [("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
        {"top_mm": 10, "right_mm": 10, "bottom_mm": 10, "left_mm": 10, "pages": "all"},
    )
    assert status["status"] == "completed"
    assert cropped_bytes is not None
    cropped_doc = fitz.open(stream=cropped_bytes, filetype="pdf")
    assert cropped_doc[0].rect.width < 400
    assert cropped_doc[0].rect.height < 600

    status, resized_bytes = _run_job(
        client,
        "resize",
        [("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
        {"page_size": "letter", "orientation": "portrait"},
    )
    assert status["status"] == "completed"
    assert resized_bytes is not None
    resized_doc = fitz.open(stream=resized_bytes, filetype="pdf")
    assert round(resized_doc[0].rect.width) == 612
    assert round(resized_doc[0].rect.height) == 792
