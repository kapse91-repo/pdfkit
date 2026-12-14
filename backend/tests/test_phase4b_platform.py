"""Tests for Phase 4B: accounts, plans, API keys, batch workflows, and SSRF-safe cloud import."""

from __future__ import annotations

import json
from typing import Any

import fitz
import httpx
import pytest
from fastapi.testclient import TestClient

from core.cloud_import import normalize_cloud_url
from tests.conftest import make_sample_pdf


def test_accounts_plans_and_api_keys(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PDFKIT_ALLOW_DEMO_PLAN_SWITCH", "true")
    reg = client.post("/api/auth/register", json={"email": "aditya@example.com", "password": "password123"})
    assert reg.status_code == 201, reg.text
    token = reg.json()["access_token"]
    assert reg.json()["user"]["plan"] == "free"

    dup = client.post("/api/auth/register", json={"email": "aditya@example.com", "password": "password123"})
    assert dup.status_code == 409

    login = client.post("/api/auth/login", json={"email": "aditya@example.com", "password": "password123"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "aditya@example.com"

    up = client.post("/api/auth/plan", headers=headers, json={"plan": "pro"})
    assert up.status_code == 200
    assert up.json()["user"]["plan"] == "pro"
    assert up.json()["user"]["limits"]["max_batch_steps"] == 10

    key_res = client.post("/api/keys", headers=headers, json={"name": "CI Pipeline"})
    assert key_res.status_code == 201
    raw_key = key_res.json()["api_key"]
    key_id = key_res.json()["id"]
    assert raw_key.startswith("pk_live_")

    via_key = client.get("/api/auth/me", headers={"X-API-Key": raw_key})
    assert via_key.status_code == 200
    assert via_key.json()["user"]["plan"] == "pro"

    listed = client.get("/api/keys", headers=headers)
    assert listed.status_code == 200
    assert "api_key" not in listed.json()["keys"][0]

    preflight = client.options(
        f"/api/keys/{key_id}",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert preflight.status_code == 200
    assert "DELETE" in preflight.headers.get("access-control-allow-methods", "")

    rev = client.delete(f"/api/keys/{key_id}", headers=headers)
    assert rev.status_code == 200
    assert client.get("/api/auth/me", headers={"X-API-Key": raw_key}).status_code == 401


def test_batch_workflow_pipeline_and_plan_limits(client: TestClient) -> None:
    pdf = make_sample_pdf(2)
    steps = [
        {"slug": "rotate", "options": {"angle": "90", "pages": "all"}},
        {"slug": "watermark", "options": {"text": "BATCH-OK", "position": "center"}},
        {"slug": "page-numbers", "options": {"position": "bottom-center", "start_number": 1}},
    ]
    res = client.post(
        "/api/batch",
        files=[("files", ("input.pdf", pdf, "application/pdf"))],
        data={"steps": json.dumps(steps)},
    )
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]
    status = client.get(f"/api/jobs/{job_id}").json()
    assert status["status"] == "completed", status

    dl = client.get(f"/api/download/{job_id}")
    assert dl.status_code == 200
    out_doc = fitz.open(stream=dl.content, filetype="pdf")
    assert out_doc[0].rotation == 90
    assert "BATCH-OK" in out_doc[0].get_text()

    # Free/anonymous limit is 3 steps
    too_many = steps + [{"slug": "linearize", "options": {}}]
    blocked = client.post(
        "/api/batch",
        files=[("files", ("input.pdf", pdf, "application/pdf"))],
        data={"steps": json.dumps(too_many)},
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "batch_step_limit"


def test_cloud_import_ssrf_guard_and_mocked_download(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert normalize_cloud_url("https://drive.google.com/file/d/abc123XYZ/view?usp=sharing") == (
        "https://drive.google.com/uc?export=download&id=abc123XYZ"
    )
    assert "dl=1" in normalize_cloud_url("https://www.dropbox.com/s/xyz/test.pdf?dl=0")

    for bad_url in (
        "http://drive.google.com/file/d/123/view",
        "https://169.254.169.254/latest/meta-data",
        "https://localhost:8000/api/health",
        "https://evil.example.com/payload.pdf",
    ):
        bad = client.post("/api/import/cloud", json={"slug": "rotate", "url": bad_url})
        assert bad.status_code == 422

    pdf_bytes = make_sample_pdf(1)

    class _MockStreamResp:
        def __init__(self) -> None:
            self.status_code = 200
            self.headers = {"content-type": "application/pdf"}

        def __enter__(self) -> "_MockStreamResp":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def iter_bytes(self, chunk_size: int = 65536):
            del chunk_size
            yield pdf_bytes

    monkeypatch.setattr("core.cloud_import._verify_public_host", lambda url: None)
    monkeypatch.setattr(httpx.Client, "stream", lambda self, method, url: _MockStreamResp())

    ok = client.post(
        "/api/import/cloud",
        json={
            "slug": "rotate",
            "url": "https://drive.google.com/file/d/demoFile123/view",
            "options": {"angle": "180", "pages": "all"},
        },
    )
    assert ok.status_code == 202, ok.text
    job_id = ok.json()["job_id"]
    status = client.get(f"/api/jobs/{job_id}").json()
    assert status["status"] == "completed", status
    dl = client.get(f"/api/download/{job_id}")
    assert dl.status_code == 200
    assert fitz.open(stream=dl.content, filetype="pdf")[0].rotation == 180


def test_password_registration_disabled_blocks_arbitrary_signups(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PDFKIT_ALLOW_PASSWORD_REGISTER", "false")
    cfg = client.get("/api/auth/config")
    assert cfg.status_code == 200
    assert cfg.json()["allow_password_register"] is False

    reg = client.post("/api/auth/register", json={"email": "random@fake.com", "password": "password123"})
    assert reg.status_code == 403
    assert reg.json()["error"]["code"] == "registration_disabled"

    login = client.post("/api/auth/login", json={"email": "random@fake.com", "password": "password123"})
    assert login.status_code == 401


def test_google_signin_config_verification_and_account_linking(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    cfg_off = client.get("/api/auth/config")
    assert cfg_off.status_code == 200
    assert cfg_off.json()["google_enabled"] is False

    unconf = client.post("/api/auth/google", json={"id_token": "tok"})
    assert unconf.status_code == 503

    monkeypatch.setenv("GOOGLE_CLIENT_ID", "demo-client.apps.googleusercontent.com")
    cfg_on = client.get("/api/auth/config")
    assert cfg_on.status_code == 200
    assert cfg_on.json()["google_enabled"] is True
    assert cfg_on.json()["google_client_id"] == "demo-client.apps.googleusercontent.com"

    # Reject unverified Google email
    monkeypatch.setattr(
        "core.accounts._verify_google_id_token",
        lambda token, cid: {
            "iss": "https://accounts.google.com",
            "sub": "g-unverified",
            "email": "unverified@gmail.com",
            "email_verified": False,
        },
    )
    bad_unverified = client.post("/api/auth/google", json={"id_token": "tok"})
    assert bad_unverified.status_code == 401
    assert bad_unverified.json()["error"]["code"] == "unverified_google_email"

    # Accept verified Google account
    monkeypatch.setattr(
        "core.accounts._verify_google_id_token",
        lambda token, cid: {
            "iss": "https://accounts.google.com",
            "sub": "g-user-12345",
            "email": "aditya.verified@gmail.com",
            "email_verified": True,
            "name": "Aditya Kapse",
        },
    )
    ok = client.post("/api/auth/google", json={"id_token": "valid-google-jwt"})
    assert ok.status_code == 200, ok.text
    user = ok.json()["user"]
    token = ok.json()["access_token"]
    assert user["email"] == "aditya.verified@gmail.com"
    assert user["name"] == "Aditya Kapse"
    assert user["auth_provider"] == "google"

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["user"]["id"] == user["id"]

    # Password login must never work for a Google-only account
    pw_attempt = client.post(
        "/api/auth/login",
        json={"email": "aditya.verified@gmail.com", "password": "!google_oauth_only"},
    )
    assert pw_attempt.status_code == 401

    # Re-signing in with Google returns same user ID
    ok2 = client.post("/api/auth/google", json={"id_token": "valid-google-jwt"})
    assert ok2.status_code == 200
    assert ok2.json()["user"]["id"] == user["id"]


def test_pdf_preview_pages_and_cleanup(client: TestClient, isolated_storage: Path) -> None:
    pdf_bytes = make_sample_pdf(3, prefix="Preview")
    res = client.post(
        "/api/preview/pages",
        files=[("files", ("doc.pdf", pdf_bytes, "application/pdf"))],
        data={"max_pages": "10"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_pages"] == 3
    assert body["rendered_pages"] == 3
    assert len(body["pages"]) == 3
    assert body["pages"][0]["page"] == 1
    assert body["pages"][0]["thumbnail"].startswith("data:image/jpeg;base64,")

    # Non-PDF bytes rejected cleanly
    bad = client.post(
        "/api/preview/pages",
        files=[("files", ("bad.pdf", b"not-a-pdf", "application/pdf"))],
    )
    assert bad.status_code == 415

    # Preview workspaces must be deleted immediately
    jobs_dir = isolated_storage / "jobs"
    assert list(jobs_dir.iterdir()) == []
