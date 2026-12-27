"""Audit hook boundary for document lifecycle events."""

from __future__ import annotations

from typing import Any, Protocol


class AuditHook(Protocol):
    def record(self, event: str, **details: Any) -> None: ...


class NoOpAuditHook:
    def record(self, event: str, **details: Any) -> None:
        del event, details


_PERSISTED_EVENTS = {
    "after_create": "create",
    "after_update": "write",
    "after_archive": "archive",
    "after_delete": "delete",
    "after_submit": "submit",
    "after_cancel": "cancel",
    "after_amend": "amend",
}


class PersistentAuditHook:
    """Transactional audit + outbox hook writing ``__Audit Log`` and ``__Event Outbox``.

    Records only post-write ``after_*`` lifecycle events inside the active
    transaction (``commit=False``) and never stores document field payloads
    so sensitive values cannot leak into audit or event tables.
    """

    def __init__(self, conn: Any, *, site_key: str) -> None:
        from galaxy.core.runtime_services import AuditService, EventOutboxService

        self._audit = AuditService(conn, site_key=site_key)
        self._outbox = EventOutboxService(conn)

    def record(self, event: str, **details: Any) -> None:
        action = _PERSISTED_EVENTS.get(event)
        if not action:
            return
        context = details.get("context")
        document = details.get("document")
        actor = getattr(context, "principal", None) or "system"
        request_id = getattr(context, "request_id", None)
        doctype = getattr(document, "doctype", None)
        docname = getattr(document, "name", None) or (
            str(getattr(document, "id", "")) or None
        )
        payload: dict[str, Any] = {"event": event}
        if request_id:
            payload["request_id"] = request_id
        self._audit.append(
            actor=actor,
            action=action,
            doctype=doctype,
            docname=docname,
            payload=payload,
            commit=False,
        )
        self._outbox.publish(
            event_type=f"document.{action}",
            actor=actor,
            aggregate_doctype=doctype,
            aggregate_id=docname,
            payload=payload,
            commit=False,
        )
