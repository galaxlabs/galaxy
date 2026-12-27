"""Pure-core pagination helpers for Desk List & API collections."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil


@dataclass(frozen=True)
class PageMeta:
    page: int
    limit: int
    total: int
    offset: int
    total_pages: int
    has_prev: bool
    has_next: bool

    def to_dict(self) -> dict[str, int | bool]:
        return {
            "page": self.page,
            "limit": self.limit,
            "total": self.total,
            "offset": self.offset,
            "total_pages": self.total_pages,
            "has_prev": self.has_prev,
            "has_next": self.has_next,
        }


def compute_pagination(
    *,
    page: int = 1,
    limit: int = 50,
    total: int = 0,
    max_limit: int = 500,
) -> PageMeta:
    safe_limit = max(1, min(int(limit or 50), max_limit))
    safe_total = max(0, int(total or 0))
    total_pages = max(1, ceil(safe_total / safe_limit)) if safe_total else 1
    safe_page = max(1, min(int(page or 1), total_pages))
    offset = (safe_page - 1) * safe_limit
    return PageMeta(
        page=safe_page,
        limit=safe_limit,
        total=safe_total,
        offset=offset,
        total_pages=total_pages,
        has_prev=safe_page > 1,
        has_next=safe_page < total_pages,
    )
