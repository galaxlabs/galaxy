"""Pure-core Assignments, Tags & Notifications helpers (DESK-12, DESK-13)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class AssignmentItem:
    id: str
    reference_doctype: str
    reference_name: str
    assigned_to: str
    assigned_by: str
    note: str
    status: str  # "open" | "closed"
    created_at: str


@dataclass(frozen=True)
class NotificationItem:
    id: str
    recipient: str
    title: str
    body: str
    reference_doctype: str | None
    reference_name: str | None
    read: bool
    created_at: str


def build_assignment_notification(
    *,
    reference_doctype: str,
    reference_name: str,
    assigned_to: str,
    assigned_by: str,
    note: str = "",
) -> tuple[AssignmentItem, NotificationItem]:
    """Create paired Assignment and unread Notification objects."""
    now = datetime.now(UTC).isoformat()
    assignment = AssignmentItem(
        id=str(uuid.uuid4()),
        reference_doctype=reference_doctype,
        reference_name=reference_name,
        assigned_to=assigned_to,
        assigned_by=assigned_by,
        note=note.strip(),
        status="open",
        created_at=now,
    )
    notification = NotificationItem(
        id=str(uuid.uuid4()),
        recipient=assigned_to,
        title=f"Assigned: {reference_doctype} / {reference_name}",
        body=note.strip() or f"{assigned_by} assigned this document to you.",
        reference_doctype=reference_doctype,
        reference_name=reference_name,
        read=False,
        created_at=now,
    )
    return assignment, notification


def normalize_tags(raw_tags: Iterable[str]) -> list[str]:
    """Trim, lowercase, deduplicate, and sort document tags."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for tag in raw_tags:
        norm = str(tag).strip().lower()
        if norm and norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
    return sorted(cleaned)
