"""Ask questions about a PDF and receive cited answers using an OpenAI-compatible LLM."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError
from tools.ai._llm import call_openai_chat, extract_pdf_text_pages, render_text_to_pdf
from tools.organize._pages import parse_page_selection


@tool(
    slug="chat-with-pdf",
    title="Chat with PDF (AI)",
    category="ai",
    accepts=["pdf"],
    multiple=False,
    options=[
        {
            "name": "question",
            "label": "Your Question",
            "type": "text",
            "default": "",
            "required": True,
            "placeholder": "Ask anything about this document...",
        },
        {
            "name": "pages",
            "label": "Pages to Search",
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
                {"value": "markdown", "label": "Markdown (.md)"},
                {"value": "pdf", "label": "PDF (.pdf)"},
            ],
        },
    ],
    description="Ask questions about a PDF and get answers grounded with page citations.",
)
def chat_with_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Answer a user's question grounded in extracted PDF page text."""
    question = str(options.get("question") or "").strip()
    if not question:
        raise ValidationError("Question is required.", status_code=422, code="empty_question")

    pages_spec = str(options.get("pages") or "all")
    output_format = str(options.get("output_format") or "markdown")

    with fitz.open(str(input_paths[0])) as doc:
        selected = parse_page_selection(pages_spec, len(doc))

    progress_cb(25, "Reading PDF pages")
    pages = extract_pdf_text_pages(input_paths[0], selected)
    context = "\n\n".join(f"[Page {p}]\n{txt}" for p, txt in pages)

    system_prompt = (
        "Answer the user's question using ONLY the provided PDF excerpts. "
        "Cite page numbers like [Page 2] when referencing facts. "
        "If the document does not contain the answer, state that clearly."
    )
    user_prompt = f"Question: {question}\n\nDocument Excerpts:\n{context}"

    progress_cb(60, "Querying AI model")
    answer = call_openai_chat(system_prompt, user_prompt)
    formatted = f"## Question\n{question}\n\n## Answer\n{answer}\n"

    if output_format == "pdf":
        output_path = output_dir / "answer.pdf"
        render_text_to_pdf("Chat with PDF", formatted, output_path)
        return ToolResult(output_path=output_path, filename="answer.pdf", media_type="application/pdf")

    output_path = output_dir / "answer.md"
    output_path.write_text(formatted, encoding="utf-8")
    return ToolResult(
        output_path=output_path,
        filename="answer.md",
        media_type="text/markdown; charset=utf-8",
    )
