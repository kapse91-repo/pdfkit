"""Tests for daily quota enforcement, Razorpay checkout/webhooks, and Stripe checkout/webhooks."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.conftest import make_sample_pdf


def _register_and_headers(client: TestClient, email: str) -> tuple[dict[str, Any], dict[str, str]]:
    res = client.post("/api/auth/register", json={"email": email, "password": "password123"})
    assert res.status_code == 201, res.text
    payload = res.json()
    return payload["user"], {"Authorization": f"Bearer {payload['access_token']}"}


def test_plan_upgrade_requires_payment_by_default(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PDFKIT_ALLOW_DEMO_PLAN_SWITCH", raising=False)
    _, headers = _register_and_headers(client, "paidonly@example.com")

    res = client.post("/api/auth/plan", headers=headers, json={"plan": "pro"})
    assert res.status_code == 402
    assert res.json()["error"]["code"] == "payment_required"


def test_daily_standard_and_ai_quota_enforcement(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PDFKIT_FREE_DAILY_RUNS", "2")
    monkeypatch.setenv("PDFKIT_FREE_AI_DAILY_RUNS", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-dummy")

    pdf_bytes = make_sample_pdf(num_pages=1, prefix="Quota")
    _, user_std_headers = _register_and_headers(client, "stdquota@example.com")

    # Invalid upload fails validation and must not burn quota
    bad = client.post(
        "/api/run/rotate",
        headers=user_std_headers,
        files={"files": ("bad.pdf", b"not-a-pdf", "application/pdf")},
        data={"options": json.dumps({"angle": 90, "pages": "all"})},
    )
    assert bad.status_code == 415
    status_before = client.get("/api/billing/status", headers=user_std_headers)
    assert status_before.status_code == 200
    assert status_before.json()["usage"]["standard_used"] == 0

    # Two standard runs succeed, third hits 402 quota_exceeded
    for _ in range(2):
        ok = client.post(
            "/api/run/rotate",
            headers=user_std_headers,
            files={"files": ("doc.pdf", pdf_bytes, "application/pdf")},
            data={"options": json.dumps({"angle": 90, "pages": "all"})},
        )
        assert ok.status_code == 202, ok.text

    blocked = client.post(
        "/api/run/rotate",
        headers=user_std_headers,
        files={"files": ("doc.pdf", pdf_bytes, "application/pdf")},
        data={"options": json.dumps({"angle": 90, "pages": "all"})},
    )
    assert blocked.status_code == 402
    assert blocked.json()["error"]["code"] == "quota_exceeded"

    # Separate user for AI quota check (mock OpenAI /chat/completions)
    _, user_ai_headers = _register_and_headers(client, "aiquota@example.com")
    orig_post = httpx.Client.post

    def fake_openai_post(self: httpx.Client, url: str, **kwargs: Any) -> httpx.Response:
        if "chat/completions" in str(url):
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "# Summary\n- OK"}}]},
            )
        return orig_post(self, url, **kwargs)

    monkeypatch.setattr(httpx.Client, "post", fake_openai_post)

    ai_ok = client.post(
        "/api/run/summarize",
        headers=user_ai_headers,
        files={"files": ("doc.pdf", pdf_bytes, "application/pdf")},
        data={"options": json.dumps({"style": "bullets", "language": "English", "output_format": "markdown"})},
    )
    assert ai_ok.status_code == 202, ai_ok.text

    ai_blocked = client.post(
        "/api/run/summarize",
        headers=user_ai_headers,
        files={"files": ("doc.pdf", pdf_bytes, "application/pdf")},
        data={"options": json.dumps({"style": "bullets", "language": "English", "output_format": "markdown"})},
    )
    assert ai_blocked.status_code == 402
    assert ai_blocked.json()["error"]["code"] == "ai_quota_exceeded"

    me = client.get("/api/auth/me", headers=user_ai_headers)
    assert me.status_code == 200
    assert me.json()["usage"]["ai_used"] == 1
    assert me.json()["usage"]["ai_limit"] == 1


def test_razorpay_order_verify_and_webhook(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_key123")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret_abc")
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "rzp_webhook_secret_xyz")

    _, headers1 = _register_and_headers(client, "rzp1@example.com")
    user2, headers2 = _register_and_headers(client, "rzp2@example.com")

    orig_post = httpx.Client.post
    order_seq = {"count": 0}

    def fake_rzp_post(self: httpx.Client, url: str, **kwargs: Any) -> httpx.Response:
        if "api.razorpay.com/v1/orders" in str(url):
            order_seq["count"] += 1
            return httpx.Response(200, json={"id": f"order_test_{order_seq['count']}"})
        return orig_post(self, url, **kwargs)

    monkeypatch.setattr(httpx.Client, "post", fake_rzp_post)

    # 1) Direct checkout verify flow
    order_res = client.post("/api/billing/razorpay/order", headers=headers1)
    assert order_res.status_code == 200, order_res.text
    order_id = order_res.json()["order_id"]
    assert order_id == "order_test_1"

    bad_verify = client.post(
        "/api/billing/razorpay/verify",
        headers=headers1,
        json={
            "razorpay_order_id": order_id,
            "razorpay_payment_id": "pay_test_1",
            "razorpay_signature": "deadbeef",
        },
    )
    assert bad_verify.status_code == 400

    msg = f"{order_id}|pay_test_1".encode("utf-8")
    valid_sig = hmac.new(b"rzp_test_secret_abc", msg, hashlib.sha256).hexdigest()
    good_verify = client.post(
        "/api/billing/razorpay/verify",
        headers=headers1,
        json={
            "razorpay_order_id": order_id,
            "razorpay_payment_id": "pay_test_1",
            "razorpay_signature": valid_sig,
        },
    )
    assert good_verify.status_code == 200, good_verify.text
    assert good_verify.json()["user"]["plan"] == "pro"

    # 2) Webhook verification flow
    order2_res = client.post("/api/billing/razorpay/order", headers=headers2)
    assert order2_res.status_code == 200
    order2_id = order2_res.json()["order_id"]

    webhook_body = json.dumps(
        {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": "pay_test_2",
                        "order_id": order2_id,
                        "notes": {"user_id": user2["id"]},
                    }
                }
            },
        }
    ).encode("utf-8")

    bad_wh = client.post(
        "/api/billing/razorpay/webhook",
        content=webhook_body,
        headers={"X-Razorpay-Signature": "invalid", "Content-Type": "application/json"},
    )
    assert bad_wh.status_code == 400

    good_wh_sig = hmac.new(b"rzp_webhook_secret_xyz", webhook_body, hashlib.sha256).hexdigest()
    good_wh = client.post(
        "/api/billing/razorpay/webhook",
        content=webhook_body,
        headers={"X-Razorpay-Signature": good_wh_sig, "Content-Type": "application/json"},
    )
    assert good_wh.status_code == 200, good_wh.text
    assert good_wh.json()["processed"] is True
    assert good_wh.json()["plan"] == "pro"

    me2 = client.get("/api/auth/me", headers=headers2)
    assert me2.status_code == 200
    assert me2.json()["user"]["plan"] == "pro"


def test_stripe_checkout_and_webhook(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_123")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_123")

    user, headers = _register_and_headers(client, "stripeuser@example.com")
    orig_post = httpx.Client.post

    def fake_stripe_post(self: httpx.Client, url: str, **kwargs: Any) -> httpx.Response:
        if "api.stripe.com/v1/checkout/sessions" in str(url):
            return httpx.Response(
                200,
                json={
                    "id": "cs_test_999",
                    "url": "https://checkout.stripe.com/c/pay/cs_test_999",
                },
            )
        return orig_post(self, url, **kwargs)

    monkeypatch.setattr(httpx.Client, "post", fake_stripe_post)

    session_res = client.post(
        "/api/billing/stripe/checkout",
        headers=headers,
        json={
            "success_url": "http://localhost:3000/account?payment=success",
            "cancel_url": "http://localhost:3000/account?payment=canceled",
        },
    )
    assert session_res.status_code == 200, session_res.text
    assert session_res.json()["session_id"] == "cs_test_999"
    assert "checkout.stripe.com" in session_res.json()["checkout_url"]

    raw_event = json.dumps(
        {
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": "cs_test_999",
                    "client_reference_id": user["id"],
                }
            },
        }
    ).encode("utf-8")

    # Bad signature
    bad_wh = client.post(
        "/api/billing/stripe/webhook",
        content=raw_event,
        headers={"Stripe-Signature": f"t={int(time.time())},v1=bad", "Content-Type": "application/json"},
    )
    assert bad_wh.status_code == 400

    # Expired timestamp
    old_ts = int(time.time()) - 600
    old_sig = hmac.new(b"whsec_test_123", f"{old_ts}.".encode("utf-8") + raw_event, hashlib.sha256).hexdigest()
    expired_wh = client.post(
        "/api/billing/stripe/webhook",
        content=raw_event,
        headers={"Stripe-Signature": f"t={old_ts},v1={old_sig}", "Content-Type": "application/json"},
    )
    assert expired_wh.status_code == 400

    # Valid signature
    now_ts = int(time.time())
    good_sig = hmac.new(b"whsec_test_123", f"{now_ts}.".encode("utf-8") + raw_event, hashlib.sha256).hexdigest()
    good_wh = client.post(
        "/api/billing/stripe/webhook",
        content=raw_event,
        headers={"Stripe-Signature": f"t={now_ts},v1={good_sig}", "Content-Type": "application/json"},
    )
    assert good_wh.status_code == 200, good_wh.text
    assert good_wh.json()["processed"] is True
    assert good_wh.json()["plan"] == "pro"

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["plan"] == "pro"
