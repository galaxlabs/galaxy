"""Lifecycle hooks for DocType events (Phase 2).

Philosophical equivalent of Frappe's `doc_events` hooks.
Apps register handlers for lifecycle events without modifying core code.

Usage:
    from galaxy.model.lifecycle import lifecycle

    @lifecycle.on("before_save", "Customer")
    def validate_customer_email(doc, context):
        if not doc.get("email"):
            raise ValidationError("Customer email is required")

    @lifecycle.on("after_insert", "Customer")
    def send_welcome_email(doc, context):
        # Send welcome email after customer is created
        pass
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from typing import Any

# Valid lifecycle events
LIFECYCLE_EVENTS = frozenset({
    "before_insert",
    "after_insert",
    "before_save",
    "after_save",
    "before_update",
    "after_update",
    "before_delete",
    "after_delete",
    "before_submit",
    "after_submit",
    "before_cancel",
    "after_cancel",
    "on_update",
    "validate",
})


class LifecycleHookError(ValueError):
    pass


class LifecycleRegistry:
    """Registry for DocType lifecycle hooks."""

    def __init__(self):
        self._hooks: dict[str, dict[str, list[Callable]]] = defaultdict(
            lambda: defaultdict(list)
        )
        self._global_hooks: dict[str, list[Callable]] = defaultdict(list)

    def on(self, event: str, doctype: str | None = None):
        """Decorator to register a lifecycle hook.

        Args:
            event: Lifecycle event name (e.g., "before_save", "after_insert")
            doctype: DocType name to hook into, or None for global hooks

        Returns:
            Decorator function

        Raises:
            LifecycleHookError: If event name is invalid
        """
        if event not in LIFECYCLE_EVENTS:
            raise LifecycleHookError(
                f"Unknown lifecycle event {event!r}. "
                f"Valid events: {sorted(LIFECYCLE_EVENTS)}"
            )

        def decorator(func: Callable) -> Callable:
            if doctype:
                self._hooks[doctype][event].append(func)
            else:
                self._global_hooks[event].append(func)
            return func

        return decorator

    def register(self, event: str, doctype: str | None, func: Callable) -> None:
        """Register a hook without decorator syntax."""
        if event not in LIFECYCLE_EVENTS:
            raise LifecycleHookError(
                f"Unknown lifecycle event {event!r}. "
                f"Valid events: {sorted(LIFECYCLE_EVENTS)}"
            )
        if doctype:
            self._hooks[doctype][event].append(func)
        else:
            self._global_hooks[event].append(func)

    def unregister(self, event: str, doctype: str | None, func: Callable) -> bool:
        """Remove a previously registered hook callable (BUG-067)."""
        bucket = self._hooks.get(doctype, {}).get(event, []) if doctype else self._global_hooks.get(event, [])
        try:
            bucket.remove(func)
            return True
        except ValueError:
            return False

    def run(self, event: str, doctype: str, doc: dict[str, Any],
            context: dict[str, Any] | None = None) -> None:
        """Run all hooks for an event.

        Args:
            event: Lifecycle event name
            doctype: DocType being processed
            doc: Document data (mutable dict)
            context: Optional context dict (principal, request_id, etc.)

        Raises:
            LifecycleHookError: If a hook raises an exception
        """
        if event not in LIFECYCLE_EVENTS:
            raise LifecycleHookError(f"Unknown lifecycle event {event!r}")

        ctx = context or {}
        ctx["event"] = event
        ctx["doctype"] = doctype

        # Run global hooks first
        for hook in self._global_hooks.get(event, []):
            try:
                hook(doc, ctx)
            except Exception as exc:
                raise LifecycleHookError(
                    f"Global hook {hook.__name__} failed for {event}: {exc}"
                ) from exc

        # Run doctype-specific hooks
        for hook in self._hooks.get(doctype, {}).get(event, []):
            try:
                hook(doc, ctx)
            except Exception as exc:
                raise LifecycleHookError(
                    f"Hook {hook.__name__} failed for {event} on {doctype}: {exc}"
                ) from exc

    def list_hooks(self, doctype: str | None = None) -> dict[str, list[str]]:
        """List registered hooks for debugging."""
        result: dict[str, list[str]] = {}
        if doctype:
            for event, hooks in self._hooks.get(doctype, {}).items():
                result[event] = [h.__name__ for h in hooks]
        else:
            for dt, events in self._hooks.items():
                for event, hooks in events.items():
                    key = f"{dt}.{event}"
                    result[key] = [h.__name__ for h in hooks]
        for event, hooks in self._global_hooks.items():
            key = f"global.{event}"
            result[key] = [h.__name__ for h in hooks]
        return result

    def clear(self, doctype: str | None = None) -> None:
        """Clear hooks for testing."""
        if doctype:
            self._hooks.pop(doctype, None)
        else:
            self._hooks.clear()
            self._global_hooks.clear()


# Global lifecycle registry
lifecycle = LifecycleRegistry()

__all__ = ["LIFECYCLE_EVENTS", "LifecycleHookError", "LifecycleRegistry", "lifecycle"]
