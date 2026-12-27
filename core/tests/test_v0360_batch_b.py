"""Behavioral tests for v0.36.0 Batch B (CORE-07/08/09/10, BUG-025, DESK-10)."""

from __future__ import annotations

from pathlib import Path

import pytest

from galaxy.app_runtime.hooks import register_app_hooks
from galaxy.core.decorators import list_whitelisted_methods, resolve_whitelisted_method
from galaxy.core.timeline import compute_field_diff
from galaxy.core.worker import WorkerRegistry
from galaxy.core.workflow_runtime import (
    WorkflowDefinition,
    WorkflowTransitionError,
    available_transitions,
    validate_workflow_transition,
)
from galaxy.model.lifecycle import LifecycleRegistry


def test_core08_09_bug025_register_app_hooks_executes_real_handlers(tmp_path: Path):
    app_dir = tmp_path / "sample_app"
    app_dir.mkdir()
    (app_dir / "hooks.py").write_text(
        """
from galaxy.core.decorators import whitelist

log = []

def on_before_save(doc, ctx):
    log.append(("save", doc.get("title")))

@whitelist(methods=("GET",), allow_guest=False, permission="read")
def sample_ping(user=None):
    return {"user": user}

def run_sample_job(payload):
    return {"processed": payload.get("x", 0) * 2}

doc_events = {"Sample": {"before_save": on_before_save}}
whitelisted_methods = {"sample_app.ping": sample_ping}
job_handlers = {"sample.double": run_sample_job}
event_handlers = {"sample.evt": lambda p: log.append(("evt", p))}
""",
        encoding="utf-8",
    )

    lc = LifecycleRegistry()
    wr = WorkerRegistry()
    counts = register_app_hooks(app_dir, lifecycle_registry=lc, worker_registry=wr)
    assert counts == {
        "doc_events": 1,
        "whitelisted_methods": 1,
        "job_handlers": 1,
        "event_handlers": 1,
    }
    assert "sample_app.ping" in list_whitelisted_methods()
    fn, spec = resolve_whitelisted_method("sample_app.ping")
    assert spec.permission == "read"
    assert fn(user="ali") == {"user": "ali"}
    assert wr.get_job("sample.double")({"x": 21}) == {"processed": 42}


def test_bug025_worker_register_app_handlers():
    reg = WorkerRegistry()
    out = reg.register_app_handlers(
        jobs={"custom.sum": lambda p: {"sum": p["a"] + p["b"]}},
        events={"custom.done": lambda p: None},
    )
    assert out == {"jobs": 1, "events": 1}
    assert reg.get_job("custom.sum")({"a": 2, "b": 3}) == {"sum": 5}
    assert reg.get_event("custom.done") is not None


def test_core07_mod03_workflow_runtime_enforces_states_and_roles():
    wf = WorkflowDefinition.from_dict({
        "doctype": "Purchase Order",
        "state_field": "workflow_state",
        "initial_state": "Draft",
        "states": ["Draft", "Pending Approval", "Approved"],
        "transitions": [
            {"from_state": "Draft", "to_state": "Pending Approval", "action": "Submit", "allowed_roles": ["Buyer"]},
            {"from_state": "Pending Approval", "to_state": "Approved", "action": "Approve", "allowed_roles": ["Manager"]},
        ],
    })
    assert [t.to_state for t in available_transitions(wf, current_state="Draft", user_roles=["Buyer"])] == [
        "Pending Approval"
    ]
    assert available_transitions(wf, current_state="Draft", user_roles=["Guest"]) == []

    # Allowed
    t = validate_workflow_transition(wf, current_state="Draft", next_state="Pending Approval", user_roles=["Buyer"])
    assert t.action == "Submit"

    # Disallowed jump
    with pytest.raises(WorkflowTransitionError, match="not allowed"):
        validate_workflow_transition(wf, current_state="Draft", next_state="Approved", user_roles=["Manager"])

    # Disallowed role
    with pytest.raises(WorkflowTransitionError, match="cannot transition"):
        validate_workflow_transition(wf, current_state="Pending Approval", next_state="Approved", user_roles=["Buyer"])

    # Admin bypass
    assert validate_workflow_transition(
        wf, current_state="Pending Approval", next_state="Approved", user_roles=["Administrator"]
    ).action == "Approve"


def test_desk10_compute_field_diff_redacts_sensitive_fields():
    diff = compute_field_diff(
        {"title": "Old", "secret": "abc", "revision": 1},
        {"title": "New", "secret": "xyz", "revision": 2},
        sensitive_fields=("secret",),
    )
    assert diff == [{"field": "title", "old": "Old", "new": "New"}]
