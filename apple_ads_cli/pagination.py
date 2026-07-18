"""Pagination helpers for Apple Ads list endpoints."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from .errors import CliError


def json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return str(value)


def model_dump(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value


def optional_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def page_summary(page: dict[str, Any], returned_count: int, requested_offset: int, requested_limit: int) -> dict[str, Any]:
    pagination = page.get("pagination") or {}
    total_results = optional_int(pagination.get("total_results") or pagination.get("totalResults"))
    start_index = optional_int(pagination.get("start_index") or pagination.get("startIndex"))
    items_per_page = optional_int(pagination.get("items_per_page") or pagination.get("itemsPerPage"))

    if total_results is None:
        total_results = returned_count
    if start_index is None:
        start_index = requested_offset
    if items_per_page is None:
        items_per_page = returned_count

    next_offset = None
    stalled = False
    if total_results > start_index + returned_count:
        if returned_count > 0:
            next_offset = start_index + returned_count
        else:
            stalled = True

    return {
        "total_results": total_results,
        "start_index": start_index,
        "items_per_page": items_per_page,
        "requested_offset": requested_offset,
        "requested_limit": requested_limit,
        "returned": returned_count,
        "next_offset": next_offset,
        "truncated": next_offset is not None or stalled,
        "stalled": stalled,
    }


def list_all_pages(list_fn: Any, *, page_size: int = 1000, max_pages: int = 100, label: str = "resources") -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    pages: list[dict[str, Any]] = []
    offset = 0
    next_offset: int | None = 0

    for page_number in range(1, max_pages + 1):
        data = model_dump(list_fn(limit=page_size, offset=offset))
        if not isinstance(data, dict):
            raise CliError(f"Unexpected {label} list response shape", "apple_ads_read_failed")
        page_rows = data.get("data") or []
        if not isinstance(page_rows, list):
            raise CliError(f"Unexpected {label} list data shape", "apple_ads_read_failed")

        rows.extend(page_rows)
        summary = page_summary(data, len(page_rows), offset, page_size)
        summary["page"] = page_number
        pages.append(summary)
        next_offset = summary.get("next_offset")
        if next_offset is None:
            break
        if next_offset <= offset:
            pages[-1]["stalled"] = True
            pages[-1]["truncated"] = True
            break
        offset = next_offset

    last_page = pages[-1] if pages else {}
    total_results = last_page.get("total_results", len(rows))
    truncated = bool(last_page.get("truncated")) and next_offset is not None
    if pages and pages[-1].get("stalled"):
        truncated = True
    if len(pages) >= max_pages and next_offset is not None:
        truncated = True

    return rows, {
        "label": label,
        "total_results": total_results,
        "returned": len(rows),
        "page_count": len(pages),
        "page_size": page_size,
        "max_pages": max_pages,
        "next_offset": next_offset if truncated else None,
        "truncated": truncated,
    }


def raise_if_partial(label: str, pagination: dict[str, Any], *, allow_partial: bool = False) -> None:
    if allow_partial or not pagination.get("truncated"):
        return
    raise CliError(
        f"Partial {label} read: returned {pagination.get('returned')} of {pagination.get('total_results')}; "
        "increase --max-pages or rerun with --allow-partial to inspect partial rows",
        "partial_read",
        details={"pagination": pagination},
    )


def empty_pagination_aggregate(label: str) -> dict[str, Any]:
    return {
        "label": label,
        "resources": 0,
        "total_results": 0,
        "returned": 0,
        "page_count": 0,
        "truncated": False,
        "truncated_resources": [],
    }


def add_pagination_aggregate(aggregate: dict[str, Any], resource: dict[str, Any], pagination: dict[str, Any]) -> None:
    aggregate["resources"] += 1
    aggregate["total_results"] += int(pagination.get("total_results") or 0)
    aggregate["returned"] += int(pagination.get("returned") or 0)
    aggregate["page_count"] += int(pagination.get("page_count") or 0)
    if pagination.get("truncated"):
        aggregate["truncated"] = True
        aggregate["truncated_resources"].append({**resource, "pagination": pagination})
