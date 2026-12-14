"""Shared 1-based page range parsing helpers for organize tools."""

from __future__ import annotations

from core.validate import ValidationError


def parse_page_selection(spec: str, total_pages: int, *, allow_reverse: bool = False) -> list[int]:
    """Parse a 1-based page specification like ``'1-3, 5'`` into 0-based page indices."""
    cleaned = (spec or "").strip()
    if not cleaned:
        raise ValidationError("Page selection cannot be empty.", status_code=422, code="empty_pages")

    if cleaned.lower() == "all":
        return list(range(total_pages))

    indices: list[int] = []
    for raw_part in cleaned.split(","):
        part = raw_part.strip()
        if not part:
            continue
        if "-" in part:
            bounds = part.split("-")
            if len(bounds) != 2:
                raise ValidationError(
                    f"Invalid page range '{part}'.",
                    status_code=422,
                    code="invalid_page_range",
                )
            try:
                start = int(bounds[0].strip())
                end = int(bounds[1].strip())
            except ValueError as exc:
                raise ValidationError(
                    f"Invalid page numbers in range '{part}'.",
                    status_code=422,
                    code="invalid_page_range",
                ) from exc
            if start < 1 or end < 1 or start > total_pages or end > total_pages:
                raise ValidationError(
                    f"Page range '{part}' is out of bounds (1-{total_pages}).",
                    status_code=422,
                    code="page_out_of_bounds",
                )
            if start <= end:
                indices.extend(range(start - 1, end))
            elif allow_reverse:
                indices.extend(range(start - 1, end - 2, -1))
            else:
                raise ValidationError(
                    f"Invalid descending page range '{part}'.",
                    status_code=422,
                    code="invalid_page_range",
                )
        else:
            try:
                page_num = int(part)
            except ValueError as exc:
                raise ValidationError(
                    f"Invalid page number '{part}'.",
                    status_code=422,
                    code="invalid_page_number",
                ) from exc
            if page_num < 1 or page_num > total_pages:
                raise ValidationError(
                    f"Page {page_num} is out of bounds (1-{total_pages}).",
                    status_code=422,
                    code="page_out_of_bounds",
                )
            indices.append(page_num - 1)

    if not indices:
        raise ValidationError("No valid pages specified.", status_code=422, code="empty_pages")
    return indices


def parse_split_groups(spec: str, total_pages: int) -> list[list[int]]:
    """Parse comma-separated page groups for splitting a PDF into multiple files."""
    cleaned = (spec or "").strip()
    if not cleaned:
        raise ValidationError("Page ranges are required for range split mode.", status_code=422, code="empty_pages")

    groups: list[list[int]] = []
    for raw_part in cleaned.split(","):
        part = raw_part.strip()
        if not part:
            continue
        groups.append(parse_page_selection(part, total_pages))

    if not groups:
        raise ValidationError("No valid page groups specified.", status_code=422, code="empty_pages")
    return groups
