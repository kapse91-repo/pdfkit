"""PDFKit FastAPI application entrypoint."""

import base64
import json
import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

import fitz

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from core.accounts import (
    authenticate_google_user,
    authenticate_user,
    consume_usage_quota,
    create_access_token,
    create_api_key,
    get_auth_config,
    get_usage_status,
    init_accounts_db,
    list_api_keys,
    register_user,
    resolve_optional_user,
    revoke_api_key,
    update_user_plan,
)
from core.billing import (
    create_razorpay_order,
    create_stripe_checkout_session,
    get_billing_config,
    handle_razorpay_webhook,
    handle_stripe_webhook,
    is_demo_plan_switch_allowed,
    verify_razorpay_payment,
)
from core.cloud_import import import_cloud_file
from core.jobs import enqueue_batch_job, enqueue_tool_job, get_job_state
from core.registry import discover_tools, get_tool, list_tools_schema
from core.storage import (
    cleanup_expired_files,
    create_job_workspace,
    delete_job_workspace,
    get_jobs_root,
    safe_resolve,
    sanitize_filename,
    validate_uuid,
)
from core.validate import ValidationError, stream_and_validate_uploads, validate_tool_options


class _JsonLogFormatter(logging.Formatter):
    """Structured JSON formatter for application logs."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("job_id", "slug", "module", "deleted_count", "retention_minutes", "error"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def _configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_JsonLogFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())


_configure_logging()
logger = logging.getLogger("pdfkit.api")

RATE_LIMIT_DEFAULT = os.getenv("PDFKIT_RATE_LIMIT_DEFAULT", "60/minute")
RATE_LIMIT_RUN = os.getenv("PDFKIT_RATE_LIMIT_RUN", "20/minute")

limiter = Limiter(key_func=get_remote_address, default_limits=[RATE_LIMIT_DEFAULT])


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Discover registered tool modules, init accounts DB, and purge expired files."""
    count = discover_tools()
    init_accounts_db()
    cleanup_expired_files()
    logger.info("PDFKit API started with %d registered tools", count)
    yield


app = FastAPI(
    title="PDFKit API",
    version="0.1.0",
    description="Modular PDF & document toolkit API",
    lifespan=lifespan,
)
app.state.limiter = limiter

_raw_cors = os.getenv("PDFKIT_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
_cors_origins = [origin.strip() for origin in _raw_cors.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


def _json_error(
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or {},
            }
        },
    )


@app.exception_handler(ValidationError)
async def validation_error_handler(_: Request, exc: ValidationError) -> JSONResponse:
    return _json_error(exc.status_code, exc.code, exc.message, exc.details)


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(_: Request, exc: RateLimitExceeded) -> JSONResponse:
    return _json_error(429, "rate_limit_exceeded", f"Rate limit exceeded: {exc.detail}")


@app.exception_handler(RequestValidationError)
async def request_validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return _json_error(
        422,
        "request_validation_error",
        "Invalid request parameters.",
        {"errors": exc.errors()},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
    return _json_error(exc.status_code, "http_error", str(exc.detail))


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server error: %s", exc)
    return _json_error(500, "internal_server_error", "An unexpected server error occurred.")


@app.get("/api/health")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def health_check(request: Request) -> dict[str, Any]:
    """Return service health and number of loaded tools."""
    discover_tools()
    return {"status": "ok", "tools_count": len(list_tools_schema())}


@app.get("/api/tools")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_tools(request: Request) -> dict[str, Any]:
    """Return all registered tools and their dynamic option schemas."""
    discover_tools()
    return {"tools": list_tools_schema()}


_AI_COST_SLUGS = {
    "summarize",
    "chat-with-pdf",
    "translate",
    "table-extract",
    "invoice-extract",
}


def _resolve_subject_and_plan(request: Request) -> tuple[str, str, dict[str, Any] | None]:
    user = resolve_optional_user(
        request.headers.get("authorization"),
        request.headers.get("x-api-key"),
    )
    if user is not None:
        return f"user:{user['id']}", user["plan"], user
    remote_ip = get_remote_address(request) or "unknown"
    return f"ip:{remote_ip}", "free", None


def _check_quota_pre(subject: str, plan: str, *, standard_runs: int = 0, ai_runs: int = 0) -> None:
    status = get_usage_status(subject, plan)
    if standard_runs > 0 and (status["standard_used"] + standard_runs) > status["standard_limit"]:
        raise ValidationError(
            f"Daily standard tool limit ({status['standard_limit']}/day) reached. Upgrade to Pro to continue.",
            status_code=402,
            code="quota_exceeded",
        )
    if ai_runs > 0 and (status["ai_used"] + ai_runs) > status["ai_limit"]:
        raise ValidationError(
            f"Daily AI tool limit ({status['ai_limit']}/day) reached. Upgrade to Pro to continue.",
            status_code=402,
            code="ai_quota_exceeded",
        )


def _render_pdf_thumbnails(pdf_path: Path, max_pages: int = 24) -> dict[str, Any]:
    """Render lightweight JPEG page thumbnails for UI preview and page selection."""
    capped = max(1, min(max_pages, 24))
    try:
        doc = fitz.open(str(pdf_path))
    except Exception as exc:
        raise ValidationError(
            "Unable to open PDF for page preview.",
            status_code=422,
            code="preview_failed",
        ) from exc

    try:
        if doc.needs_pass:
            raise ValidationError(
                "Password-protected PDFs cannot be previewed until unlocked.",
                status_code=422,
                code="preview_encrypted",
            )
        total_pages = len(doc)
        pages_out: list[dict[str, Any]] = []
        for idx in range(min(total_pages, capped)):
            page = doc[idx]
            zoom = min(0.45, 180.0 / max(1.0, float(page.rect.width)))
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            b64 = base64.b64encode(pix.tobytes("jpeg", jpg_quality=70)).decode("ascii")
            pages_out.append(
                {
                    "page": idx + 1,
                    "width": round(float(page.rect.width)),
                    "height": round(float(page.rect.height)),
                    "thumbnail": f"data:image/jpeg;base64,{b64}",
                }
            )
        return {
            "total_pages": total_pages,
            "rendered_pages": len(pages_out),
            "pages": pages_out,
        }
    finally:
        doc.close()


@app.post("/api/preview/pages")
@limiter.limit(RATE_LIMIT_RUN)
async def preview_pdf_pages(
    request: Request,
    files: list[UploadFile] = File(...),
    max_pages: int = Form(default=24),
) -> dict[str, Any]:
    """Return lightweight page thumbnails for a validated single PDF upload."""
    workspace = create_job_workspace()
    try:
        validated_files = await stream_and_validate_uploads(
            files=files,
            input_dir=workspace.input_dir,
            accepts=["pdf"],
            multiple=False,
        )
        return _render_pdf_thumbnails(validated_files[0].path, max_pages=max_pages)
    finally:
        delete_job_workspace(workspace.job_id)


@app.post("/api/run/{slug}", status_code=202)
@limiter.limit(RATE_LIMIT_RUN)
async def run_tool(
    request: Request,
    slug: str,
    files: list[UploadFile] = File(...),
    options: str | None = Form(default=None),
) -> dict[str, Any]:
    """Validate streamed uploads and options, enforce quota, and enqueue a job."""
    discover_tools()
    registered = get_tool(slug)
    if registered is None:
        raise ValidationError(f"Tool '{slug}' was not found.", status_code=404, code="tool_not_found")

    is_ai = registered.metadata.slug in _AI_COST_SLUGS
    subject, plan, _ = _resolve_subject_and_plan(request)
    _check_quota_pre(subject, plan, standard_runs=0 if is_ai else 1, ai_runs=1 if is_ai else 0)

    validated_options = validate_tool_options(options, registered.metadata.options)
    workspace = create_job_workspace()

    try:
        validated_files = await stream_and_validate_uploads(
            files=files,
            input_dir=workspace.input_dir,
            accepts=registered.metadata.accepts,
            multiple=registered.metadata.multiple,
        )
        consume_usage_quota(subject, plan, standard_runs=0 if is_ai else 1, ai_runs=1 if is_ai else 0)
    except Exception:
        delete_job_workspace(workspace.job_id)
        raise

    state = enqueue_tool_job(
        job_id=workspace.job_id,
        slug=registered.metadata.slug,
        input_paths=[item.path for item in validated_files],
        options=validated_options,
    )
    return {
        "job_id": state["job_id"],
        "slug": state["slug"],
        "status": state["status"],
        "progress": state["progress"],
        "message": state["message"],
    }


@app.get("/api/jobs/{job_id}")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_job_status(request: Request, job_id: str) -> dict[str, Any]:
    """Return current status and progress for a job UUID."""
    try:
        validated_id = validate_uuid(job_id)
    except ValueError as exc:
        raise ValidationError("Invalid job ID format.", status_code=400, code="invalid_job_id") from exc

    state = get_job_state(validated_id)
    if state is None:
        raise ValidationError("Job not found or expired.", status_code=404, code="job_not_found")

    return {
        "job_id": state["job_id"],
        "slug": state["slug"],
        "status": state["status"],
        "progress": state["progress"],
        "message": state["message"],
        "output_filename": state.get("output_filename"),
        "error": state.get("error"),
    }


@app.get("/api/download/{job_id}")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def download_job_result(request: Request, job_id: str) -> FileResponse:
    """Stream the completed output file for a finished job."""
    try:
        validated_id = validate_uuid(job_id)
    except ValueError as exc:
        raise ValidationError("Invalid job ID format.", status_code=400, code="invalid_job_id") from exc

    state = get_job_state(validated_id)
    if state is None:
        raise ValidationError("Job not found or expired.", status_code=404, code="job_not_found")

    if state["status"] != "completed" or not state.get("output_path"):
        raise ValidationError(
            "Output file is not ready for download.",
            status_code=409,
            code="job_not_completed",
        )

    jobs_root = get_jobs_root()
    output_dir = safe_resolve(jobs_root, jobs_root / validated_id / "output")
    output_path = safe_resolve(output_dir, Path(state["output_path"]))
    if not output_path.exists() or not output_path.is_file():
        raise ValidationError("Output file has expired or is missing.", status_code=404, code="file_missing")

    safe_name = sanitize_filename(state.get("output_filename"), fallback="result.pdf")
    return FileResponse(
        path=str(output_path),
        filename=safe_name,
        media_type=state.get("media_type") or "application/octet-stream",
    )


class _AuthBody(BaseModel):
    email: str
    password: str


class _PlanBody(BaseModel):
    plan: str


class _KeyCreateBody(BaseModel):
    name: str = "My API Key"


class _CloudImportBody(BaseModel):
    slug: str
    url: str
    options: dict[str, Any] = {}


def _require_user(request: Request) -> dict[str, Any]:
    user = resolve_optional_user(
        request.headers.get("authorization"),
        request.headers.get("x-api-key"),
    )
    if user is None:
        raise ValidationError("Authentication required.", status_code=401, code="unauthorized")
    return user


class _GoogleAuthBody(BaseModel):
    id_token: str


@app.get("/api/auth/config")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def auth_config(request: Request) -> dict[str, Any]:
    """Return available sign-in providers and registration settings."""
    return get_auth_config()


@app.post("/api/auth/google")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def auth_google(request: Request, body: _GoogleAuthBody) -> dict[str, Any]:
    """Verify a Google Sign-In ID token and issue a PDFKit session token."""
    user = authenticate_google_user(body.id_token)
    token = create_access_token(user["id"])
    return {"user": user, "access_token": token}


@app.post("/api/auth/register", status_code=201)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def auth_register(request: Request, body: _AuthBody) -> dict[str, Any]:
    """Register a new user account and issue a session token."""
    user = register_user(body.email, body.password)
    token = create_access_token(user["id"])
    return {"user": user, "access_token": token}


@app.post("/api/auth/login")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def auth_login(request: Request, body: _AuthBody) -> dict[str, Any]:
    """Authenticate an existing user and issue a session token."""
    user = authenticate_user(body.email, body.password)
    token = create_access_token(user["id"])
    return {"user": user, "access_token": token}


@app.get("/api/auth/me")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def auth_me(request: Request) -> dict[str, Any]:
    """Return the authenticated user's profile, plan limits, and today's usage."""
    user = _require_user(request)
    usage = get_usage_status(f"user:{user['id']}", user["plan"])
    return {"user": user, "usage": usage}


@app.post("/api/auth/plan")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def auth_update_plan(request: Request, body: _PlanBody) -> dict[str, Any]:
    """Downgrade to Free, or switch to Pro when demo switching is explicitly enabled."""
    user = _require_user(request)
    target = body.plan.strip().lower()
    if target == "pro" and not is_demo_plan_switch_allowed():
        raise ValidationError(
            "Direct Pro switching is disabled. Complete payment via Razorpay or Stripe.",
            status_code=402,
            code="payment_required",
        )
    updated = update_user_plan(user["id"], target)
    return {"user": updated}


class _RazorpayVerifyBody(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class _StripeCheckoutBody(BaseModel):
    success_url: str
    cancel_url: str


@app.get("/api/billing/status")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def billing_status(request: Request) -> dict[str, Any]:
    """Return payment gateway config and current caller's daily usage quota."""
    subject, plan, _ = _resolve_subject_and_plan(request)
    return {
        "billing": get_billing_config(),
        "usage": get_usage_status(subject, plan),
    }


@app.post("/api/billing/razorpay/order")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def billing_razorpay_order(request: Request) -> dict[str, Any]:
    """Create a Razorpay order for the authenticated user to upgrade to Pro."""
    user = _require_user(request)
    return create_razorpay_order(user)


@app.post("/api/billing/razorpay/verify")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def billing_razorpay_verify(request: Request, body: _RazorpayVerifyBody) -> dict[str, Any]:
    """Verify Razorpay payment signature and upgrade the user to Pro."""
    user = _require_user(request)
    updated = verify_razorpay_payment(
        user["id"],
        body.razorpay_order_id,
        body.razorpay_payment_id,
        body.razorpay_signature,
    )
    return {"user": updated}


@app.post("/api/billing/razorpay/webhook")
async def billing_razorpay_webhook(request: Request) -> dict[str, Any]:
    """Handle verified Razorpay webhook notifications."""
    raw_body = await request.body()
    return handle_razorpay_webhook(raw_body, request.headers.get("x-razorpay-signature"))


@app.post("/api/billing/stripe/checkout")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def billing_stripe_checkout(request: Request, body: _StripeCheckoutBody) -> dict[str, Any]:
    """Create a Stripe Checkout session for the authenticated user."""
    user = _require_user(request)
    return create_stripe_checkout_session(user, body.success_url, body.cancel_url)


@app.post("/api/billing/stripe/webhook")
async def billing_stripe_webhook(request: Request) -> dict[str, Any]:
    """Handle verified Stripe webhook notifications."""
    raw_body = await request.body()
    return handle_stripe_webhook(raw_body, request.headers.get("stripe-signature"))


@app.get("/api/keys")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def get_api_keys(request: Request) -> dict[str, Any]:
    """List API keys belonging to the authenticated user."""
    user = _require_user(request)
    return {"keys": list_api_keys(user["id"])}


@app.post("/api/keys", status_code=201)
@limiter.limit(RATE_LIMIT_DEFAULT)
async def issue_api_key(request: Request, body: _KeyCreateBody) -> dict[str, Any]:
    """Create a new API key for the authenticated user."""
    user = _require_user(request)
    created = create_api_key(user["id"], body.name)
    return created


@app.delete("/api/keys/{key_id}")
@limiter.limit(RATE_LIMIT_DEFAULT)
async def delete_api_key(request: Request, key_id: str) -> dict[str, Any]:
    """Revoke an API key belonging to the authenticated user."""
    user = _require_user(request)
    revoke_api_key(user["id"], key_id)
    return {"revoked": True}


@app.post("/api/batch", status_code=202)
@limiter.limit(RATE_LIMIT_RUN)
async def run_batch_workflow(
    request: Request,
    files: list[UploadFile] = File(...),
    steps: str = Form(...),
) -> dict[str, Any]:
    """Run a multi-step tool pipeline sequentially on uploaded files."""
    discover_tools()
    subject, plan, user = _resolve_subject_and_plan(request)
    max_steps = user["limits"]["max_batch_steps"] if user else 3

    try:
        raw_steps = json.loads(steps)
    except json.JSONDecodeError as exc:
        raise ValidationError("Batch steps must be valid JSON.", status_code=400, code="invalid_batch_json") from exc

    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValidationError("Provide at least one workflow step.", status_code=422, code="empty_batch_steps")
    if len(raw_steps) > max_steps:
        raise ValidationError(
            f"Batch limit is {max_steps} steps on your current plan.",
            status_code=403,
            code="batch_step_limit",
        )

    validated_steps: list[dict[str, Any]] = []
    first_tool = None
    ai_steps_count = 0
    for idx, item in enumerate(raw_steps, start=1):
        if not isinstance(item, dict) or "slug" not in item:
            raise ValidationError(f"Step {idx} is missing 'slug'.", status_code=422, code="invalid_batch_step")
        registered = get_tool(str(item["slug"]))
        if registered is None:
            raise ValidationError(f"Unknown tool '{item['slug']}' in step {idx}.", status_code=404, code="tool_not_found")
        if idx == 1:
            first_tool = registered
        if registered.metadata.slug in _AI_COST_SLUGS:
            ai_steps_count += 1
        opts = validate_tool_options(json.dumps(item.get("options") or {}), registered.metadata.options)
        validated_steps.append({"slug": registered.metadata.slug, "options": opts})

    std_steps_count = len(validated_steps) - ai_steps_count
    _check_quota_pre(subject, plan, standard_runs=std_steps_count, ai_runs=ai_steps_count)

    assert first_tool is not None
    workspace = create_job_workspace()
    try:
        validated_files = await stream_and_validate_uploads(
            files=files,
            input_dir=workspace.input_dir,
            accepts=first_tool.metadata.accepts,
            multiple=first_tool.metadata.multiple,
        )
        consume_usage_quota(subject, plan, standard_runs=std_steps_count, ai_runs=ai_steps_count)
    except Exception:
        delete_job_workspace(workspace.job_id)
        raise

    state = enqueue_batch_job(
        job_id=workspace.job_id,
        steps=validated_steps,
        input_paths=[item.path for item in validated_files],
    )
    return {
        "job_id": state["job_id"],
        "slug": state["slug"],
        "status": state["status"],
        "progress": state["progress"],
        "message": state["message"],
    }


@app.post("/api/import/cloud", status_code=202)
@limiter.limit(RATE_LIMIT_RUN)
async def import_from_cloud_and_run(request: Request, body: _CloudImportBody) -> dict[str, Any]:
    """Import a file from a Google Drive or Dropbox share link and run a tool job."""
    discover_tools()
    registered = get_tool(body.slug)
    if registered is None:
        raise ValidationError(f"Tool '{body.slug}' was not found.", status_code=404, code="tool_not_found")

    is_ai = registered.metadata.slug in _AI_COST_SLUGS
    subject, plan, _ = _resolve_subject_and_plan(request)
    _check_quota_pre(subject, plan, standard_runs=0 if is_ai else 1, ai_runs=1 if is_ai else 0)

    validated_options = validate_tool_options(json.dumps(body.options or {}), registered.metadata.options)
    workspace = create_job_workspace()
    try:
        imported = import_cloud_file(body.url, workspace.input_dir, registered.metadata.accepts)
        consume_usage_quota(subject, plan, standard_runs=0 if is_ai else 1, ai_runs=1 if is_ai else 0)
    except Exception:
        delete_job_workspace(workspace.job_id)
        raise

    state = enqueue_tool_job(
        job_id=workspace.job_id,
        slug=registered.metadata.slug,
        input_paths=[imported.path],
        options=validated_options,
    )
    return {
        "job_id": state["job_id"],
        "slug": state["slug"],
        "status": state["status"],
        "progress": state["progress"],
        "message": state["message"],
    }
