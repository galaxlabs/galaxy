"""Behavioral tests for v0.39.0 Batch E (DESK-08/09/12/13, MOD-08, PUB-07)."""

from __future__ import annotations

from galaxy.core.notifications import build_assignment_notification, normalize_tags
from galaxy.core.webhooks import sign_webhook_payload, verify_webhook_signature
from galaxy.core.workspace import (
    NumberCard,
    WorkspaceDefinition,
    WorkspaceShortcut,
    filter_workspace_for_roles,
)


def test_desk08_09_workspace_filters_shortcuts_by_role():
    ws = WorkspaceDefinition(
        name="home",
        module="Core",
        title="Home",
        cards=(NumberCard("books", "Books", "Library Book"),),
        shortcuts=(
            WorkspaceShortcut("Records", "/records"),
            WorkspaceShortcut("Settings", "/setup", allowed_roles=("System Manager",)),
        ),
    )
    guest_ws = filter_workspace_for_roles(ws, ["Reader"])
    assert [s.label for s in guest_ws.shortcuts] == ["Records"]
    admin_ws = filter_workspace_for_roles(ws, ["Administrator"])
    assert [s.label for s in admin_ws.shortcuts] == ["Records", "Settings"]


def test_desk12_13_assignment_notification_and_tags():
    assignment, note = build_assignment_notification(
        reference_doctype="Library Book",
        reference_name="BK-001",
        assigned_to="ali",
        assigned_by="Administrator",
        note="Review OCR",
    )
    assert assignment.status == "open"
    assert note.recipient == "ali"
    assert note.read is False
    assert "BK-001" in note.title
    assert normalize_tags([" Urdu ", "tibb", "URDU", ""]) == ["tibb", "urdu"]


def test_mod08_webhook_hmac_sign_and_verify():
    body, sig = sign_webhook_payload({"event": "document.submit", "id": "1"}, secret="whsec_test")
    assert sig.startswith("sha256=")
    assert verify_webhook_signature(body, sig, secret="whsec_test") is True
    assert verify_webhook_signature(body, sig, secret="wrong") is False
    assert verify_webhook_signature(body + b"x", sig, secret="whsec_test") is False
