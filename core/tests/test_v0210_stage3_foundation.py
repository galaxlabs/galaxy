"""Tests for v0.21.0 Stage 3 foundation (lifecycle, timeline, pagination, worker)."""

from __future__ import annotations

import pytest

from galaxy.core.lifecycle_actions import LifecycleTransitionError, plan_lifecycle_transition
from galaxy.core.pagination import compute_pagination
from galaxy.core.timeline import TimelineEntry, build_timeline, compute_field_diff
from galaxy.core.worker import build_default_registry


def test_submit_cancel_amend_lifecycle_transitions():
    # Submit draft -> submitted
    sub = plan_lifecycle_transition("submit", {"name": "INV-1", "docstatus": 0}, is_submittable=True)
    assert sub.target_docstatus == 1 and sub.lifecycle_state == "submitted"

    # Cancel submitted -> cancelled
    can = plan_lifecycle_transition("cancel", {"name": "INV-1", "docstatus": 1}, is_submittable=True)
    assert can.target_docstatus == 2 and can.lifecycle_state == "cancelled"

    # Amend cancelled -> draft seed
    amd = plan_lifecycle_transition("amend", {"name": "INV-1", "docstatus": 2}, is_submittable=True)
    assert amd.target_docstatus == 0 and amd.payload["amended_from"] == "INV-1"

    # Invalid transitions rejected
    with pytest.raises(LifecycleTransitionError):
        plan_lifecycle_transition("submit", {"name": "INV-1", "docstatus": 1}, is_submittable=True)
    with pytest.raises(LifecycleTransitionError):
        plan_lifecycle_transition("submit", {"name": "INV-1", "docstatus": 0}, is_submittable=False)


def test_timeline_diff_redacts_sensitive_fields_and_sorts():
    diff = compute_field_diff(
        {"title": "Old", "api_secret": "aaa", "revision": 1},
        {"title": "New", "api_secret": "bbb", "revision": 2},
        sensitive_fields=("api_secret",),
    )
    assert diff == [{"field": "title", "old": "Old", "new": "New"}]

    entries = build_timeline([
        TimelineEntry("comment", "alice", "2026-12-27T10:00:00Z", "First", {}),
        TimelineEntry("version", "bob", "2026-12-27T11:00:00Z", "Updated title", {}),
    ])
    assert entries[0]["actor"] == "bob"
    assert entries[1]["actor"] == "alice"


def test_pagination_bounds_and_metadata():
    p = compute_pagination(page=2, limit=50, total=230)
    assert p.page == 2 and p.offset == 50 and p.total_pages == 5
    assert p.has_prev is True and p.has_next is True

    p_clamped = compute_pagination(page=99, limit=5000, total=10, max_limit=200)
    assert p_clamped.page == 1 and p_clamped.limit == 200 and p_clamped.has_next is False


def test_worker_default_registry_has_builtin_handlers():
    reg = build_default_registry()
    assert reg.get_job("noop") is not None
    assert reg.get_job("audit_ping") is not None
    assert reg.get_event("document.created") is not None
    assert reg.get_job("noop")({}) == {"status": "ok"}
