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


def run_due_persistent(
    conn: Any,
    registry: SchedulerRegistry,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Run due scheduled tasks safely across restarts and concurrent workers.

    Uses ``__Scheduled Task State`` (Kernel v19) with an advisory transaction
    lock per task name so two workers never execute the same interval twice.
    """
    current = now or datetime.now(UTC)
    executed: list[str] = []
    skipped: list[str] = []
    failed: dict[str, str] = {}

    for task in registry._tasks.values():
        if not task.enabled:
            continue
        row = conn.execute(
            'SELECT last_run_at FROM "__Scheduled Task State" WHERE task_name = %s',
            (task.name,),
        ).fetchone()
        last_run = None
        if row is not None:
            last_run = row["last_run_at"] if isinstance(row, dict) else row[0]
        if last_run is not None and (current - last_run) < timedelta(seconds=task.interval_seconds):
            skipped.append(task.name)
            continue
        try:
            lock_row = conn.execute(
                "SELECT pg_try_advisory_xact_lock(hashtext(%s)) AS locked",
                (f"gx_sched:{task.name}",),
            ).fetchone()
            locked = lock_row["locked"] if isinstance(lock_row, dict) else lock_row[0]
            if not locked:
                skipped.append(task.name)
                conn.rollback()
                continue
            task.handler()
            conn.execute(
                """
                INSERT INTO "__Scheduled Task State" (task_name, last_run_at, last_status, last_error, updated_at)
                VALUES (%s, %s, 'ok', NULL, now())
                ON CONFLICT (task_name) DO UPDATE
                SET last_run_at = EXCLUDED.last_run_at,
                    last_status = 'ok',
                    last_error = NULL,
                    updated_at = now()
                """,
                (task.name, current),
            )
            conn.commit()
            registry._last_run[task.name] = current
            executed.append(task.name)
        except Exception as exc:
            try:
                conn.rollback()
                conn.execute(
                    """
                    INSERT INTO "__Scheduled Task State" (task_name, last_run_at, last_status, last_error, updated_at)
                    VALUES (%s, %s, 'failed', %s, now())
                    ON CONFLICT (task_name) DO UPDATE
                    SET last_status = 'failed',
                        last_error = EXCLUDED.last_error,
                        updated_at = now()
                    """,
                    (task.name, current, str(exc)[:500]),
                )
                conn.commit()
            except Exception:
                pass
            failed[task.name] = str(exc)
    return {"executed": executed, "skipped": skipped, "failed": failed}
