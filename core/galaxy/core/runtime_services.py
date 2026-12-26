"""Kernel v11 core runtime services: Sessions, Hash-Chained Audit, Outbox Events, and Jobs."""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

GENESIS_HASH = "0" * 64


def _sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)


def _row_dict(row: Any) -> dict[str, Any]:
    return dict(row) if row is not None else {}


class SessionService:
    """Persistent, revocable server-side sessions backed by ``__Session``."""

    def __init__(self, conn: Any, *, ttl_hours: int = 24) -> None:
        self._conn = conn
        self._ttl_hours = ttl_hours

    def create(
        self,
        user_name: str,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[str, str]:
        """Return ``(session_id, raw_token)``; only the SHA-256 hash is persisted."""
        session_id = str(uuid.uuid4())
        raw_token = secrets.token_urlsafe(32)
        token_hash = _sha256_hex(raw_token)
        expires_at = datetime.now(timezone.utc) + timedelta(hours=self._ttl_hours)
        self._conn.execute(
            'INSERT INTO "__Session" (id, token_hash, user_name, ip_address, user_agent, expires_at) '
            'VALUES (%s, %s, %s, %s, %s, %s)',
            (session_id, token_hash, user_name, ip_address, user_agent, expires_at),
        )
        self._conn.commit()
        return session_id, raw_token

    def validate(self, raw_token: str) -> dict[str, Any] | None:
        if not raw_token:
            return None
        token_hash = _sha256_hex(raw_token)
        row = self._conn.execute(
            'SELECT id::text AS id, user_name, ip_address, expires_at, revoked_at '
            'FROM "__Session" '
            'WHERE token_hash = %s AND revoked_at IS NULL AND expires_at > now()',
            (token_hash,),
        ).fetchone()
        if not row:
            return None
        self._conn.execute(
            'UPDATE "__Session" SET last_seen_at = now() WHERE token_hash = %s',
            (token_hash,),
        )
        self._conn.commit()
        return _row_dict(row)

    def revoke(self, session_id: str) -> bool:
        cur = self._conn.execute(
            'UPDATE "__Session" SET revoked_at = now() '
            'WHERE id = %s AND revoked_at IS NULL RETURNING id',
            (session_id,),
        ).fetchone()
        self._conn.commit()
        return cur is not None

    def revoke_token(self, raw_token: str) -> bool:
        if not raw_token:
            return False
        cur = self._conn.execute(
            'UPDATE "__Session" SET revoked_at = now() '
            'WHERE token_hash = %s AND revoked_at IS NULL RETURNING id',
            (_sha256_hex(raw_token),),
        ).fetchone()
        self._conn.commit()
        return cur is not None

    def revoke_user_sessions(self, user_name: str) -> int:
        rows = self._conn.execute(
            'UPDATE "__Session" SET revoked_at = now() '
            'WHERE user_name = %s AND revoked_at IS NULL RETURNING id',
            (user_name,),
        ).fetchall()
        self._conn.commit()
        return len(rows)

    def list_active(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            'SELECT id::text AS id, user_name, ip_address, user_agent, '
            'created_at, last_seen_at, expires_at '
            'FROM "__Session" '
            'WHERE revoked_at IS NULL AND expires_at > now() '
            'ORDER BY last_seen_at DESC LIMIT %s',
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


class AuditService:
    """Append-only SHA-256 hash-chained audit trail (D-06) in ``__Audit Log``."""

    def __init__(self, conn: Any, *, site_key: str) -> None:
        self._conn = conn
        self._site_key = site_key

    @staticmethod
    def _compute_hash(
        previous_hash: str,
        event_id: str,
        site_key: str,
        actor: str,
        action: str,
        doctype: str | None,
        docname: str | None,
        payload_json: str,
    ) -> str:
        body = _canonical_json({
            "previous_hash": previous_hash,
            "event_id": event_id,
            "site_key": site_key,
            "actor": actor,
            "action": action,
            "doctype": doctype,
            "docname": docname,
            "payload_json": payload_json,
        })
        return _sha256_hex(body)

    def append(
        self,
        *,
        actor: str,
        action: str,
        doctype: str | None = None,
        docname: str | None = None,
        payload: dict[str, Any] | None = None,
        commit: bool = True,
    ) -> dict[str, Any]:
        # Serialize hash-chain head reads per site so concurrent appends never fork.
        self._conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            (f"galaxy_audit:{self._site_key}",),
        )
        last = self._conn.execute(
            'SELECT entry_hash FROM "__Audit Log" '
            'WHERE site_key = %s ORDER BY id DESC LIMIT 1',
            (self._site_key,),
        ).fetchone()
        previous_hash = (last["entry_hash"] if isinstance(last, dict) else last[0]) if last else GENESIS_HASH
        event_id = str(uuid.uuid4())
        payload_json = _canonical_json(payload or {})
        entry_hash = self._compute_hash(
            previous_hash, event_id, self._site_key, actor, action, doctype, docname, payload_json
        )
        row = self._conn.execute(
            'INSERT INTO "__Audit Log" '
            '(event_id, site_key, actor, action, doctype, docname, payload_json, previous_hash, entry_hash) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) '
            'RETURNING id, event_id::text AS event_id, actor, action, doctype, docname, previous_hash, entry_hash, created_at',
            (event_id, self._site_key, actor, action, doctype, docname, payload_json, previous_hash, entry_hash),
        ).fetchone()
        if commit:
            self._conn.commit()
        return _row_dict(row)

    def verify_chain(self) -> dict[str, Any]:
        rows = self._conn.execute(
            'SELECT id, event_id::text AS event_id, site_key, actor, action, '
            'doctype, docname, payload_json, previous_hash, entry_hash '
            'FROM "__Audit Log" WHERE site_key = %s ORDER BY id ASC',
            (self._site_key,),
        ).fetchall()
        expected_prev = GENESIS_HASH
        for row in rows:
            r = dict(row)
            if r["previous_hash"] != expected_prev:
                return {"ok": False, "checked": r["id"], "broken_id": r["id"], "reason": "previous_hash_mismatch"}
            recomputed = self._compute_hash(
                r["previous_hash"], r["event_id"], r["site_key"], r["actor"],
                r["action"], r["doctype"], r["docname"], r["payload_json"],
            )
            if recomputed != r["entry_hash"]:
                return {"ok": False, "checked": r["id"], "broken_id": r["id"], "reason": "entry_hash_mismatch"}
            expected_prev = r["entry_hash"]
        return {"ok": True, "checked": len(rows), "head_hash": expected_prev}

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            'SELECT id, event_id::text AS event_id, actor, action, doctype, docname, '
            'payload_json, previous_hash, entry_hash, created_at '
            'FROM "__Audit Log" WHERE site_key = %s ORDER BY id DESC LIMIT %s',
            (self._site_key, limit),
        ).fetchall()
        return [dict(r) for r in rows]


class EventOutboxService:
    """Transactional outbox events (D-07) stored in ``__Event Outbox``."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def publish(
        self,
        *,
        event_type: str,
        actor: str,
        aggregate_doctype: str | None = None,
        aggregate_id: str | None = None,
        payload: dict[str, Any] | None = None,
        commit: bool = False,
    ) -> dict[str, Any]:
        event_id = str(uuid.uuid4())
        row = self._conn.execute(
            'INSERT INTO "__Event Outbox" '
            '(id, event_type, aggregate_doctype, aggregate_id, actor, payload_json, status) '
            'VALUES (%s, %s, %s, %s, %s, %s, \'pending\') '
            'RETURNING id::text AS id, event_type, aggregate_doctype, aggregate_id, actor, status, created_at',
            (event_id, event_type, aggregate_doctype, aggregate_id, actor, _canonical_json(payload or {})),
        ).fetchone()
        if commit:
            self._conn.commit()
        return _row_dict(row)

    def mark_delivered(self, event_id: str) -> bool:
        cur = self._conn.execute(
            'UPDATE "__Event Outbox" SET status = \'delivered\', delivered_at = now(), attempts = attempts + 1 '
            'WHERE id = %s RETURNING id',
            (event_id,),
        ).fetchone()
        self._conn.commit()
        return cur is not None

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            'SELECT id::text AS id, event_type, aggregate_doctype, aggregate_id, actor, '
            'status, attempts, last_error, created_at, delivered_at '
            'FROM "__Event Outbox" ORDER BY created_at DESC LIMIT %s',
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


class JobQueueService:
    """Idempotent persistent background job queue stored in ``__Job``."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def enqueue(
        self,
        *,
        job_type: str,
        actor: str,
        payload: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        max_attempts: int = 3,
    ) -> dict[str, Any]:
        if idempotency_key:
            existing = self._conn.execute(
                'SELECT id::text AS id, job_type, idempotency_key, status, attempts, created_at '
                'FROM "__Job" WHERE idempotency_key = %s',
                (idempotency_key,),
            ).fetchone()
            if existing:
                return _row_dict(existing)
        job_id = str(uuid.uuid4())
        row = self._conn.execute(
            'INSERT INTO "__Job" (id, job_type, idempotency_key, actor, payload_json, max_attempts) '
            'VALUES (%s, %s, %s, %s, %s, %s) '
            'RETURNING id::text AS id, job_type, idempotency_key, status, attempts, created_at',
            (job_id, job_type, idempotency_key, actor, _canonical_json(payload or {}), max_attempts),
        ).fetchone()
        self._conn.commit()
        return _row_dict(row)

    def complete(self, job_id: str, result: dict[str, Any] | None = None) -> bool:
        cur = self._conn.execute(
            'UPDATE "__Job" SET status = \'completed\', completed_at = now(), '
            'attempts = attempts + 1, result_json = %s WHERE id = %s RETURNING id',
            (_canonical_json(result or {}), job_id),
        ).fetchone()
        self._conn.commit()
        return cur is not None

    def fail(self, job_id: str, error_message: str) -> bool:
        cur = self._conn.execute(
            'UPDATE "__Job" SET attempts = attempts + 1, last_error = %s, '
            'status = CASE WHEN attempts + 1 >= max_attempts THEN \'failed\' ELSE \'queued\' END '
            'WHERE id = %s RETURNING id',
            (error_message[:500], job_id),
        ).fetchone()
        self._conn.commit()
        return cur is not None

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            'SELECT id::text AS id, job_type, idempotency_key, actor, status, '
            'attempts, max_attempts, last_error, created_at, completed_at '
            'FROM "__Job" ORDER BY created_at DESC LIMIT %s',
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
