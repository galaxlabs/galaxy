"""Audit hook boundary for document lifecycle events."""

from __future__ import annotations

from typing import Any, Protocol


class AuditHook(Protocol):
    def record(self, event: str, **details: Any) -> None: ...


class NoOpAuditHook:
    def record(self, event: str, **details: Any) -> None:
        del event, details
