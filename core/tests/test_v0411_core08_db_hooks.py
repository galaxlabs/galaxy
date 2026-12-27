"""Tests for v0.41.1 CORE-08 DB-backed hook discovery and BUG-053 error logging."""

from __future__ import annotations

import logging
from pathlib import Path

from galaxy.app_runtime.hooks import discover_and_register_site_hooks, installed_app_source_paths
from galaxy.core.worker import build_default_registry
from galaxy.model.lifecycle import LifecycleRegistry


class _FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _FakeConn:
    def __init__(self, rows):
        self._rows = rows
        self.queries: list[str] = []

    def execute(self, sql, params=None):
        self.queries.append(sql)
        return _FakeCursor(self._rows)


def test_v0411_installed_app_source_paths_queries_enabled_installed_only(tmp_path: Path):
    app_dir = tmp_path / "fleet_app"
    app_dir.mkdir()
    conn = _FakeConn([("fleet_app", str(app_dir))])

    rows = installed_app_source_paths(conn)
    assert rows == [("fleet_app", app_dir)]
    assert '"__Installed Application"' in conn.queries[0]
    assert "ia.enabled = TRUE" in conn.queries[0]
    assert "ia.status = 'installed'" in conn.queries[0]
    assert "a.enabled = TRUE" in conn.queries[0]


def test_v0411_discover_hooks_skips_uninstalled_and_logs_broken_hooks(tmp_path: Path, caplog):
    good_app = tmp_path / "good_app"
    good_app.mkdir()
    (good_app / "hooks.py").write_text(
        """
from galaxy.core.decorators import whitelist

def stamp(doc, ctx):
    doc["via_db_hook"] = True

def run_job(payload):
    return {"ran": payload.get("x")}

@whitelist(methods=("GET",), permission="read")
def hello():
    return {"ok": True}

doc_events = {"Vehicle": {"before_save": stamp}}
whitelisted_methods = {"good_app.hello": hello}
job_handlers = {"good_app.job": run_job}
""",
        encoding="utf-8",
    )

    broken_app = tmp_path / "broken_app"
    broken_app.mkdir()
    (broken_app / "hooks.py").write_text("raise RuntimeError('boom')\n", encoding="utf-8")

    # Only good_app and broken_app are in DB; an uninstalled folder on disk must NOT load
    uninstalled = tmp_path / "uninstalled_app"
    uninstalled.mkdir()
    (uninstalled / "hooks.py").write_text(
        "doc_events = {'Vehicle': {'before_save': lambda d, c: d.__setitem__('evil', True)}}\n",
        encoding="utf-8",
    )

    conn = _FakeConn([
        ("good_app", str(good_app)),
        ("broken_app", str(broken_app)),
    ])
    reg = LifecycleRegistry()
    with caplog.at_level(logging.ERROR):
        counts = discover_and_register_site_hooks(object(), conn=conn, lifecycle_registry=reg, force=True)

    assert counts["doc_events"] == 1
    assert counts["whitelisted_methods"] == 1
    assert "Failed to load app hooks" in caplog.text

    doc = {}
    reg.run("before_save", "Vehicle", doc)
    assert doc == {"via_db_hook": True}
    assert "evil" not in doc

    worker_reg = build_default_registry(conn=conn)
    assert worker_reg.get_job("good_app.job")({"x": 7}) == {"ran": 7}
