"""Idempotent background worker & SKIP LOCKED drainer for __Job and __Event Outbox.

Clean-room design inspired by transactional outbox & automation-engine patterns.
Safe for multiple concurrent workers: claims rows using PostgreSQL
``FOR UPDATE SKIP LOCKED``.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from typing import Any

JobHandler = Callable[[dict[str, Any]], dict[str, Any] | None]
EventHandler = Callable[[dict[str, Any]], None]


class WorkerRegistry:
    """Registry mapping job types and outbox event types to callables."""

    def __init__(self) -> None:
        self._jobs: dict[str, JobHandler] = {}
        self._events: dict[str, EventHandler] = {}

    def register_job(self, job_type: str, handler: JobHandler) -> None:
        self._jobs[job_type] = handler

    def register_event(self, event_type: str, handler: EventHandler) -> None:
        self._events[event_type] = handler

    def get_job(self, job_type: str) -> JobHandler | None:
        return self._jobs.get(job_type)

    def get_event(self, event_type: str) -> EventHandler | None:
        return self._events.get(event_type)

    def register_app_handlers(
        self,
        *,
        jobs: dict[str, JobHandler] | None = None,
        events: dict[str, EventHandler] | None = None,
    ) -> dict[str, int]:
        """Register custom job and event handlers contributed by an installed app."""
        j_count = e_count = 0
        for name, fn in (jobs or {}).items():
            if callable(fn):
                self.register_job(name, fn)
                j_count += 1
        for name, fn in (events or {}).items():
            if callable(fn):
                self.register_event(name, fn)
                e_count += 1
        return {"jobs": j_count, "events": e_count}


def build_default_registry(cfg: Any = None, *, conn: Any = None) -> WorkerRegistry:
    """Create a WorkerRegistry pre-populated with safe built-in system handlers.

    When ``cfg`` (or ``conn``) is supplied, installed app ``job_handlers`` and
    ``event_handlers`` are also loaded from ``"__Installed Application"``.
    """
    reg = WorkerRegistry()
    reg.register_job("noop", lambda payload: {"status": "ok"})
    reg.register_job("audit_ping", lambda payload: {"pong": True, "echo": payload.get("echo")})
    for ev in (
        "document.create", "document.created",
        "document.write", "document.update", "document.updated",
        "document.delete", "document.deleted",
        "document.archive", "document.archived",
        "document.submit", "document.submitted",
        "document.cancel", "document.cancelled",
        "document.amend", "document.amended",
        "auth.login", "auth.logout",
    ):
        reg.register_event(ev, lambda payload: None)
    if cfg is not None or conn is not None:
        from galaxy.app_runtime.hooks import discover_and_register_site_hooks

        discover_and_register_site_hooks(cfg, conn=conn, worker_registry=reg, force=True)
    return reg


def requeue_stale_jobs(conn: Any, *, stale_seconds: int = 300) -> int:
    """Requeue jobs stuck in ``running`` past ``stale_seconds`` after a worker crash."""
    seconds = max(30, int(stale_seconds))
    cur = conn.execute(
        """
        UPDATE "__Job"
        SET status = 'queued',
            started_at = NULL,
            last_error = 'requeued after stale running timeout'
        WHERE status = 'running'
          AND started_at < now() - make_interval(secs => %s)
          AND attempts < max_attempts
        """,
        (seconds,),
    )
    conn.commit()
    return int(cur.rowcount or 0)


def _row_dict(row: Any) -> dict[str, Any]:
    return dict(row) if isinstance(row, dict) else row


def claim_next_jobs(conn: Any, *, limit: int = 10) -> list[dict[str, Any]]:
    """Atomically claim queued jobs whose ``run_after`` is due."""
    rows = conn.execute(
        """
        WITH picked AS (
            SELECT id
            FROM "__Job"
            WHERE status = 'queued'
              AND run_after <= now()
              AND attempts < max_attempts
            ORDER BY run_after ASC, created_at ASC
            FOR UPDATE SKIP LOCKED
            LIMIT %s
        )
        UPDATE "__Job" j
        SET status = 'running',
            started_at = now()
        FROM picked
        WHERE j.id = picked.id
        RETURNING j.id::text AS id, j.job_type, j.idempotency_key,
                  j.actor, j.payload_json, j.attempts, j.max_attempts
        """,
        (max(1, limit),),
    ).fetchall()
    conn.commit()
    return [_row_dict(r) for r in rows]


def drain_jobs(conn: Any, registry: WorkerRegistry, *, limit: int = 10) -> dict[str, int]:
    """Claim and execute up to ``limit`` queued jobs."""
    claimed = claim_next_jobs(conn, limit=limit)
    completed = 0
    failed = 0
    retried = 0
    for job in claimed:
        job_id = job["id"]
        job_type = job["job_type"]
        handler = registry.get_job(job_type)
        if handler is None:
            conn.execute(
                """
                UPDATE "__Job"
                SET attempts = attempts + 1,
                    last_error = %s,
                    status = CASE WHEN attempts + 1 >= max_attempts THEN 'failed' ELSE 'queued' END
                WHERE id = %s
                """,
                (f"no handler registered for job_type={job_type!r}", job_id),
            )
            conn.commit()
            if job["attempts"] + 1 >= job["max_attempts"]:
                failed += 1
            else:
                retried += 1
            continue
        try:
            payload = json.loads(job["payload_json"] or "{}")
            result = handler(payload) or {}
            conn.execute(
                """
                UPDATE "__Job"
                SET status = 'completed',
                    completed_at = now(),
                    attempts = attempts + 1,
                    last_error = NULL,
                    result_json = %s
                WHERE id = %s
                """,
                (json.dumps(result, default=str, ensure_ascii=False), job_id),
            )
            conn.commit()
            completed += 1
        except Exception as exc:
            conn.rollback()
            conn.execute(
                """
                UPDATE "__Job"
                SET attempts = attempts + 1,
                    last_error = %s,
                    status = CASE WHEN attempts + 1 >= max_attempts THEN 'failed' ELSE 'queued' END
                WHERE id = %s
                """,
                (str(exc)[:500], job_id),
            )
            conn.commit()
            if job["attempts"] + 1 >= job["max_attempts"]:
                failed += 1
            else:
                retried += 1
    return {"claimed": len(claimed), "completed": completed, "retried": retried, "failed": failed}


def claim_pending_events(conn: Any, *, limit: int = 20) -> list[dict[str, Any]]:
    """Atomically claim pending outbox events with SKIP LOCKED."""
    rows = conn.execute(
        """
        SELECT id::text AS id, event_type, aggregate_doctype, aggregate_id,
               actor, payload_json, attempts
        FROM "__Event Outbox"
        WHERE status = 'pending'
        ORDER BY created_at ASC
        FOR UPDATE SKIP LOCKED
        LIMIT %s
        """,
        (max(1, limit),),
    ).fetchall()
    return [_row_dict(r) for r in rows]


def drain_events(conn: Any, registry: WorkerRegistry, *, limit: int = 20) -> dict[str, int]:
    """Deliver pending outbox events to registered handlers."""
    claimed = claim_pending_events(conn, limit=limit)
    if not claimed:
        conn.commit()
        return {"claimed": 0, "delivered": 0, "skipped": 0, "failed": 0}
    delivered = 0
    skipped = 0
    failed = 0
    for evt in claimed:
        event_id = evt["id"]
        handler = registry.get_event(evt["event_type"])
        if handler is None:
            conn.execute(
                """
                UPDATE "__Event Outbox"
                SET status = 'skipped',
                    last_error = 'no handler registered'
                WHERE id = %s
                """,
                (event_id,),
            )
            skipped += 1
            continue
        try:
            payload = json.loads(evt["payload_json"] or "{}")
            handler({
                "id": event_id,
                "event_type": evt["event_type"],
                "aggregate_doctype": evt["aggregate_doctype"],
                "aggregate_id": evt["aggregate_id"],
                "actor": evt["actor"],
                "payload": payload,
            })
            conn.execute(
                """
                UPDATE "__Event Outbox"
                SET status = 'delivered',
                    delivered_at = now(),
                    attempts = attempts + 1,
                    last_error = NULL
                WHERE id = %s
                """,
                (event_id,),
            )
            delivered += 1
        except Exception as exc:
            conn.execute(
                """
                UPDATE "__Event Outbox"
                SET attempts = attempts + 1,
                    last_error = %s,
                    status = CASE WHEN attempts + 1 >= 5 THEN 'failed' ELSE 'pending' END
                WHERE id = %s
                """,
                (str(exc)[:500], event_id),
            )
            failed += 1
    conn.commit()
    return {"claimed": len(claimed), "delivered": delivered, "skipped": skipped, "failed": failed}


def run_once(
    conn: Any,
    registry: WorkerRegistry,
    *,
    job_limit: int = 10,
    event_limit: int = 20,
    email_limit: int = 10,
    run_scheduler: bool = True,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "jobs": drain_jobs(conn, registry, limit=job_limit),
        "events": drain_events(conn, registry, limit=event_limit),
    }
    try:
        from galaxy.core.email import drain_email_queue

        out["emails"] = drain_email_queue(conn, limit=email_limit)
    except Exception as exc:
        out["emails"] = {"error": str(exc)}
    if run_scheduler:
        try:
            from galaxy.core.scheduler import build_default_scheduler, run_due_persistent

            out["scheduler"] = run_due_persistent(conn, build_default_scheduler())
        except Exception as exc:
            out["scheduler"] = {"error": str(exc)}
    return out


def run_loop(
    conn_factory: Callable[[], Any],
    registry: WorkerRegistry,
    *,
    poll_interval: float = 2.0,
    stop_event: threading.Event | None = None,
) -> None:
    """Continuously drain jobs and events until ``stop_event`` is set."""
    stopper = stop_event or threading.Event()
    while not stopper.is_set():
        conn = conn_factory()
        try:
            run_once(conn, registry)
        finally:
            try:
                conn.close()
            except Exception:
                pass
        stopper.wait(poll_interval)
