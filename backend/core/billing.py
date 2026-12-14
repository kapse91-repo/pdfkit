"""Razorpay & Stripe payment order creation, signature verification, and webhook handlers."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import uuid
from typing import Any

import httpx

from core.accounts import _db_conn, init_accounts_db, update_user_plan
from core.validate import ValidationError


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(100, int(raw))
    except ValueError:
        return default


def is_demo_plan_switch_allowed() -> bool:
    """Return whether unverified plan switching is explicitly enabled (for tests/dev)."""
    return os.getenv("PDFKIT_ALLOW_DEMO_PLAN_SWITCH", "false").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def get_billing_config() -> dict[str, Any]:
    """Return public payment gateway availability and pricing."""
    rzp_key = os.getenv("RAZORPAY_KEY_ID", "").strip()
    rzp_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    stripe_key = os.getenv("STRIPE_SECRET_KEY", "").strip()
    return {
        "razorpay_enabled": bool(rzp_key and rzp_secret),
        "razorpay_key_id": rzp_key if (rzp_key and rzp_secret) else None,
        "stripe_enabled": bool(stripe_key),
        "demo_upgrade_enabled": is_demo_plan_switch_allowed(),
        "pro_price_inr_paise": _env_int("PDFKIT_PRO_PRICE_INR_PAISE", 19900),
        "pro_price_usd_cents": _env_int("PDFKIT_PRO_PRICE_USD_CENTS", 500),
    }


def _record_payment(
    user_id: str,
    provider: str,
    external_order_id: str,
    amount: int,
    currency: str,
) -> None:
    init_accounts_db()
    with _db_conn() as conn:
        conn.execute(
            """
            INSERT INTO payments (id, user_id, provider, external_order_id, amount, currency, plan, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'pro', 'created', ?)
            """,
            (str(uuid.uuid4()), user_id, provider, external_order_id, amount, currency, time.time()),
        )


def _mark_payment_paid(provider: str, external_order_id: str, fallback_user_id: str | None = None) -> dict[str, Any]:
    init_accounts_db()
    with _db_conn() as conn:
        row = conn.execute(
            "SELECT user_id, status FROM payments WHERE provider = ? AND external_order_id = ?",
            (provider, external_order_id),
        ).fetchone()
        if row is not None:
            user_id = row["user_id"]
            if row["status"] != "paid":
                conn.execute(
                    "UPDATE payments SET status = 'paid', paid_at = ? WHERE provider = ? AND external_order_id = ?",
                    (time.time(), provider, external_order_id),
                )
        elif fallback_user_id:
            user_id = fallback_user_id
        else:
            raise ValidationError("Payment order record not found.", status_code=404, code="payment_not_found")

    return update_user_plan(user_id, "pro")


def create_razorpay_order(user: dict[str, Any]) -> dict[str, Any]:
    """Create a Razorpay order for Pro upgrade (INR / UPI / Cards)."""
    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    if not key_id or not key_secret:
        raise ValidationError(
            "Razorpay is not configured on this server.",
            status_code=503,
            code="razorpay_not_configured",
        )

    amount = _env_int("PDFKIT_PRO_PRICE_INR_PAISE", 19900)
    payload = {
        "amount": amount,
        "currency": "INR",
        "receipt": f"pdfkit_{user['id'][:12]}_{int(time.time())}",
        "notes": {"user_id": user["id"], "plan": "pro"},
    }

    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                "https://api.razorpay.com/v1/orders",
                auth=(key_id, key_secret),
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise ValidationError("Could not reach Razorpay API.", status_code=502, code="razorpay_network_error") from exc

    if resp.status_code >= 400:
        raise ValidationError("Razorpay failed to create order.", status_code=502, code="razorpay_order_failed")

    data = resp.json()
    order_id = data.get("id")
    if not order_id:
        raise ValidationError("Invalid response from Razorpay.", status_code=502, code="razorpay_bad_response")

    _record_payment(user["id"], "razorpay", order_id, amount, "INR")
    return {
        "order_id": order_id,
        "amount": amount,
        "currency": "INR",
        "key_id": key_id,
    }


def verify_razorpay_payment(
    user_id: str,
    order_id: str,
    payment_id: str,
    signature: str,
) -> dict[str, Any]:
    """Verify Razorpay checkout HMAC-SHA256 signature and activate Pro plan."""
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    if not key_secret:
        raise ValidationError("Razorpay is not configured.", status_code=503, code="razorpay_not_configured")

    msg = f"{order_id.strip()}|{payment_id.strip()}".encode("utf-8")
    expected = hmac.new(key_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.strip()):
        raise ValidationError("Invalid Razorpay payment signature.", status_code=400, code="invalid_signature")

    return _mark_payment_paid("razorpay", order_id.strip(), fallback_user_id=user_id)


def handle_razorpay_webhook(raw_body: bytes, signature: str | None) -> dict[str, Any]:
    """Verify Razorpay webhook signature and upgrade user on captured/paid order."""
    webhook_secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
    if not webhook_secret:
        raise ValidationError("Razorpay webhook secret not configured.", status_code=503, code="webhook_not_configured")
    if not signature:
        raise ValidationError("Missing X-Razorpay-Signature header.", status_code=400, code="missing_signature")

    expected = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature.strip()):
        raise ValidationError("Invalid Razorpay webhook signature.", status_code=400, code="invalid_signature")

    event = json.loads(raw_body.decode("utf-8"))
    event_name = event.get("event", "")
    if event_name not in {"payment.captured", "order.paid"}:
        return {"processed": False, "event": event_name}

    payload = event.get("payload") or {}
    payment_entity = (payload.get("payment") or {}).get("entity") or {}
    order_entity = (payload.get("order") or {}).get("entity") or {}
    order_id = payment_entity.get("order_id") or order_entity.get("id")
    notes = payment_entity.get("notes") or order_entity.get("notes") or {}
    if not order_id:
        return {"processed": False, "event": event_name}

    user = _mark_payment_paid("razorpay", order_id, fallback_user_id=notes.get("user_id"))
    return {"processed": True, "user_id": user["id"], "plan": user["plan"]}


def create_stripe_checkout_session(
    user: dict[str, Any],
    success_url: str,
    cancel_url: str,
) -> dict[str, Any]:
    """Create a Stripe Checkout session for Pro upgrade (USD / International Cards)."""
    secret_key = os.getenv("STRIPE_SECRET_KEY", "").strip()
    if not secret_key:
        raise ValidationError(
            "Stripe is not configured on this server.",
            status_code=503,
            code="stripe_not_configured",
        )

    amount = _env_int("PDFKIT_PRO_PRICE_USD_CENTS", 500)
    form_data = {
        "mode": "payment",
        "success_url": success_url,
        "cancel_url": cancel_url,
        "client_reference_id": user["id"],
        "customer_email": user["email"],
        "line_items[0][price_data][currency]": "usd",
        "line_items[0][price_data][product_data][name]": "PDFKit Pro Plan (30 Days)",
        "line_items[0][price_data][unit_amount]": str(amount),
        "line_items[0][quantity]": "1",
        "metadata[user_id]": user["id"],
        "metadata[plan]": "pro",
    }

    try:
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(
                "https://api.stripe.com/v1/checkout/sessions",
                headers={"Authorization": f"Bearer {secret_key}"},
                data=form_data,
            )
    except httpx.HTTPError as exc:
        raise ValidationError("Could not reach Stripe API.", status_code=502, code="stripe_network_error") from exc

    if resp.status_code >= 400:
        raise ValidationError("Stripe failed to create checkout session.", status_code=502, code="stripe_session_failed")

    data = resp.json()
    session_id = data.get("id")
    checkout_url = data.get("url")
    if not session_id or not checkout_url:
        raise ValidationError("Invalid response from Stripe.", status_code=502, code="stripe_bad_response")

    _record_payment(user["id"], "stripe", session_id, amount, "USD")
    return {"session_id": session_id, "checkout_url": checkout_url}


def _verify_stripe_signature(raw_body: bytes, sig_header: str, webhook_secret: str) -> None:
    parts: dict[str, list[str]] = {}
    for item in sig_header.split(","):
        if "=" not in item:
            continue
        k, v = item.strip().split("=", 1)
        parts.setdefault(k, []).append(v)

    timestamps = parts.get("t") or []
    signatures = parts.get("v1") or []
    if not timestamps or not signatures:
        raise ValidationError("Malformed Stripe-Signature header.", status_code=400, code="invalid_signature")

    try:
        ts_val = int(timestamps[0])
    except ValueError as exc:
        raise ValidationError("Invalid Stripe signature timestamp.", status_code=400, code="invalid_signature") from exc

    if abs(int(time.time()) - ts_val) > 300:
        raise ValidationError("Expired Stripe webhook timestamp.", status_code=400, code="expired_signature")

    signed_payload = f"{timestamps[0]}.".encode("utf-8") + raw_body
    expected = hmac.new(webhook_secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, sig) for sig in signatures):
        raise ValidationError("Invalid Stripe webhook signature.", status_code=400, code="invalid_signature")


def handle_stripe_webhook(raw_body: bytes, sig_header: str | None) -> dict[str, Any]:
    """Verify Stripe webhook signature and activate Pro on ``checkout.session.completed``."""
    webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    if not webhook_secret:
        raise ValidationError("Stripe webhook secret not configured.", status_code=503, code="webhook_not_configured")
    if not sig_header:
        raise ValidationError("Missing Stripe-Signature header.", status_code=400, code="missing_signature")

    _verify_stripe_signature(raw_body, sig_header, webhook_secret)
    event = json.loads(raw_body.decode("utf-8"))
    if event.get("type") != "checkout.session.completed":
        return {"processed": False, "event": event.get("type")}

    obj = (event.get("data") or {}).get("object") or {}
    session_id = obj.get("id")
    user_id = obj.get("client_reference_id") or (obj.get("metadata") or {}).get("user_id")
    if not session_id:
        return {"processed": False, "event": "checkout.session.completed"}

    user = _mark_payment_paid("stripe", session_id, fallback_user_id=user_id)
    return {"processed": True, "user_id": user["id"], "plan": user["plan"]}
