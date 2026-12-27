"""Tests for v0.49.0: BUG-042 (Query Report SQL sandbox) and BUG-051 (Dark Theme readability)."""

from __future__ import annotations

from pathlib import Path

import pytest

from galaxy.core.query_report import QueryReportError, validate_select_sql

GALAXY_ROOT = Path(__file__).resolve().parents[1] / "galaxy"


@pytest.mark.parametrize(
    "bad_sql",
    [
        "SELECT lo_create(0)",
        "SELECT pg_terminate_backend(1234)",
        "SELECT pg_sleep(60)",
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT set_config('search_path', 'public', false)",
        "SELECT password_hash FROM \"__User\"",
        "SELECT * FROM \"__Session\"",
        "SELECT * FROM pg_shadow",
        "SELECT * FROM tabBook /* nested /* comment */ */",
        "SELECT * FROM tabBook -- trailing comment",
        "SELECT * FROM tabBook FOR UPDATE",
        "SELECT * INTO evil_table FROM tabBook",
        "DELETE FROM tabBook",
    ],
)
def test_v0490_bug042_blocks_dangerous_queries(bad_sql: str):
    with pytest.raises(QueryReportError):
        validate_select_sql(bad_sql)


def test_v0490_bug042_allows_clean_select_and_with():
    assert validate_select_sql("SELECT name, title FROM tabBook LIMIT 10") == "SELECT name, title FROM tabBook LIMIT 10"
    assert validate_select_sql("WITH x AS (SELECT name FROM tabBook) SELECT * FROM x;").startswith("WITH x")


def test_v0490_bug051_dark_theme_complete_tokens_and_no_canvas_important():
    css = (GALAXY_ROOT / "static" / "site.css").read_text(encoding="utf-8")
    assert "background: var(--gx-canvas) !important;" not in css
    for token in (
        "--gx-canvas: #020617;",
        "--gx-ink: #f1f5f9;",
        "--gx-hover: #1e293b;",
        ":root[data-theme=\"dark\"] .gx-ui-sidebar .gx-sidebar-nav a",
        ":root[data-theme=\"dark\"] .modern-list-table td",
    ):
        assert token in css
