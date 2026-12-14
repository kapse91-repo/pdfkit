"""Translate PDF text into another language using an OpenAI-compatible LLM."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from tools.ai._llm import call_openai_chat, extract_pdf_text_pages, render_text_to_pdf
from tools.organize._pages import parse_page_selection


@tool(
    slug="translate",
    title="Translate PDF (AI)",
    category="ai",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "target_language",
            "label": "Target Language",
            "type": "select",
            "default": "Hindi",
            "choices": [
                {"value": "Hindi", "label": "Hindi"},
                {"value": "English", "label": "English"},
                {"value": "Marathi", "label": "Marathi"},
                {"value": "Tamil", "label": "Tamil"},
                {"value": "Spanish", "label": "Spanish"},
                {"value": "French", "label": "French"},
                {"value": "German", "label": "German"},
                {"value": "Arabic", "label": "Arabic"},
            ],
        },
        {
            "name": "pages",
            "label": "Pages to Translate",
            "type": "text",
            "default": "all",
            "placeholder": "all or 1-5",
        },
        {
            "name": "output_format",
            "label": "Output Format",
            "type": "select",
            "default": "markdown",
            "choices": [
                {"value": "markdown", "label": "Markdown (.md, Best Unicode)"},
                {"value": "pdf", "label": "PDF (.pdf)"},
            ],
        },
    ],
    description="Translate PDF pages into Hindi, English, and other languages via AI.",
)
def translate_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Translate extracted PDF pages via ``OPENAI_API_KEY``."""
    target_lang = str(options.get("target_language") or "Hindi")
    pages_spec = str(options.get("pages") or "all")
    output_format = str(options.get("output_format") or "markdown")

    with fitz.open(str(input_paths[0])) as doc:
        selected = parse_page_selection(pages_spec, len(doc))

    progress_cb(20, "Extracting source PDF text")
    pages = extract_pdf_text_pages(input_paths[0], selected)

    translated_sections: list[str] = []
    system_prompt = (
        f"You are a professional translator. Translate the user's text faithfully into {target_lang}. "
        "Preserve structure, headings, numbers, and bullet points without adding commentary."
    )

    total = len(pages)
    for idx, (page_num, page_text) in enumerate(pages, start=1):
        translated = call_openai_chat(system_prompt, page_text, temperature=0.1)
        translated_sections.append(f"## Page {page_num}\n\n{translated}")
        progress_cb(20 + int((idx / max(1, total)) * 70), f"Translated page {idx} of {total}")

    full_output = "\n\n---\n\n".join(translated_sections) + "\n"
    if output_format == "pdf":
        output_path = output_dir / "translated.pdf"
        render_text_to_pdf(f"Translated ({target_lang})", full_output, output_path)
        return ToolResult(output_path=output_path, filename="translated.pdf", media_type="application/pdf")

    output_path = output_dir / "translated.md"
    output_path.write_text(full_output, encoding="utf-8")
    return ToolResult(
        output_path=output_path,
        filename="translated.md",
        media_type="text/markdown; charset=utf-8",
    )
