"""Regression tests for v0.32.0 (CORE-09, DESK-11/PUB-10, CORE-11)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from galaxy.core.decorators import (
    list_whitelisted_methods,
    register_whitelisted_method,
    resolve_whitelisted_method,
    whitelist,
)
from galaxy.core.scheduler import SchedulerRegistry, build_default_scheduler

ROOT = Path(__file__).resolve().parents[1]


def test_core_09_whitelist_registry_and_route():
    assert "galaxy.ping" in list_whitelisted_methods()
    fn, spec = resolve_whitelisted_method("galaxy.ping")
    assert spec.methods == ("GET",)
    assert fn()["pong"] is True

    @whitelist(methods=("POST",), allow_guest=False, permission="write")
    def _sample(x=1):
        return {"x": x}

    register_whitelisted_method("test.sample", _sample)
    assert resolve_whitelisted_method("test.sample")[0](x=7) == {"x": 7}

    init_py = (ROOT / "galaxy" / "web" / "__init__.py").read_text(encoding="utf-8")
    assert "method_api.invoke_method" in init_py


def test_desk_11_pub_10_file_uploader_ui_present():
    controls = (ROOT / "galaxy" / "web" / "templates" / "desk" / "_controls.html").read_text(encoding="utf-8")
    assert "data-file-uploader" in controls
    assert 'type="file"' in controls
    assert "data-file-upload-btn" in controls

    js = (ROOT / "galaxy" / "static" / "desk-form.js").read_text(encoding="utf-8")
    assert "/api/v1/files/upload" in js
    assert "FormData" in js


def test_core_11_scheduler_runs_due_tasks_once_per_interval():
    calls = []
    sched = SchedulerRegistry()
    sched.register("job.a", interval_seconds=60, handler=lambda: calls.append("a"))
    t0 = datetime(2026, 12, 27, 19, 0, 0, tzinfo=UTC)
    assert sched.run_due(t0)["executed"] == ["job.a"]
    assert sched.run_due(t0 + timedelta(seconds=30))["executed"] == []
    assert sched.run_due(t0 + timedelta(seconds=61))["executed"] == ["job.a"]
    assert len(calls) == 2

    default_sched = build_default_scheduler()
    assert len(default_sched.due_tasks(t0)) == 2
