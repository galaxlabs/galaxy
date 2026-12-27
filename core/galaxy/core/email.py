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


def smtp_configured() -> bool:
    import os

    return bool((os.environ.get("GALAXY_SMTP_HOST") or "").strip())


def send_email_smtp(msg: dict[str, Any]) -> None:
    """Send a single email dict using ``GALAXY_SMTP_*`` environment settings."""
    import os
    import smtplib
    from email.message import EmailMessage as MimeEmail

    host = (os.environ.get("GALAXY_SMTP_HOST") or "").strip()
    if not host:
        raise RuntimeError("GALAXY_SMTP_HOST is not configured")
    port = int(os.environ.get("GALAXY_SMTP_PORT") or "587")
    user = os.environ.get("GALAXY_SMTP_USER") or ""
    password = os.environ.get("GALAXY_SMTP_PASSWORD") or ""
    sender = msg.get("sender") or os.environ.get("GALAXY_SMTP_FROM") or user or "noreply@localhost"
    use_tls = (os.environ.get("GALAXY_SMTP_TLS") or "1").strip().lower() not in {"0", "false", "no"}

    mime = MimeEmail()
    mime["From"] = sender
    mime["To"] = str(msg["recipient"])
    mime["Subject"] = str(msg["subject"])
    mime.set_content(str(msg.get("body") or ""))

    with smtplib.SMTP(host, port, timeout=15) as smtp:
        if use_tls:
            smtp.starttls()
        if user and password:
            smtp.login(user, password)
        smtp.send_message(mime)


def drain_email_queue(
    conn: Any,
    *,
    limit: int = 10,
    sender_fn: Any = None,
) -> dict[str, int]:
    """Claim and send queued emails from ``__Email Queue`` with retry/backoff."""
    deliver = sender_fn or send_email_smtp
    if sender_fn is None and not smtp_configured():
        return {"claimed": 0, "sent": 0, "retried": 0, "failed": 0, "skipped_unconfigured": 1}

    rows = conn.execute(
        """
        SELECT id::text AS id, recipient, sender, subject, body, attempts, max_attempts
        FROM "__Email Queue"
        WHERE status = 'queued'
          AND attempts < max_attempts
        ORDER BY created_at ASC
        FOR UPDATE SKIP LOCKED
        LIMIT %s
        """,
        (max(1, limit),),
    ).fetchall()
    if not rows:
        conn.commit()
        return {"claimed": 0, "sent": 0, "retried": 0, "failed": 0}

    sent = retried = failed = 0
    for row in rows:
        item = dict(row) if isinstance(row, dict) else {
            "id": row[0], "recipient": row[1], "sender": row[2],
            "subject": row[3], "body": row[4], "attempts": row[5], "max_attempts": row[6],
        }
        eid = item["id"]
        try:
            deliver(item)
            conn.execute(
                """
                UPDATE "__Email Queue"
                SET status = 'sent',
                    sent_at = now(),
                    attempts = attempts + 1,
                    last_error = NULL
                WHERE id = %s
                """,
                (eid,),
            )
            sent += 1
        except Exception as exc:
            next_attempts = int(item.get("attempts") or 0) + 1
            max_attempts = int(item.get("max_attempts") or 3)
            new_status = "failed" if next_attempts >= max_attempts else "queued"
            conn.execute(
                """
                UPDATE "__Email Queue"
                SET attempts = %s,
                    status = %s,
                    last_error = %s
                WHERE id = %s
                """,
                (next_attempts, new_status, str(exc)[:500], eid),
            )
            if new_status == "failed":
                failed += 1
            else:
                retried += 1
    conn.commit()
    return {"claimed": len(rows), "sent": sent, "retried": retried, "failed": failed}
