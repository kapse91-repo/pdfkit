"""End-to-end API and unit tests for all 11 Phase 3 PDFKit tools."""

from __future__ import annotations

import json
import shutil

import fitz
import pytest
from fastapi.testclient import TestClient

from tests.conftest import make_sample_pdf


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


def _make_scanned_pdf(text: str = "Hello OCR") -> bytes:
    src = fitz.open()
    page = src.new_page(width=400, height=200)
    page.insert_text((40, 90), text, fontsize=28)
    pix = page.get_pixmap(dpi=150, alpha=False)

    scanned = fitz.open()
    out_page = scanned.new_page(width=400, height=200)
    out_page.insert_image(out_page.rect, stream=pix.tobytes("png"))
    return scanned.tobytes()


def _make_form_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=400, height=300)
    text_widget = fitz.Widget()
    text_widget.field_name = "full_name"
    text_widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    text_widget.rect = fitz.Rect(50, 50, 250, 80)
    page.add_widget(text_widget)

    cb_widget = fitz.Widget()
    cb_widget.field_name = "agree"
    cb_widget.field_type = fitz.PDF_WIDGET_TYPE_CHECKBOX
    cb_widget.rect = fitz.Rect(50, 100, 70, 120)
    page.add_widget(cb_widget)
    return doc.tobytes()


def test_all_34_tools_registered(client: TestClient) -> None:
    res = client.get("/api/tools")
    assert res.status_code == 200
    slugs = {item["slug"] for item in res.json()["tools"]}
    expected_phase3 = {
        "ocr",
        "edit-pdf",
        "e-sign",
        "redact",
        "sanitize",
        "compare",
        "repair",
        "pdf-to-pdfa",
        "form-fill",
        "metadata",
        "bookmarks",
    }
    assert expected_phase3.issubset(slugs)
    assert len(slugs) >= 34


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract not installed locally")
def test_ocr_tool_skip_and_force(client: TestClient) -> None:
    scan_bytes = _make_scanned_pdf("Hello OCR")
    assert fitz.open(stream=scan_bytes, filetype="pdf")[0].get_text().strip() == ""

    status, out_skip = _run_job(
        client,
        "ocr",
        [("files", ("scan.pdf", scan_bytes, "application/pdf"))],
        {"language": "eng+hin", "mode": "skip_text"},
    )
    assert status["status"] == "completed"
    assert out_skip and "Hello" in fitz.open(stream=out_skip, filetype="pdf")[0].get_text()

    if shutil.which("ocrmypdf") is not None:
        status2, out_force = _run_job(
            client,
            "ocr",
            [("files", ("scan.pdf", scan_bytes, "application/pdf"))],
            {"language": "eng", "mode": "force_ocr"},
        )
        assert status2["status"] == "completed"
        assert out_force and "Hello" in fitz.open(stream=out_force, filetype="pdf")[0].get_text()


def test_edit_pdf_and_esign(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf(2)
    status, edited = _run_job(
        client,
        "edit-pdf",
        [("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
        {"action": "add_text", "text": "Inserted Note", "pages": "1", "x_percent": 15, "y_percent": 30},
    )
    assert status["status"] == "completed"
    assert edited and "Inserted Note" in fitz.open(stream=edited, filetype="pdf")[0].get_text()

    status_hl, highlighted = _run_job(
        client,
        "edit-pdf",
        [("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
        {"action": "highlight", "text": "Page 1", "pages": "1", "color": "yellow"},
    )
    assert status_hl["status"] == "completed"
    assert highlighted and len(list(fitz.open(stream=highlighted, filetype="pdf")[0].annots() or [])) >= 1

    status_sig, signed = _run_job(
        client,
        "e-sign",
        [("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
        {"signer_name": "Aditya Kapse", "reason": "Approved", "position": "bottom-right", "pages": "last"},
    )
    assert status_sig["status"] == "completed"
    assert signed and "Aditya Kapse" in fitz.open(stream=signed, filetype="pdf")[1].get_text()


def test_redact_and_sanitize(client: TestClient) -> None:
    doc = fitz.open()
    page = doc.new_page(width=400, height=300)
    page.insert_text((40, 80), "Public text and SECRET-999 token")
    page.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(40, 100, 140, 120), "uri": "https://example.com"})
    doc.set_metadata({"title": "Internal", "author": "SecretAuthor"})
    doc.embfile_add("note.txt", b"hidden attachment")
    raw_pdf = doc.tobytes()

    status_red, redacted = _run_job(
        client,
        "redact",
        [("files", ("doc.pdf", raw_pdf, "application/pdf"))],
        {"terms": "SECRET-999", "case_sensitive": True, "pages": "all"},
    )
    assert status_red["status"] == "completed"
    assert redacted is not None
    red_text = fitz.open(stream=redacted, filetype="pdf")[0].get_text()
    assert "SECRET-999" not in red_text
    assert "Public text" in red_text

    status_san, sanitized = _run_job(
        client,
        "sanitize",
        [("files", ("doc.pdf", raw_pdf, "application/pdf"))],
        {
            "remove_metadata": True,
            "remove_javascript": True,
            "remove_attachments": True,
            "remove_annotations": True,
            "remove_links": True,
        },
    )
    assert status_san["status"] == "completed"
    assert sanitized is not None
    san_doc = fitz.open(stream=sanitized, filetype="pdf")
    assert not (san_doc.metadata or {}).get("author")
    assert san_doc.embfile_count() == 0
    assert len(san_doc[0].get_links()) == 0


def test_compare_tool(client: TestClient) -> None:
    pdf_a = make_sample_pdf(1, prefix="Alpha")
    pdf_b = make_sample_pdf(1, prefix="Beta")

    status_vis, vis_bytes = _run_job(
        client,
        "compare",
        [
            ("files", ("a.pdf", pdf_a, "application/pdf")),
            ("files", ("b.pdf", pdf_b, "application/pdf")),
        ],
        {"output_mode": "visual_pdf"},
    )
    assert status_vis["status"] == "completed"
    assert vis_bytes and len(fitz.open(stream=vis_bytes, filetype="pdf")) == 1

    status_txt, txt_bytes = _run_job(
        client,
        "compare",
        [
            ("files", ("a.pdf", pdf_a, "application/pdf")),
            ("files", ("b.pdf", pdf_b, "application/pdf")),
        ],
        {"output_mode": "text_report"},
    )
    assert status_txt["status"] == "completed"
    assert txt_bytes is not None
    report_text = fitz.open(stream=txt_bytes, filetype="pdf")[0].get_text()
    assert "-Alpha 1" in report_text and "+Beta 1" in report_text


def test_repair_and_pdfa(client: TestClient) -> None:
    pdf_bytes = make_sample_pdf(2)
    status_rep, rep_bytes = _run_job(
        client,
        "repair",
        [("files", ("broken.pdf", pdf_bytes, "application/pdf"))],
        {"mode": "standard"},
    )
    assert status_rep["status"] == "completed"
    assert rep_bytes and len(fitz.open(stream=rep_bytes, filetype="pdf")) == 2

    if shutil.which("gs") is not None:
        status_pdfa, pdfa_bytes = _run_job(
            client,
            "pdf-to-pdfa",
            [("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
            {"conformance": "2"},
        )
        assert status_pdfa["status"] == "completed"
        assert pdfa_bytes and len(fitz.open(stream=pdfa_bytes, filetype="pdf")) == 2


def test_form_fill_metadata_and_bookmarks(client: TestClient) -> None:
    form_pdf = _make_form_pdf()
    status_ff, filled = _run_job(
        client,
        "form-fill",
        [("files", ("form.pdf", form_pdf, "application/pdf"))],
        {"field_values": "full_name=Aditya Kapse; agree=true", "flatten": True},
    )
    assert status_ff["status"] == "completed"
    assert filled is not None
    filled_doc = fitz.open(stream=filled, filetype="pdf")
    assert "Aditya Kapse" in filled_doc[0].get_text()
    assert len(list(filled_doc[0].widgets() or [])) == 0

    pdf_bytes = make_sample_pdf(3)
    status_meta, meta_pdf = _run_job(
        client,
        "metadata",
        [("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
        {"action": "update", "title": "My Report", "author": "Aditya"},
    )
    assert status_meta["status"] == "completed"
    assert meta_pdf is not None
    meta_doc = fitz.open(stream=meta_pdf, filetype="pdf")
    assert meta_doc.metadata["title"] == "My Report"
    assert meta_doc.metadata["author"] == "Aditya"

    status_bm, bm_pdf = _run_job(
        client,
        "bookmarks",
        [("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
        {"action": "add", "entries": "1: Intro; 3: Summary"},
    )
    assert status_bm["status"] == "completed"
    assert bm_pdf is not None
    toc = fitz.open(stream=bm_pdf, filetype="pdf").get_toc()
    assert toc == [[1, "Intro", 1], [1, "Summary", 3]]
