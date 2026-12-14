"""Tool registry and auto-discovery for PDFKit.

Every tool module in ``backend/tools/<category>/`` registers itself using the
``@tool`` decorator defined here.
"""

from __future__ import annotations

import importlib
import logging
import pkgutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

logger = logging.getLogger("pdfkit.registry")

OptionType = Literal["select", "number", "text", "password", "boolean"]
ProgressCallback = Callable[[int, str], None]


class OptionChoice(BaseModel):
    """Selectable choice for a ``select`` tool option."""

    value: str
    label: str


class ToolOption(BaseModel):
    """Schema describing one configurable option for a tool."""

    name: str
    label: str
    type: OptionType
    default: Any = None
    choices: list[OptionChoice] = Field(default_factory=list)
    min: float | None = None
    max: float | None = None
    step: float | None = None
    placeholder: str | None = None
    required: bool = False
    description: str = ""


class ToolResult(BaseModel):
    """Result returned by a tool handler upon successful execution."""

    output_path: Path
    filename: str
    media_type: str


class ToolMetadata(BaseModel):
    """Public metadata and option schema exposed via ``GET /api/tools``."""

    slug: str
    title: str
    category: str
    accepts: list[str]
    multiple: bool
    options: list[ToolOption] = Field(default_factory=list)
    description: str = ""


ToolHandler = Callable[
    [list[Path], Path, dict[str, Any], ProgressCallback],
    ToolResult,
]


@dataclass(frozen=True)
class RegisteredTool:
    """Internal container binding tool metadata to its execution handler."""

    metadata: ToolMetadata
    handler: ToolHandler


_REGISTRY: dict[str, RegisteredTool] = {}


def _normalize_option(raw: ToolOption | dict[str, Any]) -> ToolOption:
    """Validate and normalize a raw option definition into a ``ToolOption``."""
    if isinstance(raw, ToolOption):
        return raw
    data = dict(raw)
    raw_choices = data.get("choices") or []
    normalized_choices: list[OptionChoice] = []
    for choice in raw_choices:
        if isinstance(choice, OptionChoice):
            normalized_choices.append(choice)
        elif isinstance(choice, dict):
            normalized_choices.append(OptionChoice(**choice))
        else:
            normalized_choices.append(OptionChoice(value=str(choice), label=str(choice)))
    data["choices"] = normalized_choices
    return ToolOption(**data)


def tool(
    slug: str,
    title: str,
    category: str,
    accepts: list[str],
    multiple: bool,
    options: list[ToolOption | dict[str, Any]] | None = None,
    description: str = "",
) -> Callable[[ToolHandler], ToolHandler]:
    """Register a PDFKit tool handler under a unique URL slug.

    Args:
        slug: Unique URL-safe tool identifier (e.g. ``"merge"``).
        title: Human-readable tool title.
        category: Category name (e.g. ``"organize"``, ``"convert"``).
        accepts: Accepted canonical file types (e.g. ``["pdf"]`` or ``["jpg", "png"]``).
        multiple: Whether multiple input files are allowed.
        options: Option schema definitions for the dynamic frontend form.
        description: Short description shown in tool cards and tool header.
    """
    normalized_options = [_normalize_option(opt) for opt in (options or [])]
    metadata = ToolMetadata(
        slug=slug.strip().lower(),
        title=title,
        category=category.strip().lower(),
        accepts=[item.strip().lower() for item in accepts],
        multiple=multiple,
        options=normalized_options,
        description=description,
    )

    def decorator(func: ToolHandler) -> ToolHandler:
        if metadata.slug in _REGISTRY:
            existing = _REGISTRY[metadata.slug].handler
            if existing is not func:
                raise ValueError(f"Duplicate tool slug registered: {metadata.slug}")
        _REGISTRY[metadata.slug] = RegisteredTool(metadata=metadata, handler=func)
        return func

    return decorator


def get_tool(slug: str) -> RegisteredTool | None:
    """Return a registered tool by slug, or ``None`` if not found."""
    return _REGISTRY.get(slug.strip().lower())


def list_tools() -> list[RegisteredTool]:
    """Return all registered tools sorted by category and title."""
    return sorted(
        _REGISTRY.values(),
        key=lambda item: (item.metadata.category, item.metadata.title),
    )


def list_tools_schema() -> list[dict[str, Any]]:
    """Return JSON-serializable metadata dictionaries for all registered tools."""
    return [item.metadata.model_dump() for item in list_tools()]


def discover_tools(tools_package: str = "tools") -> int:
    """Auto-import every non-private module under ``backend/tools/<category>/``.

    Returns the total number of registered tools after discovery.
    """
    pkg = importlib.import_module(tools_package)
    pkg_paths = getattr(pkg, "__path__", None)
    if not pkg_paths:
        return len(_REGISTRY)

    for _, category_name, is_pkg in pkgutil.iter_modules(pkg_paths):
        if not is_pkg or category_name.startswith("_"):
            continue
        category_pkg_name = f"{tools_package}.{category_name}"
        category_pkg = importlib.import_module(category_pkg_name)
        category_paths = getattr(category_pkg, "__path__", None)
        if not category_paths:
            continue
        for _, module_name, mod_is_pkg in pkgutil.iter_modules(category_paths):
            if mod_is_pkg or module_name.startswith("_"):
                continue
            full_name = f"{category_pkg_name}.{module_name}"
            importlib.import_module(full_name)
            logger.debug("Imported tool module", extra={"module": full_name})

    return len(_REGISTRY)
