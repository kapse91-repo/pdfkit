"""Convert EPUB eBooks into PDF documents."""

from __future__ import annotations

import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import fitz

from core.registry import ProgressCallback, ToolResult, tool
from core.validate import ValidationError

_BODY_RE = re.compile(r"<\s*body\b[^>]*>(.*?)<\s*/\s*body\s*>", re.IGNORECASE | re.DOTALL)
_SCRIPT_RE = re.compile(r"<\s*script\b[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL)
_EXT_ATTR_RE = re.compile(
    r"""(src|href)\s*=\s*(["'])\s*(?:file:|javascript:|https?:|//)[^"']*\2""",
    re.IGNORECASE,
)


def _extract_epub_chapters(epub_path: Path) -> list[str]:
    with zipfile.ZipFile(epub_path, "r") as archive:
        container_xml = archive.read("META-INF/container.xml")
        container_root = ET.fromstring(container_xml)
        rootfile_el = container_root.find(".//{*}rootfile")
        if rootfile_el is None or "full-path" not in rootfile_el.attrib:
            raise ValidationError("Invalid EPUB container metadata.", status_code=422, code="invalid_epub")

        opf_path = rootfile_el.attrib["full-path"]
        opf_dir = posixpath.dirname(opf_path)
        opf_root = ET.fromstring(archive.read(opf_path))

        manifest: dict[str, str] = {}
        for item in opf_root.findall(".//{*}manifest/{*}item"):
            item_id = item.attrib.get("id")
            href = item.attrib.get("href")
            if item_id and href:
                manifest[item_id] = posixpath.normpath(posixpath.join(opf_dir, href)) if opf_dir else href

        chapters: list[str] = []
        for itemref in opf_root.findall(".//{*}spine/{*}itemref"):
            idref = itemref.attrib.get("idref")
            chapter_path = manifest.get(idref or "")
            if not chapter_path or chapter_path not in archive.namelist():
                continue
            raw_html = archive.read(chapter_path).decode("utf-8", errors="replace")
            cleaned = _SCRIPT_RE.sub("", raw_html)
            cleaned = _EXT_ATTR_RE.sub(r"\1=\2#\2", cleaned)
            match = _BODY_RE.search(cleaned)
            chapters.append(match.group(1) if match else cleaned)

        if not chapters:
            raise ValidationError("No readable chapters found inside EPUB.", status_code=422, code="empty_epub")
        return chapters


@tool(
    slug="ebook-to-pdf",
    title="eBook (EPUB) to PDF",
    category="convert",
    accepts=["epub"],
    multiple=False,
    options=[
        {
            "name": "page_size",
            "label": "Page Size",
            "type": "select",
            "default": "a4",
            "choices": [
                {"value": "a4", "label": "A4"},
                {"value": "letter", "label": "US Letter"},
            ],
        }
    ],
    description="Convert an EPUB eBook into a clean, readable PDF document.",
)
def ebook_to_pdf(
    input_paths: list[Path],
    output_dir: Path,
    options: dict[str, Any],
    progress_cb: ProgressCallback,
) -> ToolResult:
    """Parse an EPUB archive and render its spine chapters to ``ebook.pdf``."""
    page_size = str(options.get("page_size") or "a4").lower()
    mediabox = fitz.paper_rect("letter" if page_size == "letter" else "a4")
    where = mediabox + (40, 40, -40, -40)

    progress_cb(25, "Reading EPUB chapters")
    chapters = _extract_epub_chapters(input_paths[0])
    combined_html = (
        "<html><body style='font-family:serif;font-size:11pt;line-height:1.5;'>"
        + "<hr/>".join(chapters)
        + "</body></html>"
    )

    output_path = output_dir / "ebook.pdf"
    progress_cb(60, "Rendering eBook to PDF")
    story = fitz.Story(html=combined_html)
    writer = fitz.DocumentWriter(str(output_path))
    try:
        more = True
        pages = 0
        while more and pages < 500:
            dev = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(dev, None)
            writer.end_page()
            pages += 1
    finally:
        writer.close()

    return ToolResult(
        output_path=output_path,
        filename="ebook.pdf",
        media_type="application/pdf",
    )
