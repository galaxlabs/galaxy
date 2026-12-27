"""Behavioral tests for v0.35.0 Batch A (MOD-01, BUG-041, BUG-038, CORE-11, MOD-04, PUB-12)."""

from __future__ import annotations

import tarfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from galaxy.bootstrap.kernel import KERNEL_MIGRATIONS
from galaxy.core.backup import _extract_site_files_safely, restore_site
from galaxy.core.email import drain_email_queue
from galaxy.core.metadata import CORE_METADATA
from galaxy.core.scheduler import SchedulerRegistry, run_due_persistent
from galaxy.web.templating import _env, current_lang


def test_mod01_core_doctypes_registered():
    names = {dt["name"] for dt in CORE_METADATA["doctypes"]}
    for required in ("Comment", "API Token", "Error Log", "Email Queue"):
        assert required in names, f"missing Core DocType {required}"


def test_core11_kernel_v19_and_persistent_scheduler():
    assert KERNEL_MIGRATIONS[-1][0] >= 19
    calls = []
    reg = SchedulerRegistry()
    reg.register("test.job", interval_seconds=3600, handler=lambda: calls.append(1))
    conn = MagicMock()
    # First run: no prior row, advisory lock acquired
    conn.execute.return_value.fetchone.side_effect = [None, {"locked": True}]
    res = run_due_persistent(conn, reg)
    assert res["executed"] == ["test.job"]
    assert calls == [1]


def test_bug038_restore_rejects_missing_sha256(tmp_path: Path):
    sql = tmp_path / "dump.sql"
    sql.write_text("-- backup", encoding="utf-8")
    cfg = MagicMock()
    cfg.path = tmp_path / "site_config.json"
    cfg.site_name = "test.local"
    with pytest.raises(ValueError, match="SHA-256 manifest missing"):
        restore_site(cfg, sql, verify_sha256=True)


def test_bug038_extract_blocks_path_traversal(tmp_path: Path):
    tar_path = tmp_path / "bad.tar.gz"
    evil = tmp_path / "evil.txt"
    evil.write_text("x", encoding="utf-8")
    with tarfile.open(tar_path, "w:gz") as tar:
        tar.add(evil, arcname="../escape.txt")
    with pytest.raises(ValueError, match="Unsafe path"):
        _extract_site_files_safely(tar_path, tmp_path)


def test_mod04_drain_email_queue_marks_sent_and_retries():
    conn = MagicMock()
    conn.execute.return_value.fetchall.return_value = [
        {"id": "e1", "recipient": "a@example.com", "sender": None, "subject": "Hi", "body": "Body", "attempts": 0, "max_attempts": 3},
        {"id": "e2", "recipient": "b@example.com", "sender": None, "subject": "Fail", "body": "Body", "attempts": 2, "max_attempts": 3},
    ]

    def fake_send(item):
        if item["id"] == "e2":
            raise RuntimeError("SMTP down")

    res = drain_email_queue(conn, sender_fn=fake_send)
    assert res == {"claimed": 2, "sent": 1, "retried": 0, "failed": 1}


def test_pub12_jinja_i18n_global_switches_en_and_ur():
    t = _env.globals["t"]
    tok = current_lang.set("en")
    try:
        assert t("Home") == "Home"
    finally:
        current_lang.reset(tok)
    tok = current_lang.set("ur")
    try:
        assert t("Home") == "ہوم"
        assert t("Sign out") == "سائن آؤٹ"
    finally:
        current_lang.reset(tok)
