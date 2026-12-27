"""Data masking helper for field-level privacy (ported clean-room from legacy galaxy)."""

from __future__ import annotations

from typing import Any


def mask_value(value: Any, policy: str = "partial") -> str:
    """Mask sensitive scalar values cleanly according to ``policy``."""
    if value is None:
        return ""
    s = str(value)
    if not s:
        return ""
    p = (policy or "partial").strip().lower()
    if p == "full":
        return "••••••"
    if p == "email" and "@" in s:
        local, domain = s.split("@", 1)
        if len(local) <= 1:
            return f"•@{domain}"
        return f"{local[0]}{'•' * min(len(local) - 1, 5)}@{domain}"
    if p == "phone":
        digits = "".join(c for c in s if c.isdigit())
        if len(digits) <= 4:
            return "•" * len(s)
        return f"{digits[:4]}{'•' * max(2, len(digits) - 7)}{digits[-3:]}"
    # Default partial masking
    if len(s) <= 2:
        return "•" * len(s)
    if len(s) <= 5:
        return f"{s[0]}{'•' * (len(s) - 2)}{s[-1]}"
    return f"{s[:2]}{'•' * min(len(s) - 4, 6)}{s[-2:]}"
