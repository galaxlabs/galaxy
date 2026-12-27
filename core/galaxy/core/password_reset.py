"""Stateless HMAC-SHA256 Password Reset Token helpers (DESK-20).

Zero plaintext passwords stored. Tokens expire automatically and are verified
in constant time using ``hmac.compare_digest``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any


def _sign(payload_b64: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).hexdigest()


def create_reset_token(
    user_name: str,
    *,
    secret: str,
    ttl_seconds: int = 3600,
    now: int | None = None,
) -> str:
    """Create a signed, expiring password reset token for ``user_name``."""
    if not user_name or not secret:
        raise ValueError("user_name and secret are required")
    issued = int(time.time() if now is None else now)
    payload = {"u": user_name, "exp": issued + max(60, int(ttl_seconds))}
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = _sign(b64, secret)
    return f"{b64}.{sig}"


def verify_reset_token(
    token: str,
    *,
    secret: str,
    now: int | None = None,
) -> str | None:
    """Return ``user_name`` for a valid unexpired reset token, else ``None``."""
    if not token or "." not in token or not secret:
        return None
    b64, _, sig = token.partition(".")
    expected = _sign(b64, secret)
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        padded = b64 + "=" * (-len(b64) % 4)
        payload: dict[str, Any] = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        exp = int(payload["exp"])
        user = str(payload["u"])
    except Exception:
        return None
    current = int(time.time() if now is None else now)
    if current > exp or not user:
        return None
    return user
