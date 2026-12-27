"""SHA-256 hashed API token management (CORE-15) for external integrations."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

TOKEN_PREFIX = "gx_"


def hash_api_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_api_token(
    conn: Any,
    *,
    user_name: str,
    label: str = "",
    scopes: str = "*",
    expires_at: datetime | None = None,
) -> dict[str, Any]:
    """Create and persist a revocable API token. Plaintext is returned ONCE."""
    raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
    token_id = str(uuid.uuid4())
    token_hash = hash_api_token(raw)
    conn.execute(
        'INSERT INTO "__API Token" (id, name, user_name, label, token_hash, scopes, enabled, expires_at) '
        'VALUES (%s, %s, %s, %s, %s, %s, TRUE, %s)',
        (token_id, token_id, user_name, label, token_hash, scopes, expires_at),
    )
    conn.commit()
    return {
        "id": token_id,
        "user_name": user_name,
        "label": label,
        "scopes": scopes,
        "token": raw,
    }


def token_allows_scope(scopes: str | None, required: str) -> bool:
    """Return True when a comma-separated token scope string permits ``required``."""
    raw = (scopes or "").strip().lower()
    if not raw:
        return False
    parts = {item.strip() for item in raw.split(",") if item.strip()}
    if "*" in parts or "all" in parts or "admin" in parts:
        return True
    req = required.strip().lower()
    if req == "read":
        return bool(parts & {"read", "write", "create", "delete"})
    return req in parts


def verify_api_token_with_scopes(conn: Any, raw_token: str) -> dict[str, str] | None:
    """Return ``{"user_name", "scopes"}`` for an active, enabled-user, unexpired token."""
    if not raw_token or not raw_token.startswith(TOKEN_PREFIX):
        return None
    token_hash = hash_api_token(raw_token)
    row = conn.execute(
        'SELECT t.id::text AS id, t.user_name, t.scopes, t.enabled, t.expires_at, u.enabled AS user_enabled '
        'FROM "__API Token" t '
        'LEFT JOIN "__User" u ON u.name = t.user_name '
        'WHERE t.token_hash = %s',
        (token_hash,),
    ).fetchone()
    if not row:
        return None
    enabled = row["enabled"] if isinstance(row, dict) else row[3]
    if not enabled:
        return None
    user_enabled = row["user_enabled"] if isinstance(row, dict) else row[5]
    if user_enabled is not True:
        return None
    expires_at = row["expires_at"] if isinstance(row, dict) else row[4]
    if expires_at is not None and expires_at <= datetime.now(UTC):
        return None
    token_id = row["id"] if isinstance(row, dict) else row[0]
    user_name = row["user_name"] if isinstance(row, dict) else row[1]
    scopes = row["scopes"] if isinstance(row, dict) else row[2]
    try:
        conn.execute(
            'UPDATE "__API Token" SET last_used_at = now() WHERE id::text = %s',
            (token_id,),
        )
        conn.commit()
    except Exception:
        pass
    return {"user_name": str(user_name), "scopes": str(scopes or "")}


def verify_api_token(conn: Any, raw_token: str) -> str | None:
    """Return ``user_name`` for a valid, active, enabled-user, unexpired API token, else ``None``."""
    info = verify_api_token_with_scopes(conn, raw_token)
    return info["user_name"] if info else None


def revoke_api_token(conn: Any, token_id: str) -> bool:
    """Disable an API token by id."""
    cur = conn.execute(
        'UPDATE "__API Token" SET enabled = FALSE WHERE id::text = %s',
        (token_id,),
    )
    conn.commit()
    return bool(cur.rowcount and cur.rowcount > 0)
