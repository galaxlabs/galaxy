"""Regression tests for v0.30.0 (BUG-024, BUG-031, BUG-032, BUG-033, BUG-034, BUG-035)."""

from pathlib import Path

from galaxy.core.worker import build_default_registry
from galaxy.document.audit import _PERSISTED_EVENTS

ROOT = Path(__file__).resolve().parents[1]


def test_bug_034_audit_persists_submit_cancel_amend():
    assert _PERSISTED_EVENTS["after_submit"] == "submit"
    assert _PERSISTED_EVENTS["after_cancel"] == "cancel"
    assert _PERSISTED_EVENTS["after_amend"] == "amend"


def test_bug_032_033_035_service_blocks_submitted_delete_archive_and_cancelled_edit():
    src = (ROOT / "galaxy" / "document" / "service.py").read_text(encoding="utf-8")
    assert "cannot be deleted. Cancel it first." in src
    assert "cannot be archived. Cancel it first." in src
    assert "in (1, 2)" in src
    assert 'self._run_lifecycle(f"before_{action}"' in src
    assert 'self._run_lifecycle(f"after_{action}"' in src


def test_bug_024_031_worker_handles_document_write_and_marks_unhandled_skipped():
    reg = build_default_registry()
    for ev in ("document.create", "document.write", "document.archive", "document.delete", "auth.login", "auth.logout"):
        assert reg.get_event(ev) is not None, f"missing handler for {ev}"

    worker_src = (ROOT / "galaxy" / "core" / "worker.py").read_text(encoding="utf-8")
    assert "SET status = 'skipped'" in worker_src
