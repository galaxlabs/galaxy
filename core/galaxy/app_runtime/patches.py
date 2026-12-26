"""Deterministic per-app `patches.txt` runner and Patch Log tracking.

Learns from Frappe's `patches.txt` / `tabPatch Log` model while adding a strict
dry-run `plan_pending_patches()` step before applying any patch.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
import time
from typing import Protocol


class PatchError(RuntimeError):
    """Raised when a patch fails or a patch registry lookup fails."""


@dataclass(frozen=True)
class PatchRecord:
    app_name: str
    patch_id: str
    status: str  # "applied" | "failed"
    duration_ms: int
    error: str = ""


class PatchLogStore(Protocol):
    def applied_patches(self, app_name: str) -> set[str]: ...
    def record_patch(self, record: PatchRecord) -> None: ...


class InMemoryPatchLogStore:
    """In-memory Patch Log for unit tests and local dry runs."""

    def __init__(self) -> None:
        self.records: list[PatchRecord] = []

    def applied_patches(self, app_name: str) -> set[str]:
        return {
            rec.patch_id
            for rec in self.records
            if rec.app_name == app_name and rec.status == "applied"
        }

    def record_patch(self, record: PatchRecord) -> None:
        self.records.append(record)


def parse_patches_txt(path: Path) -> list[str]:
    """Read ordered patch IDs from `patches.txt`, skipping blanks and comments."""
    if not path.is_file():
        return []
    patches: list[str] = []
    seen: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line in seen:
            continue
        seen.add(line)
        patches.append(line)
    return patches


def plan_pending_patches(
    *,
    app_name: str,
    patch_ids: Sequence[str],
    log_store: PatchLogStore,
) -> list[str]:
    """Return patches that have not yet been applied for `app_name`."""
    already = log_store.applied_patches(app_name)
    return [pid for pid in patch_ids if pid not in already]


def run_pending_patches(
    *,
    app_name: str,
    patch_ids: Sequence[str],
    log_store: PatchLogStore,
    resolver: Callable[[str], Callable[[], None]],
) -> list[PatchRecord]:
    """Execute pending patches in order, stopping immediately on first failure."""
    pending = plan_pending_patches(
        app_name=app_name,
        patch_ids=patch_ids,
        log_store=log_store,
    )
    executed: list[PatchRecord] = []
    for patch_id in pending:
        started = time.monotonic()
        try:
            fn = resolver(patch_id)
            fn()
        except Exception as exc:
            duration_ms = int((time.monotonic() - started) * 1000)
            rec = PatchRecord(
                app_name=app_name,
                patch_id=patch_id,
                status="failed",
                duration_ms=duration_ms,
                error=str(exc),
            )
            log_store.record_patch(rec)
            executed.append(rec)
            raise PatchError(f"Patch {patch_id!r} failed for app {app_name!r}: {exc}") from exc
        duration_ms = int((time.monotonic() - started) * 1000)
        rec = PatchRecord(
            app_name=app_name,
            patch_id=patch_id,
            status="applied",
            duration_ms=duration_ms,
        )
        log_store.record_patch(rec)
        executed.append(rec)
    return executed
