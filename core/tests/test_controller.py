"""Controller classes tests (Phase 3)."""

from __future__ import annotations

import pytest
from galaxy.model.lifecycle import lifecycle

from galaxy.model.controller import (
    Controller,
    clear_registry,
    get_controller,
    register,
)


@pytest.fixture(autouse=True)
def clean_controllers():
    lifecycle.clear()
    clear_registry()
    yield
    lifecycle.clear()
    clear_registry()


def test_register_controller():
    class TestCustomer(Controller):
        doctype = "TestCustomer"

    register(TestCustomer)
    assert get_controller("TestCustomer") is TestCustomer


def test_register_decorator():
    @register
    class TestSupplier(Controller):
        doctype = "TestSupplier"

    assert get_controller("TestSupplier") is TestSupplier


def test_controller_without_doctype_raises():
    class BadController(Controller):
        pass

    with pytest.raises(ValueError, match="must set doctype"):
        register(BadController)


def test_controller_methods_bound_to_lifecycle():
    called = []

    class TestOrder(Controller):
        doctype = "TestOrder"

        def validate(self, doc, ctx):
            called.append("validate")

        def before_insert(self, doc, ctx):
            called.append("before_insert")

        def on_update(self, doc, ctx):
            called.append("on_update")

    register(TestOrder)

    lifecycle.run("validate", "TestOrder", {})
    assert "validate" in called

    lifecycle.run("before_insert", "TestOrder", {})
    assert "before_insert" in called

    lifecycle.run("on_update", "TestOrder", {})
    assert "on_update" in called


def test_controller_validation_can_halt_lifecycle():
    class StrictCustomer(Controller):
        doctype = "StrictCustomer"

        def validate(self, doc, ctx):
            if not doc.get("name"):
                raise ValueError("Name is required")

    register(StrictCustomer)

    with pytest.raises(Exception, match="Name is required"):
        lifecycle.run("validate", "StrictCustomer", {})


def test_controller_receives_doc_and_context():
    received = {}

    class TrackedItem(Controller):
        doctype = "TrackedItem"

        def before_save(self, doc, ctx):
            received["doc"] = doc
            received["ctx"] = ctx

    register(TrackedItem)

    test_doc = {"name": "Item-001", "qty": 10}
    test_ctx = {"principal": "Administrator", "request_id": "req-123"}
    lifecycle.run("before_save", "TrackedItem", test_doc, test_ctx)

    assert received["doc"] == test_doc
    assert received["ctx"]["principal"] == "Administrator"


def test_multiple_controllers_isolated():
    calls = {"a": 0, "b": 0}

    class ControllerA(Controller):
        doctype = "DocA"

        def validate(self, doc, ctx):
            calls["a"] += 1

    class ControllerB(Controller):
        doctype = "DocB"

        def validate(self, doc, ctx):
            calls["b"] += 1

    register(ControllerA)
    register(ControllerB)

    lifecycle.run("validate", "DocA", {})
    assert calls == {"a": 1, "b": 0}

    lifecycle.run("validate", "DocB", {})
    assert calls == {"a": 1, "b": 1}


def test_controller_without_methods_is_noop():
    class EmptyController(Controller):
        doctype = "EmptyDoc"

    register(EmptyController)
    # Should not raise
    lifecycle.run("validate", "EmptyDoc", {})
    lifecycle.run("before_save", "EmptyDoc", {})
    lifecycle.run("on_update", "EmptyDoc", {})
