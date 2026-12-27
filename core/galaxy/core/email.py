"""Pure-core Email Queue & Template helpers (MOD-04).

Zero web/framework imports. Safe template rendering (no eval/exec).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


@dataclass(frozen=True)
class EmailMessage:
    recipient: str
    subject: str
    body: str
    sender: str | None = None
    reference_doctype: str | None = None
    reference_name: str | None = None


def render_email_template(template: str, context: dict[str, Any]) -> str:
    """Safely substitute ``{key}`` placeholders without executing arbitrary code."""
    return str(template).format_map(_SafeDict({k: "" if v is None else str(v) for k, v in context.items()}))


def enqueue_email(conn: Any, msg: EmailMessage) -> dict[str, Any]:
    """Persist an outbound email in ``__Email Queue`` for background worker delivery."""
    if not msg.recipient or "@" not in msg.recipient:
        raise ValueError(f"Invalid recipient email: {msg.recipient!r}")
    if not msg.subject.strip():
        raise ValueError("Email subject is required")
    eid = str(uuid.uuid4())
    conn.execute(
        'INSERT INTO "__Email Queue" '
        '(id, name, recipient, sender, subject, body, reference_doctype, reference_name, status) '
        'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)',
        (
            eid,
            f"EML-{eid[:12]}",
            msg.recipient.strip(),
            msg.sender,
            msg.subject.strip(),
            msg.body,
            msg.reference_doctype,
            msg.reference_name,
            "queued",
        ),
    )
    conn.commit()
    return {"id": eid, "recipient": msg.recipient.strip(), "status": "queued"}
