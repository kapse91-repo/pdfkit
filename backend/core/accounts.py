"""User accounts, plans, HMAC session tokens, and API key management (SQLite)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from core.storage import get_storage_dir
from core.validate import ValidationError

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_VALID_PLANS = {"free", "pro"}
_TOKEN_TTL_SECONDS = 7 * 24 * 3600


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        return default


def get_plan_limits(plan: str) -> dict[str, Any]:
    """Return current plan limits including env-configured daily run & AI quotas."""
    normalized = plan if plan in _VALID_PLANS else "free"
    if normalized == "pro":
        std_limit = _env_int("PDFKIT_PRO_DAILY_RUNS", 500)
        ai_limit = _env_int("PDFKIT_PRO_AI_DAILY_RUNS", 100)
        return {
            "name": "Pro",
            "max_batch_steps": 10,
            "max_api_keys": 10,
            "daily_standard_limit": std_limit,
            "daily_ai_limit": ai_limit,
            "daily_runs_label": f"{std_limit} runs/day · {ai_limit} AI runs/day",
        }
    std_limit = _env_int("PDFKIT_FREE_DAILY_RUNS", 15)
    ai_limit = _env_int("PDFKIT_FREE_AI_DAILY_RUNS", 2)
    return {
        "name": "Free",
        "max_batch_steps": 3,
        "max_api_keys": 2,
        "daily_standard_limit": std_limit,
        "daily_ai_limit": ai_limit,
        "daily_runs_label": f"{std_limit} runs/day · {ai_limit} AI runs/day",
    }


PLAN_METADATA: dict[str, dict[str, Any]] = {
    "free": get_plan_limits("free"),
    "pro": get_plan_limits("pro"),
}


def _get_db_path() -> Path:
    raw = os.getenv("PDFKIT_DB_PATH")
    if raw:
        path = Path(raw).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    return get_storage_dir() / "pdfkit.db"


def _get_secret_key() -> bytes:
    env_secret = os.getenv("PDFKIT_SECRET_KEY", "").strip()
    if env_secret:
        return env_secret.encode("utf-8")
    secret_file = get_storage_dir() / ".session_secret"
    if secret_file.exists():
        return secret_file.read_text(encoding="utf-8").strip().encode("utf-8")
    generated = secrets.token_hex(32)
    secret_file.write_text(generated, encoding="utf-8")
    return generated.encode("utf-8")


@contextmanager
def _db_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(_get_db_path()), timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_accounts_db() -> None:
    """Create accounts and API key tables if they do not exist."""
    with _db_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                plan TEXT NOT NULL DEFAULT 'free',
                auth_provider TEXT NOT NULL DEFAULT 'password',
                google_sub TEXT,
                display_name TEXT,
                created_at REAL NOT NULL
            )
            """
        )
        existing_cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "auth_provider" not in existing_cols:
            conn.execute("ALTER TABLE users ADD COLUMN auth_provider TEXT NOT NULL DEFAULT 'password'")
        if "google_sub" not in existing_cols:
            conn.execute("ALTER TABLE users ADD COLUMN google_sub TEXT")
        if "display_name" not in existing_cols:
            conn.execute("ALTER TABLE users ADD COLUMN display_name TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_google_sub ON users(google_sub) WHERE google_sub IS NOT NULL"
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS api_keys (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                name TEXT NOT NULL,
                key_prefix TEXT NOT NULL,
                key_hash TEXT UNIQUE NOT NULL,
                created_at REAL NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS usage_daily (
                subject TEXT NOT NULL,
                day TEXT NOT NULL,
                standard_runs INTEGER NOT NULL DEFAULT 0,
                ai_runs INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (subject, day)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS payments (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                external_order_id TEXT UNIQUE NOT NULL,
                amount INTEGER NOT NULL,
                currency TEXT NOT NULL,
                plan TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'created',
                created_at REAL NOT NULL,
                paid_at REAL,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
            """
        )


def _hash_password(password: str, salt: bytes | None = None) -> str:
    actual_salt = salt if salt is not None else os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), actual_salt, 100_000)
    return f"pbkdf2_sha256${actual_salt.hex()}${digest.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt_hex, digest_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    computed = _hash_password(password, bytes.fromhex(salt_hex))
    return hmac.compare_digest(computed, stored_hash)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(user_id: str) -> str:
    """Create a signed HMAC-SHA256 session token for ``user_id``."""
    payload = json.dumps({"sub": user_id, "exp": int(time.time()) + _TOKEN_TTL_SECONDS}).encode("utf-8")
    encoded = _b64url_encode(payload)
    sig = hmac.new(_get_secret_key(), encoded.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded}.{_b64url_encode(sig)}"


def verify_access_token(token: str) -> str | None:
    """Verify a session token and return the ``user_id``, or ``None`` if invalid/expired."""
    if "." not in token:
        return None
    encoded, sig_part = token.split(".", 1)
    expected_sig = hmac.new(_get_secret_key(), encoded.encode("ascii"), hashlib.sha256).digest()
    try:
        provided_sig = _b64url_decode(sig_part)
    except Exception:
        return None
    if not hmac.compare_digest(expected_sig, provided_sig):
        return None
    try:
        payload = json.loads(_b64url_decode(encoded).decode("utf-8"))
    except Exception:
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    sub = payload.get("sub")
    return str(sub) if sub else None


def _user_summary(row: sqlite3.Row) -> dict[str, Any]:
    plan = row["plan"] if row["plan"] in _VALID_PLANS else "free"
    keys = row.keys()
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["display_name"] if "display_name" in keys else None,
        "auth_provider": (row["auth_provider"] if "auth_provider" in keys else None) or "password",
        "plan": plan,
        "limits": get_plan_limits(plan),
    }


def is_password_register_allowed() -> bool:
    """Return whether open unverified email/password registration is enabled."""
    raw = os.getenv("PDFKIT_ALLOW_PASSWORD_REGISTER", "false").strip().lower()
    if raw == "auto":
        return not bool(os.getenv("GOOGLE_CLIENT_ID", "").strip())
    return raw in {"1", "true", "yes"}


def get_auth_config() -> dict[str, Any]:
    """Return public authentication provider availability."""
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    return {
        "google_enabled": bool(client_id),
        "google_client_id": client_id or None,
        "allow_password_register": is_password_register_allowed(),
    }


def _verify_google_id_token(id_token_str: str, client_id: str) -> dict[str, Any]:
    """Verify a Google Identity Services ID token and return its claims."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    return dict(
        google_id_token.verify_oauth2_token(
            id_token_str,
            google_requests.Request(),
            client_id,
        )
    )


def register_user(email: str, password: str) -> dict[str, Any]:
    """Create a new user account on the free plan when password signup is enabled."""
    if not is_password_register_allowed():
        raise ValidationError(
            "Open email/password registration is disabled. Please sign in with Google.",
            status_code=403,
            code="registration_disabled",
        )
    init_accounts_db()
    cleaned_email = email.strip().lower()
    if not _EMAIL_RE.match(cleaned_email):
        raise ValidationError("Enter a valid email address.", status_code=422, code="invalid_email")
    if len(password) < 8:
        raise ValidationError(
            "Password must be at least 8 characters.",
            status_code=422,
            code="weak_password",
        )

    user_id = str(uuid.uuid4())
    pw_hash = _hash_password(password)
    now = time.time()
    try:
        with _db_conn() as conn:
            conn.execute(
                "INSERT INTO users (id, email, password_hash, plan, auth_provider, created_at) VALUES (?, ?, ?, 'free', 'password', ?)",
                (user_id, cleaned_email, pw_hash, now),
            )
    except sqlite3.IntegrityError as exc:
        raise ValidationError("An account with this email already exists.", status_code=409, code="email_exists") from exc

    return {
        "id": user_id,
        "email": cleaned_email,
        "name": None,
        "auth_provider": "password",
        "plan": "free",
        "limits": get_plan_limits("free"),
    }


def authenticate_google_user(id_token_str: str) -> dict[str, Any]:
    """Verify a Google ID token, upsert the user with verified email, and return user summary."""
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise ValidationError(
            "Google Sign-In is not configured on this server.",
            status_code=503,
            code="google_not_configured",
        )
    cleaned_token = id_token_str.strip()
    if not cleaned_token:
        raise ValidationError("Missing Google credential token.", status_code=400, code="missing_google_token")

    try:
        claims = _verify_google_id_token(cleaned_token, client_id)
    except Exception as exc:
        raise ValidationError("Invalid or expired Google Sign-In token.", status_code=401, code="invalid_google_token") from exc

    if claims.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}:
        raise ValidationError("Untrusted Google token issuer.", status_code=401, code="invalid_google_token")
    if claims.get("email_verified") is not True:
        raise ValidationError("Google account email is not verified.", status_code=401, code="unverified_google_email")

    google_sub = str(claims.get("sub") or "").strip()
    email = str(claims.get("email") or "").strip().lower()
    display_name = str(claims.get("name") or "").strip() or None
    if not google_sub or not email or not _EMAIL_RE.match(email):
        raise ValidationError("Google account did not provide a valid email.", status_code=401, code="invalid_google_token")

    init_accounts_db()
    with _db_conn() as conn:
        row = conn.execute(
            "SELECT id, email, plan, auth_provider, display_name FROM users WHERE google_sub = ?",
            (google_sub,),
        ).fetchone()
        if row is not None:
            if display_name and row["display_name"] != display_name:
                conn.execute("UPDATE users SET display_name = ? WHERE id = ?", (display_name, row["id"]))
                row = conn.execute(
                    "SELECT id, email, plan, auth_provider, display_name FROM users WHERE id = ?",
                    (row["id"],),
                ).fetchone()
            assert row is not None
            return _user_summary(row)

        by_email = conn.execute(
            "SELECT id, email, plan, auth_provider, display_name FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if by_email is not None:
            conn.execute(
                "UPDATE users SET google_sub = ?, display_name = COALESCE(display_name, ?) WHERE id = ?",
                (google_sub, display_name, by_email["id"]),
            )
            linked = conn.execute(
                "SELECT id, email, plan, auth_provider, display_name FROM users WHERE id = ?",
                (by_email["id"],),
            ).fetchone()
            assert linked is not None
            return _user_summary(linked)

        user_id = str(uuid.uuid4())
        conn.execute(
            """
            INSERT INTO users (id, email, password_hash, plan, auth_provider, google_sub, display_name, created_at)
            VALUES (?, ?, '!google_oauth_only', 'free', 'google', ?, ?, ?)
            """,
            (user_id, email, google_sub, display_name, time.time()),
        )
        created = conn.execute(
            "SELECT id, email, plan, auth_provider, display_name FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        assert created is not None
        return _user_summary(created)


def authenticate_user(email: str, password: str) -> dict[str, Any]:
    """Verify email/password and return user summary."""
    init_accounts_db()
    cleaned_email = email.strip().lower()
    with _db_conn() as conn:
        row = conn.execute(
            "SELECT id, email, password_hash, plan, auth_provider, display_name FROM users WHERE email = ?",
            (cleaned_email,),
        ).fetchone()

    if row is None or not _verify_password(password, row["password_hash"]):
        raise ValidationError("Invalid email or password.", status_code=401, code="invalid_credentials")

    return _user_summary(row)


def get_user_by_id(user_id: str) -> dict[str, Any] | None:
    """Return user record by ID, or ``None`` if not found."""
    init_accounts_db()
    with _db_conn() as conn:
        row = conn.execute(
            "SELECT id, email, plan, auth_provider, display_name, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None:
        return None
    return _user_summary(row)


def update_user_plan(user_id: str, plan: str) -> dict[str, Any]:
    """Switch a user's subscription plan between ``free`` and ``pro``."""
    init_accounts_db()
    target = plan.strip().lower()
    if target not in _VALID_PLANS:
        raise ValidationError("Invalid plan. Choose 'free' or 'pro'.", status_code=422, code="invalid_plan")
    with _db_conn() as conn:
        conn.execute("UPDATE users SET plan = ? WHERE id = ?", (target, user_id))
    user = get_user_by_id(user_id)
    if user is None:
        raise ValidationError("User not found.", status_code=404, code="user_not_found")
    return user


def create_api_key(user_id: str, name: str) -> dict[str, Any]:
    """Generate a new API key for a user, returning the plaintext secret once."""
    user = get_user_by_id(user_id)
    if user is None:
        raise ValidationError("User not found.", status_code=404, code="user_not_found")

    cleaned_name = name.strip() or "Default Key"
    if len(cleaned_name) > 80:
        cleaned_name = cleaned_name[:80]

    max_keys = get_plan_limits(user["plan"])["max_api_keys"]
    with _db_conn() as conn:
        active_count = conn.execute(
            "SELECT COUNT(*) FROM api_keys WHERE user_id = ? AND revoked = 0",
            (user_id,),
        ).fetchone()[0]
        if active_count >= max_keys:
            raise ValidationError(
                f"Active API key limit ({max_keys}) reached for the {user['plan']} plan.",
                status_code=403,
                code="api_key_limit_reached",
            )

        raw_key = f"pk_live_{secrets.token_hex(24)}"
        key_hash = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        key_id = str(uuid.uuid4())
        now = time.time()
        conn.execute(
            """
            INSERT INTO api_keys (id, user_id, name, key_prefix, key_hash, created_at, revoked)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            (key_id, user_id, cleaned_name, raw_key[:15], key_hash, now),
        )

    return {
        "id": key_id,
        "name": cleaned_name,
        "key_prefix": raw_key[:15],
        "api_key": raw_key,
        "created_at": now,
    }


def list_api_keys(user_id: str) -> list[dict[str, Any]]:
    """List non-secret metadata for all API keys owned by ``user_id``."""
    init_accounts_db()
    with _db_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, key_prefix, created_at, revoked FROM api_keys WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "key_prefix": r["key_prefix"],
            "created_at": r["created_at"],
            "revoked": bool(r["revoked"]),
        }
        for r in rows
    ]


def revoke_api_key(user_id: str, key_id: str) -> None:
    """Revoke an API key belonging to ``user_id``."""
    init_accounts_db()
    with _db_conn() as conn:
        cur = conn.execute(
            "UPDATE api_keys SET revoked = 1 WHERE id = ? AND user_id = ?",
            (key_id, user_id),
        )
        if cur.rowcount == 0:
            raise ValidationError("API key not found.", status_code=404, code="api_key_not_found")


def authenticate_api_key(raw_key: str) -> dict[str, Any] | None:
    """Look up a user from an active ``X-API-Key`` value."""
    init_accounts_db()
    key_hash = hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()
    with _db_conn() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.email, u.plan, u.auth_provider, u.display_name
            FROM api_keys k
            JOIN users u ON u.id = k.user_id
            WHERE k.key_hash = ? AND k.revoked = 0
            """,
            (key_hash,),
        ).fetchone()
    if row is None:
        return None
    return _user_summary(row)


def resolve_optional_user(auth_header: str | None, api_key_header: str | None) -> dict[str, Any] | None:
    """Resolve authenticated user from Bearer token or ``X-API-Key``, or ``None``."""
    if api_key_header and api_key_header.strip():
        return authenticate_api_key(api_key_header)
    if auth_header and auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        user_id = verify_access_token(token)
        if user_id:
            return get_user_by_id(user_id)
    return None


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def get_usage_status(subject: str, plan: str) -> dict[str, Any]:
    """Return today's standard and AI run counts alongside plan limits."""
    init_accounts_db()
    day = _today_utc()
    limits = get_plan_limits(plan)
    with _db_conn() as conn:
        row = conn.execute(
            "SELECT standard_runs, ai_runs FROM usage_daily WHERE subject = ? AND day = ?",
            (subject, day),
        ).fetchone()
    std_used = int(row["standard_runs"]) if row else 0
    ai_used = int(row["ai_runs"]) if row else 0
    return {
        "day": day,
        "plan": plan if plan in _VALID_PLANS else "free",
        "standard_used": std_used,
        "standard_limit": limits["daily_standard_limit"],
        "ai_used": ai_used,
        "ai_limit": limits["daily_ai_limit"],
    }


def consume_usage_quota(
    subject: str,
    plan: str,
    *,
    standard_runs: int = 0,
    ai_runs: int = 0,
) -> dict[str, Any]:
    """Atomically check and increment daily run quotas for ``subject``."""
    init_accounts_db()
    day = _today_utc()
    limits = get_plan_limits(plan)
    std_limit = int(limits["daily_standard_limit"])
    ai_limit = int(limits["daily_ai_limit"])

    with _db_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "INSERT OR IGNORE INTO usage_daily (subject, day, standard_runs, ai_runs) VALUES (?, ?, 0, 0)",
            (subject, day),
        )
        row = conn.execute(
            "SELECT standard_runs, ai_runs FROM usage_daily WHERE subject = ? AND day = ?",
            (subject, day),
        ).fetchone()
        cur_std = int(row["standard_runs"]) if row else 0
        cur_ai = int(row["ai_runs"]) if row else 0

        if standard_runs > 0 and (cur_std + standard_runs) > std_limit:
            raise ValidationError(
                f"Daily standard tool limit ({std_limit}/day) reached. Upgrade to Pro for {get_plan_limits('pro')['daily_standard_limit']} runs/day.",
                status_code=402,
                code="quota_exceeded",
            )
        if ai_runs > 0 and (cur_ai + ai_runs) > ai_limit:
            raise ValidationError(
                f"Daily AI tool limit ({ai_limit}/day) reached. Upgrade to Pro for {get_plan_limits('pro')['daily_ai_limit']} AI runs/day.",
                status_code=402,
                code="ai_quota_exceeded",
            )

        conn.execute(
            """
            UPDATE usage_daily
            SET standard_runs = standard_runs + ?, ai_runs = ai_runs + ?
            WHERE subject = ? AND day = ?
            """,
            (standard_runs, ai_runs, subject, day),
        )

    return {
        "day": day,
        "standard_used": cur_std + standard_runs,
        "standard_limit": std_limit,
        "ai_used": cur_ai + ai_runs,
        "ai_limit": ai_limit,
    }
