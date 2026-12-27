"""Regression tests for v0.29.0 (BUG-008, CORE-12, CORE-16)."""

from datetime import UTC, datetime
from pathlib import Path

from galaxy.core.backup import build_backup_filename

ROOT = Path(__file__).resolve().parents[1]


def test_bug_008_search_links_pushes_owner_and_user_permissions_to_sql():
    src = (ROOT / "galaxy" / "document" / "service.py").read_text(encoding="utf-8")
    sl_block = src.split("def search_links(")[1].split("def create(")[0]
    assert "owner_filter" in sl_block
    assert "user_permission_sql_constraints" in sl_block
    assert sl_block.index("owner_filter") < sl_block.index("LIMIT %s")
    assert sl_block.index("user_permission_sql_constraints") < sl_block.index("LIMIT %s")


def test_core_12_rich_api_filter_operators_present():
    src = (ROOT / "galaxy" / "document" / "service.py").read_text(encoding="utf-8")
    list_block = src.split("def list(")[1].split("def search_links(")[0]
    for op in ('"like"', '"ilike"', '"in"', '"not in"', '"between"', '">="', '"<="', '"!="', '">"', '"<"'):
        assert op in list_block, f"missing filter operator {op}"


def test_core_16_backup_filename_and_cli_commands():
    name = build_backup_filename("galaxy.galaxydigilabs.com", now=datetime(2026, 12, 27, 19, 10, 0, tzinfo=UTC))
    assert name == "20261227_191000-galaxy.galaxydigilabs.com-database.sql"

    cli_src = (ROOT / "galaxy" / "cli.py").read_text(encoding="utf-8")
    assert 'add_parser("backup"' in cli_src
    assert 'add_parser("restore"' in cli_src
    assert "backup_site(" in cli_src
    assert "restore_site(" in cli_src
