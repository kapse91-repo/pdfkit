"""End-to-end API tests for Phase 4A AI tools using mocked OpenAI-compatible HTTP responses."""

from __future__ import annotations

import io
import json
from typing import Any

import fitz
import httpx
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from tests.conftest import make_sample_pdf


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
        self.status_code = status_code
        self._payload = payload

    def json(self) -> dict[str, Any]:
        return self._payload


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


def test_all_39_tools_registered(client: TestClient) -> None:
    res = client.get("/api/tools")
    assert res.status_code == 200
    slugs = {item["slug"] for item in res.json()["tools"]}
    expected_ai = {"summarize", "chat-with-pdf", "translate", "table-extract", "invoice-extract"}
    assert expected_ai.issubset(slugs)
    assert len(slugs) >= 39


def test_ai_tools_fail_cleanly_without_openai_api_key(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    pdf = make_sample_pdf(1, prefix="Contract")
    status, content = _run_job(
        client,
        "summarize",
        [("files", ("doc.pdf", pdf, "application/pdf"))],
        {"style": "concise", "language": "English", "output_format": "markdown"},
    )
    assert content is None
    assert status["status"] == "failed"
    assert "OPENAI_API_KEY" in (status["error"] or "")


def test_summarize_chat_and_translate_with_mocked_openai(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-123")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    captured_requests: list[dict[str, Any]] = []
    orig_post = httpx.Client.post

    def fake_post(self: httpx.Client, url: Any, **kwargs: Any) -> Any:
        if "/chat/completions" not in str(url):
            return orig_post(self, url, **kwargs)
        body = kwargs.get("json") or {}
        captured_requests.append({"url": str(url), "body": body})
        system_msg = body["messages"][0]["content"]
        if "translator" in system_msg.lower():
            reply = "यह दस्तावेज़ का अनुवाद है।"
        elif "answer the user's question" in system_msg.lower():
            reply = "The document mentions Page 1 content [Page 1]."
        else:
            reply = "- Summary point 1\n- Summary point 2"
        return _FakeResponse(200, {"choices": [{"message": {"content": reply}}]})

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    pdf = make_sample_pdf(2, prefix="Quarterly")

    status_sum, md_bytes = _run_job(
        client,
        "summarize",
        [("files", ("report.pdf", pdf, "application/pdf"))],
        {"style": "bullets", "language": "English", "output_format": "markdown"},
    )
    assert status_sum["status"] == "completed"
    assert md_bytes and "Summary point 1" in md_bytes.decode("utf-8")

    status_sum_pdf, pdf_bytes = _run_job(
        client,
        "summarize",
        [("files", ("report.pdf", pdf, "application/pdf"))],
        {"style": "concise", "language": "English", "output_format": "pdf"},
    )
    assert status_sum_pdf["status"] == "completed"
    assert pdf_bytes and "Summary point 1" in fitz.open(stream=pdf_bytes, filetype="pdf")[0].get_text()

    status_chat, chat_bytes = _run_job(
        client,
        "chat-with-pdf",
        [("files", ("report.pdf", pdf, "application/pdf"))],
        {"question": "What is on page 1?", "pages": "1", "output_format": "markdown"},
    )
    assert status_chat["status"] == "completed"
    assert chat_bytes and "[Page 1]" in chat_bytes.decode("utf-8")

    status_tr, tr_bytes = _run_job(
        client,
        "translate",
        [("files", ("report.pdf", pdf, "application/pdf"))],
        {"target_language": "Hindi", "pages": "1", "output_format": "markdown"},
    )
    assert status_tr["status"] == "completed"
    assert tr_bytes and "यह दस्तावेज़ का अनुवाद है।" in tr_bytes.decode("utf-8")
    assert all(req["url"] == "https://api.openai.com/v1/chat/completions" for req in captured_requests)


def test_table_and_invoice_extract_with_mocked_openai(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-123")
    orig_post = httpx.Client.post

    def fake_post(self: httpx.Client, url: Any, **kwargs: Any) -> Any:
        if "/chat/completions" not in str(url):
            return orig_post(self, url, **kwargs)
        body = kwargs.get("json") or {}
        system_msg = body["messages"][0]["content"]
        if "invoice" in system_msg.lower():
            content = json.dumps(
                {
                    "vendor_name": "Acme Corp",
                    "invoice_number": "INV-2026-01",
                    "invoice_date": "2026-12-01",
                    "due_date": "2026-12-31",
                    "currency": "INR",
                    "subtotal": 1000,
                    "tax": 180,
                    "total": 1180,
                    "line_items": [
                        {"description": "PDF Pro License", "quantity": 1, "unit_price": 1000, "amount": 1000}
                    ],
                }
            )
        else:
            content = json.dumps(
                {
                    "tables": [
                        {
                            "title": "Sales",
                            "headers": ["Product", "Revenue"],
                            "rows": [["PDFKit", "5000"]],
                        }
                    ]
                }
            )
        return _FakeResponse(200, {"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    pdf = make_sample_pdf(1, prefix="Invoice")

    status_tbl, xlsx_bytes = _run_job(
        client,
        "table-extract",
        [("files", ("data.pdf", pdf, "application/pdf"))],
        {"pages": "1", "output_format": "xlsx"},
    )
    assert status_tbl["status"] == "completed"
    assert xlsx_bytes is not None
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    assert wb["Sales"]["A2"].value == "PDFKit"

    status_csv, csv_bytes = _run_job(
        client,
        "table-extract",
        [("files", ("data.pdf", pdf, "application/pdf"))],
        {"pages": "1", "output_format": "csv"},
    )
    assert status_csv["status"] == "completed"
    assert csv_bytes and "Product,Revenue" in csv_bytes.decode("utf-8")

    status_inv, inv_json = _run_job(
        client,
        "invoice-extract",
        [("files", ("inv.pdf", pdf, "application/pdf"))],
        {"output_format": "json"},
    )
    assert status_inv["status"] == "completed"
    assert inv_json is not None
    parsed_inv = json.loads(inv_json.decode("utf-8"))
    assert parsed_inv["vendor_name"] == "Acme Corp"
    assert parsed_inv["total"] == 1180

    status_inv_xl, inv_xlsx = _run_job(
        client,
        "invoice-extract",
        [("files", ("inv.pdf", pdf, "application/pdf"))],
        {"output_format": "xlsx"},
    )
    assert status_inv_xl["status"] == "completed"
    assert inv_xlsx is not None
    inv_wb = load_workbook(io.BytesIO(inv_xlsx))
    assert inv_wb["Invoice_Summary"]["B2"].value == "Acme Corp"
    assert inv_wb["Line_Items"]["A2"].value == "PDF Pro License"
