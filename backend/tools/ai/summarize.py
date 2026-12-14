"""Summarize PDF documents using an OpenAI-compatible LLM."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.registry import ProgressCallback, ToolResult, tool
from tools.ai._llm import call_openai_chat, extract_pdf_text_pages, render_text_to_pdf

_STYLE_INSTRUCTIONS = {
    "bullets": "Provide a clear executive overview followed by concise bullet points.",
    "concise": "Provide a short 1-2 paragraph concise summary.",
    "detailed": "Provide a comprehensive section-by-section summary with key takeaways.",
}


@tool(
    slug="summarize",
    title="Summarize PDF (AI)",
    category="ai",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "style",
            "label": "Summary Style",
            "type": "select",
            "default": "bullets",
            "choices": [
                {"value": "bullets", "label": "Key Bullet Points"},
                {"value": "concise", "label": "Short Summary"},
                {"value": "detailed", "label": "Detailed Summary"},
            ],
        },
        {
            "name": "language",
            "label": "Output Language",
            "type": "select",
            "default": "English",
            "choices": [
                {"value": "English", "label": "English"},
                {"value": "Hindi", "label": "Hindi"},
                {"value": "Same as document", "label": "Same as Document"},
            ],
        },
        {
            "name": "output_format",
            "label": "Output Format",
            "type": "select",
            "default": "markdown",
            "choices": [
                {"value": "markdown", "label": "Markdown (.md)"},
                {"value": "pdf", "label": "PDF (.pdf)"},
            ],
        },
    ],
    description="Generate an AI summary of a PDF via OpenAI-compatible API.",
)
def summarize_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Extract PDF text and summarize it via ``OPENAI_API_KEY``."""
    style = str(options.get("style") or "bullets")
    language = str(options.get("language") or "English")
    output_format = str(options.get("output_format") or "markdown")

    progress_cb(20, "Extracting text from PDF")
    pages = extract_pdf_text_pages(input_paths[0])
    combined = "\n\n".join(f"[Page {p}]\n{txt}" for p, txt in pages)

    system_prompt = (
        "You summarize documents accurately based strictly on the provided text. "
        f"{_STYLE_INSTRUCTIONS.get(style, _STYLE_INSTRUCTIONS['bullets'])} "
        f"Write the response in {language}."
    )
    progress_cb(55, "Generating AI summary")
    summary_text = call_openai_chat(system_prompt, combined)

    if output_format == "pdf":
        output_path = output_dir / "summary.pdf"
        render_text_to_pdf("PDF Summary", summary_text, output_path)
        return ToolResult(output_path=output_path, filename="summary.pdf", media_type="application/pdf")

    output_path = output_dir / "summary.md"
    output_path.write_text(summary_text + "\n", encoding="utf-8")
    return ToolResult(
        output_path=output_path,
        filename="summary.md",
        media_type="text/markdown; charset=utf-8",
    )
