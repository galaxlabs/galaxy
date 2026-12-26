"""Controller classes for DocType behavior (Phase 3).

Philosophical equivalent of Frappe's per-DocType controller classes.
Each DocType can have an associated Python class with lifecycle methods.
Documents remain immutable; behavior is layered through controllers.

Usage:
    from galaxy.model.controller import Controller, register

    class CustomerController(Controller):
        doctype = "Customer"

        def validate(self, doc, ctx):
            if not doc.get("email"):
                raise ValueError("Customer email is required")

        def on_update(self, doc, ctx):
            # Custom behavior after update
            pass

    register(CustomerController)
"""

from __future__ import annotations

from typing import Any

from galaxy.model.lifecycle import lifecycle


class Controller:
    """Base class for DocType controllers.

    Subclass and set `doctype` to register lifecycle methods.
    All methods receive (doc: dict, ctx: dict) and may raise
    to halt the lifecycle.
    """

    doctype: str | None = None

    def validate(self, doc: dict[str, Any], ctx: dict[str, Any]) -> None:
        """Called during validate lifecycle event."""

    def before_insert(self, doc: dict[str, Any], ctx: dict[str, Any]) -> None:
        """Called before a new document is inserted."""

    def after_insert(self, doc: dict[str, Any], ctx: dict[str, Any]) -> None:
        """Called after a new document is inserted."""

    def before_save(self, doc: dict[str, Any], ctx: dict[str, Any]) -> None:
        """Called before any document save (insert or update)."""

    def after_save(self, doc: dict[str, Any], ctx: dict[str, Any]) -> None:
        """Called after any document save."""

    def before_update(self, doc: dict[str, Any], ctx: dict[str, Any]) -> None:
        """Called before an existing document is updated."""

    def after_update(self, doc: dict[str, Any], ctx: dict[str, Any]) -> None:
        """Called after an existing document is updated."""

    def on_update(self, doc: dict[str, Any], ctx: dict[str, Any]) -> None:
        """Called after update, before after_save. Frappe-compatible."""

    def before_delete(self, doc: dict[str, Any], ctx: dict[str, Any]) -> None:
        """Called before a document is deleted."""

    def after_delete(self, doc: dict[str, Any], ctx: dict[str, Any]) -> None:
        """Called after a document is deleted."""


# Global controller registry
_controllers: dict[str, type[Controller]] = {}


def register(controller_class: type[Controller]) -> type[Controller]:
    """Register a controller class for its doctype.

    Can be used as a decorator:

        @register
        class CustomerController(Controller):
            doctype = "Customer"
    """
    doctype = getattr(controller_class, "doctype", None)
    if not doctype:
        raise ValueError(f"Controller {controller_class.__name__} must set doctype")
    _controllers[doctype] = controller_class
    _bind_controller(doctype, controller_class)
    return controller_class


def get_controller(doctype: str) -> type[Controller] | None:
    """Get the registered controller for a DocType."""
    return _controllers.get(doctype)


def clear_registry() -> None:
    """Clear all registered controllers (for testing)."""
    _controllers.clear()


def _bind_controller(doctype: str, controller_class: type[Controller]) -> None:
    """Bind controller methods to lifecycle hooks."""
    instance = controller_class()

    for event in (
        "validate", "before_insert", "after_insert",
        "before_save", "after_save", "before_update",
        "after_update", "on_update", "before_delete", "after_delete",
    ):
        method = getattr(instance, event, None)
        if method is not None:
            lifecycle.register(event, doctype, method)


__all__ = ["Controller", "clear_registry", "get_controller", "register"]
