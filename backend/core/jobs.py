"""Celery job queue, Redis job status store, and periodic auto-delete task."""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import redis
from celery import Celery

from core.registry import discover_tools, get_tool
from core.storage import (
    cleanup_expired_files,
    get_jobs_root,
    get_retention_minutes,
    safe_resolve,
    sanitize_filename,
    validate_uuid,
)
from core.validate import ValidationError

logger = logging.getLogger("pdfkit.jobs")

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", REDIS_URL)


def _is_eager_mode() -> bool:
    """Return whether Celery is configured to execute tasks synchronously in-process."""
    return os.getenv("CELERY_TASK_ALWAYS_EAGER", "false").strip().lower() in {"1", "true", "yes"}


celery_app = Celery(
    "pdfkit",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_always_eager=_is_eager_mode(),
    task_eager_propagates=False,
    beat_schedule={
        "cleanup-expired-files-every-5m": {
            "task": "pdfkit.cleanup_expired_files",
            "schedule": 300.0,
        }
    },
)

_MEMORY_JOB_LOCK = threading.Lock()
_MEMORY_JOBS: dict[str, dict[str, Any]] = {}
_REDIS_CLIENT: redis.Redis | None = None


def _get_redis_client() -> redis.Redis | None:
    """Return a Redis client if reachable, or ``None`` in eager test fallback mode."""
    global _REDIS_CLIENT
    if _is_eager_mode():
        return None
    if _REDIS_CLIENT is None:
        _REDIS_CLIENT = redis.Redis.from_url(REDIS_URL, decode_responses=True)
    return _REDIS_CLIENT


def _job_redis_key(job_id: str) -> str:
    return f"pdfkit:job:{job_id}"


def save_job_state(state: dict[str, Any]) -> None:
    """Persist job state to Redis (or in-memory store when running in eager mode)."""
    job_id = state["job_id"]
    ttl_seconds = (get_retention_minutes() * 60) + 300
    client = _get_redis_client()
    if client is not None:
        try:
            client.setex(_job_redis_key(job_id), ttl_seconds, json.dumps(state))
            return
        except redis.RedisError:
            if not _is_eager_mode():
                raise
    with _MEMORY_JOB_LOCK:
        _MEMORY_JOBS[job_id] = dict(state)


def get_job_state(job_id: str) -> dict[str, Any] | None:
    """Fetch job state by UUID, or ``None`` if expired or missing."""
    try:
        validated_id = validate_uuid(job_id)
    except ValueError:
        return None

    client = _get_redis_client()
    if client is not None:
        try:
            raw = client.get(_job_redis_key(validated_id))
            if raw is None:
                return None
            return json.loads(raw)
        except redis.RedisError:
            if not _is_eager_mode():
                raise

    with _MEMORY_JOB_LOCK:
        item = _MEMORY_JOBS.get(validated_id)
        if not item:
            return None
        if item.get("expires_at", float("inf")) < time.time():
            _MEMORY_JOBS.pop(validated_id, None)
            return None
        return dict(item)


def update_job_state(job_id: str, **fields: Any) -> dict[str, Any] | None:
    """Update specific fields of an existing job state."""
    current = get_job_state(job_id)
    if current is None:
        return None
    current.update(fields)
    current["updated_at"] = time.time()
    save_job_state(current)
    return current


def create_initial_job(job_id: str, slug: str) -> dict[str, Any]:
    """Create and persist the initial ``queued`` job record."""
    now = time.time()
    retention_seconds = get_retention_minutes() * 60
    state = {
        "job_id": job_id,
        "slug": slug,
        "status": "queued",
        "progress": 0,
        "message": "Queued for processing",
        "output_filename": None,
        "output_path": None,
        "media_type": None,
        "error": None,
        "created_at": now,
        "updated_at": now,
        "expires_at": now + retention_seconds,
    }
    save_job_state(state)
    return state


@celery_app.task(name="pdfkit.run_tool_job")
def run_tool_job_task(
    job_id: str,
    slug: str,
    input_paths: list[str],
    options: dict[str, Any],
) -> dict[str, Any]:
    """Execute a registered PDFKit tool asynchronously inside a Celery worker."""
    try:
        discover_tools()
        registered = get_tool(slug)
        if registered is None:
            update_job_state(job_id, status="failed", progress=100, error=f"Unknown tool: {slug}")
            return {"status": "failed"}

        jobs_root = get_jobs_root()
        job_root = safe_resolve(jobs_root, jobs_root / validate_uuid(job_id))
        input_dir = safe_resolve(job_root, job_root / "input")
        output_dir = safe_resolve(job_root, job_root / "output")
        output_dir.mkdir(parents=True, exist_ok=True)

        resolved_inputs = [safe_resolve(input_dir, Path(p)) for p in input_paths]

        def progress_cb(percent: int, message: str) -> None:
            clamped = max(0, min(99, int(percent)))
            update_job_state(job_id, status="processing", progress=clamped, message=message)

        update_job_state(job_id, status="processing", progress=5, message="Starting tool")

        result = registered.handler(resolved_inputs, output_dir, options, progress_cb)
        resolved_output = safe_resolve(output_dir, result.output_path)
        if not resolved_output.exists() or not resolved_output.is_file():
            raise RuntimeError("Tool completed without producing an output file.")

        safe_out_name = sanitize_filename(result.filename, fallback="output.pdf")
        update_job_state(
            job_id,
            status="completed",
            progress=100,
            message="Completed",
            output_filename=safe_out_name,
            output_path=str(resolved_output),
            media_type=result.media_type,
            error=None,
        )
        logger.info("Job completed", extra={"job_id": job_id, "slug": slug})
        return {"status": "completed", "job_id": job_id}
    except ValidationError as exc:
        logger.warning(
            "Job validation error",
            extra={"job_id": job_id, "slug": slug, "error": exc.message},
        )
        update_job_state(
            job_id,
            status="failed",
            progress=100,
            message="Failed",
            error=exc.message,
        )
        return {"status": "failed", "job_id": job_id}
    except Exception as exc:
        logger.exception("Job execution failed", extra={"job_id": job_id, "slug": slug})
        safe_msg = str(exc) if isinstance(exc, ValueError) else "Processing failed for this file."
        update_job_state(
            job_id,
            status="failed",
            progress=100,
            message="Failed",
            error=safe_msg,
        )
        return {"status": "failed", "job_id": job_id}


def enqueue_tool_job(
    job_id: str,
    slug: str,
    input_paths: list[Path],
    options: dict[str, Any],
) -> dict[str, Any]:
    """Create job state and enqueue execution on Celery (or run eagerly in tests)."""
    create_initial_job(job_id, slug)
    str_paths = [str(p) for p in input_paths]
    if _is_eager_mode():
        run_tool_job_task.apply(args=[job_id, slug, str_paths, options])
    else:
        run_tool_job_task.delay(job_id, slug, str_paths, options)
    state = get_job_state(job_id)
    return state or create_initial_job(job_id, slug)


@celery_app.task(name="pdfkit.run_batch_job")
def run_batch_job_task(
    job_id: str,
    steps: list[dict[str, Any]],
    input_paths: list[str],
) -> dict[str, Any]:
    """Execute a multi-step tool pipeline sequentially in a Celery worker."""
    try:
        discover_tools()
        jobs_root = get_jobs_root()
        job_root = safe_resolve(jobs_root, jobs_root / validate_uuid(job_id))
        input_dir = safe_resolve(job_root, job_root / "input")
        output_dir = safe_resolve(job_root, job_root / "output")
        output_dir.mkdir(parents=True, exist_ok=True)

        current_inputs = [safe_resolve(input_dir, Path(p)) for p in input_paths]
        total_steps = len(steps)
        last_result = None

        for step_idx, step in enumerate(steps, start=1):
            slug = str(step["slug"])
            step_options = dict(step.get("options") or {})
            registered = get_tool(slug)
            if registered is None:
                raise ValidationError(f"Unknown tool '{slug}' in batch.", status_code=404, code="tool_not_found")

            step_dir = safe_resolve(job_root, job_root / f"step_{step_idx}")
            step_dir.mkdir(parents=True, exist_ok=True)
            base_pct = int(((step_idx - 1) / max(1, total_steps)) * 90)
            update_job_state(
                job_id,
                status="processing",
                progress=max(5, base_pct),
                message=f"Running step {step_idx}/{total_steps}: {registered.metadata.title}",
            )

            def step_progress(pct: int, msg: str, _base=base_pct) -> None:
                span = int(90 / max(1, total_steps))
                overall = min(98, _base + int((pct / 100.0) * span))
                update_job_state(job_id, status="processing", progress=overall, message=msg)

            result = registered.handler(current_inputs, step_dir, step_options, step_progress)
            resolved_step_out = safe_resolve(step_dir, result.output_path)
            if not resolved_step_out.exists():
                raise RuntimeError(f"Batch step '{slug}' produced no output.")
            current_inputs = [resolved_step_out]
            last_result = result

        assert last_result is not None
        final_name = sanitize_filename(last_result.filename, fallback="batch_output.pdf")
        final_out = safe_resolve(output_dir, output_dir / final_name)
        current_inputs[0].replace(final_out)

        update_job_state(
            job_id,
            status="completed",
            progress=100,
            message="Batch workflow completed",
            output_filename=final_name,
            output_path=str(final_out),
            media_type=last_result.media_type,
            error=None,
        )
        return {"status": "completed", "job_id": job_id}
    except ValidationError as exc:
        update_job_state(job_id, status="failed", progress=100, message="Failed", error=exc.message)
        return {"status": "failed", "job_id": job_id}
    except Exception as exc:
        logger.exception("Batch job failed", extra={"job_id": job_id})
        safe_msg = str(exc) if isinstance(exc, ValueError) else "Batch workflow processing failed."
        update_job_state(job_id, status="failed", progress=100, message="Failed", error=safe_msg)
        return {"status": "failed", "job_id": job_id}


def enqueue_batch_job(
    job_id: str,
    steps: list[dict[str, Any]],
    input_paths: list[Path],
) -> dict[str, Any]:
    """Create batch job state and enqueue execution on Celery."""
    create_initial_job(job_id, "batch")
    str_paths = [str(p) for p in input_paths]
    if _is_eager_mode():
        run_batch_job_task.apply(args=[job_id, steps, str_paths])
    else:
        run_batch_job_task.delay(job_id, steps, str_paths)
    state = get_job_state(job_id)
    return state or create_initial_job(job_id, "batch")


@celery_app.task(name="pdfkit.cleanup_expired_files")
def cleanup_expired_files_task() -> int:
    """Periodic Celery task removing expired uploads and outputs."""
    return cleanup_expired_files()
