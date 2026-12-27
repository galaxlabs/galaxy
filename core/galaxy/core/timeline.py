"""Pure-core Comments, Activity, and Version Diff Timeline helpers."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TimelineEntry:
    kind: str  # "comment" | "activity" | "version" | "attachment"
    actor: str
    timestamp: str
    summary: str
    details: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "actor": self.actor,
            "timestamp": self.timestamp,
            "summary": self.summary,
            "details": dict(self.details),
        }


def compute_field_diff(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    *,
    sensitive_fields: Iterable[str] = (),
    ignore_fields: Iterable[str] = ("modified_at", "modified_by", "revision"),
) -> list[dict[str, Any]]:
    """Compute a redacted field-level diff for version history."""
    blocked = {f.lower() for f in sensitive_fields} | {f.lower() for f in ignore_fields}
    keys = sorted(set(before.keys()) | set(after.keys()))
    changes: list[dict[str, Any]] = []
    for k in keys:
        if k.lower() in blocked:
            continue
        old_val = before.get(k)
        new_val = after.get(k)
        if old_val != new_val:
            changes.append({"field": k, "old": old_val, "new": new_val})
    return changes


def build_timeline(entries: Iterable[TimelineEntry]) -> list[dict[str, Any]]:
    """Merge and sort timeline entries newest-first."""
    ordered = sorted(entries, key=lambda e: e.timestamp, reverse=True)
    return [e.to_dict() for e in ordered]
