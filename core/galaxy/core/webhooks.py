"""Pure-core HMAC-SHA256 Signed Outgoing Webhooks (MOD-08)."""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class WebhookSubscription:
    name: str
    event_type: str
    target_url: str
    secret: str
    enabled: bool = True


def sign_webhook_payload(payload: dict[str, Any], *, secret: str) -> tuple[bytes, str]:
    """Serialize ``payload`` canonically and return ``(body_bytes, sha256_hex_signature)``."""
    if not secret:
        raise ValueError("Webhook secret is required")
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return body, f"sha256={sig}"


def verify_webhook_signature(body: bytes, signature_header: str, *, secret: str) -> bool:
    """Verify an incoming/outgoing webhook HMAC-SHA256 signature in constant time."""
    if not secret or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature_header, expected)
