"""Lifecycle hooks tests (Phase 2)."""

from __future__ import annotations

import pytest
from galaxy.model.lifecycle import (
    LIFECYCLE_EVENTS,
    LifecycleHookError,
    LifecycleRegistry,
    lifecycle,
)


def test_valid_events():
    assert "before_save" in LIFECYCLE_EVENTS
    assert "after_insert" in LIFECYCLE_EVENTS
    assert "on_update" in LIFECYCLE_EVENTS
    assert "validate" in LIFECYCLE_EVENTS


def test_register_and_run_hook():
    registry = LifecycleRegistry()
    called = []

    @registry.on("before_save", "Customer")
    def validate_email(doc, ctx):
        called.append(("before_save", doc.get("email")))

    registry.run("before_save", "Customer", {"email": "test@example.com"})
    assert called == [("before_save", "test@example.com")]


def test_global_hook_runs_for_all_doctypes():
    registry = LifecycleRegistry()
    called = []

    @registry.on("validate", None)
    def global_validate(doc, ctx):
        called.append(("global", ctx.get("doctype")))

    registry.run("validate", "Customer", {}, {"doctype": "Customer"})
    registry.run("validate", "Supplier", {}, {"doctype": "Supplier"})
    assert called == [("global", "Customer"), ("global", "Supplier")]


def test_hook_order_global_first():
    registry = LifecycleRegistry()
    called = []

    @registry.on("before_save", "Customer")
    def specific(doc, ctx):
        called.append("specific")

    @registry.on("before_save", None)
    def global_hook(doc, ctx):
        called.append("global")

    registry.run("before_save", "Customer", {})
    assert called == ["global", "specific"]


def test_invalid_event_raises():
    with pytest.raises(LifecycleHookError, match="Unknown lifecycle event"):
        lifecycle.run("invalid_event", "Customer", {})


def test_hook_exception_wrapped():
    registry = LifecycleRegistry()

    @registry.on("before_save", "Customer")
    def failing_hook(doc, ctx):
        raise ValueError("test error")

    with pytest.raises(LifecycleHookError, match="failing_hook"):
        registry.run("before_save", "Customer", {})


def test_list_hooks():
    registry = LifecycleRegistry()

    @registry.on("before_save", "Customer")
    def hook1(doc, ctx):
        pass

    @registry.on("after_insert", None)
    def hook2(doc, ctx):
        pass

    hooks = registry.list_hooks()
    assert "Customer.before_save" in hooks
    assert "global.after_insert" in hooks


def test_clear_hooks():
    registry = LifecycleRegistry()

    @registry.on("before_save", "Customer")
    def hook1(doc, ctx):
        pass

    registry.clear("Customer")
    assert registry.list_hooks() == {}


def test_register_without_decorator():
    registry = LifecycleRegistry()
    called = []

    def my_hook(doc, ctx):
        called.append(True)

    registry.register("after_insert", "Customer", my_hook)
    registry.run("after_insert", "Customer", {})
    assert called == [True]
