"""Shared OpenAI-compatible client and PDF text extraction helpers for AI tools."""

from __future__ import annotations

import html
import json
import os
import re
from pathlib import Path
from typing import Any

import fitz
import httpx

from core.validate import ValidationError


def _get_ai_timeout() -> float:
    raw = os.getenv("PDFKIT_AI_TIMEOUT_SECONDS", "60")
    try:
        return float(max(10, int(raw)))
    except ValueError:
        return 60.0


def extract_pdf_text_pages(
    pdf_path: Path,
    page_indices: list[int] | None = None,
    *,
    ocr_fallback: bool = True,
    max_chars: int = 36000,
) -> list[tuple[int, str]]:
    """Extract 1-based ``(page_number, text)`` pairs from a PDF with optional Tesseract fallback."""
    results: list[tuple[int, str]] = []
    consumed = 0

    with fitz.open(str(pdf_path)) as doc:
        indices = page_indices if page_indices is not None else list(range(len(doc)))
        for idx in indices:
            if idx < 0 or idx >= len(doc):
                continue
            page = doc[idx]
            text = page.get_text("text").strip()
            if not text and ocr_fallback:
                try:
                    pix = page.get_pixmap(dpi=180, alpha=False)
                    ocr_bytes = pix.pdfocr_tobytes(language="eng+hin")
                    with fitz.open(stream=ocr_bytes, filetype="pdf") as ocr_doc:
                        text = ocr_doc[0].get_text("text").strip()
                except Exception:
                    text = ""

            if not text:
                continue

            remaining = max_chars - consumed
            if remaining <= 0:
                break
            if len(text) > remaining:
                text = text[:remaining] + "\n...[truncated]"
            results.append((idx + 1, text))
            consumed += len(text)

    if not results:
        raise ValidationError(
            "No readable text was found in this PDF.",
            status_code=422,
            code="no_extractable_text",
        )
    return results


def call_openai_chat(
    system_prompt: str,
    user_prompt: str,
    *,
    json_mode: bool = False,
    temperature: float = 0.2,
) -> str:
    """Call an OpenAI-compatible ``/chat/completions`` endpoint using ``OPENAI_API_KEY``."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ValidationError(
            "OPENAI_API_KEY is not configured on the server.",
            status_code=400,
            code="missing_openai_api_key",
        )

    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

    payload: dict[str, Any] = {
        "model": model,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        with httpx.Client(timeout=_get_ai_timeout()) as client:
            response = client.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
    except httpx.TimeoutException as exc:
        raise ValidationError(
            "AI provider request timed out.",
            status_code=504,
            code="ai_timeout",
        ) from exc
    except httpx.HTTPError as exc:
        raise ValidationError(
            "Could not reach the configured AI provider.",
            status_code=502,
            code="ai_network_error",
        ) from exc

    if response.status_code == 401:
        raise ValidationError("AI provider rejected OPENAI_API_KEY (401).", status_code=502, code="ai_auth_error")
    if response.status_code == 429:
        raise ValidationError("AI provider rate limit exceeded (429).", status_code=429, code="ai_rate_limit")
    if response.status_code >= 400:
        raise ValidationError(
            f"AI provider returned HTTP {response.status_code}.",
            status_code=502,
            code="ai_provider_error",
        )

    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ValidationError(
            "Unexpected response format from AI provider.",
            status_code=502,
            code="ai_bad_response",
        ) from exc

    if not isinstance(content, str) or not content.strip():
        raise ValidationError("AI provider returned an empty response.", status_code=502, code="ai_empty_response")
    return content.strip()


def parse_llm_json(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from an LLM response, stripping optional markdown fences."""
    cleaned = raw_text.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValidationError(
            "AI response was not valid JSON.",
            status_code=502,
            code="ai_invalid_json",
        ) from exc
    if not isinstance(parsed, dict):
        raise ValidationError(
            "AI JSON response must be an object.",
            status_code=502,
            code="ai_invalid_json",
        )
    return parsed


def render_text_to_pdf(title: str, body_text: str, output_path: Path) -> None:
    """Render plain/markdown text into a clean multi-page PDF via PyMuPDF Story."""
    paragraphs = [
        f"<p>{html.escape(line)}</p>" if line.strip() else "<br/>"
        for line in body_text.splitlines()
    ]
    doc_html = (
        "<html><body style='font-family:sans-serif;font-size:10.5pt;line-height:1.45;'>"
        f"<h2>{html.escape(title)}</h2>"
        + "".join(paragraphs)
        + "</body></html>"
    )
    mediabox = fitz.paper_rect("a4")
    where = mediabox + (36, 36, -36, -36)
    story = fitz.Story(html=doc_html)
    writer = fitz.DocumentWriter(str(output_path))
    try:
        more = True
        pages = 0
        while more and pages < 200:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev, None)
            writer.end_page()
            pages += 1
    finally:
        writer.close()
