"""Pure-core periodic Scheduler registry (CORE-11).

Clean-room design with zero web/framework imports. Supports hourly, daily,
and interval-based tasks with idempotent last-run tracking.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

TaskFn = Callable[[], dict[str, Any] | None]


@dataclass(frozen=True)
class ScheduledTask:
    name: str
    interval_seconds: int
    handler: TaskFn
    enabled: bool = True


class SchedulerRegistry:
    """In-process registry & due-task runner backed by caller-provided state."""

    def __init__(self) -> None:
        self._tasks: dict[str, ScheduledTask] = {}
        self._last_run: dict[str, datetime] = {}

    def register(self, name: str, *, interval_seconds: int, handler: TaskFn, enabled: bool = True) -> None:
        if interval_seconds < 1:
            raise ValueError("interval_seconds must be >= 1")
        self._tasks[name] = ScheduledTask(name, interval_seconds, handler, enabled)

    def due_tasks(self, now: datetime | None = None) -> list[ScheduledTask]:
        current = now or datetime.now(UTC)
        due: list[ScheduledTask] = []
        for task in self._tasks.values():
            if not task.enabled:
                continue
            last = self._last_run.get(task.name)
            if last is None or (current - last) >= timedelta(seconds=task.interval_seconds):
                due.append(task)
        return due

    def run_due(self, now: datetime | None = None) -> dict[str, Any]:
        current = now or datetime.now(UTC)
        executed: list[str] = []
        failed: dict[str, str] = {}
        for task in self.due_tasks(current):
            try:
                task.handler()
                self._last_run[task.name] = current
                executed.append(task.name)
            except Exception as exc:
                failed[task.name] = str(exc)
        return {"executed": executed, "failed": failed}


def build_default_scheduler() -> SchedulerRegistry:
    reg = SchedulerRegistry()
    reg.register("hourly.health_ping", interval_seconds=3600, handler=lambda: {"status": "ok"})
    reg.register("daily.housekeeping", interval_seconds=86400, handler=lambda: {"status": "ok"})
    return reg
