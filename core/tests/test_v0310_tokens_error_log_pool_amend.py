"""Regression tests for v0.31.0 (Kernel v17, CORE-15, CORE-22, CORE-19, BUG-021)."""

from pathlib import Path

from galaxy.bootstrap.kernel import KERNEL_MIGRATIONS
from galaxy.core.api_tokens import TOKEN_PREFIX, hash_api_token

ROOT = Path(__file__).resolve().parents[1]


def test_kernel_v17_creates_api_token_and_error_log_tables():
    versions = [v for v, _, _ in KERNEL_MIGRATIONS]
    assert max(versions) >= 17
    v17_sql = next(sql for v, _, sql in KERNEL_MIGRATIONS if v == 17)
    assert 'CREATE TABLE IF NOT EXISTS "__API Token"' in v17_sql
    assert 'CREATE TABLE IF NOT EXISTS "__Error Log"' in v17_sql


def test_core_15_api_token_hashing_and_bearer_auth_wired():
    h1 = hash_api_token(f"{TOKEN_PREFIX}abc123")
    h2 = hash_api_token(f"{TOKEN_PREFIX}abc123")
    assert h1 == h2 and len(h1) == 64 and "abc123" not in h1

    api_src = (ROOT / "galaxy" / "web" / "resource_api.py").read_text(encoding="utf-8")
    assert 'startswith("Bearer ")' in api_src
    assert "verify_api_token" in api_src


def test_core_19_and_core_22_pool_and_error_log_wired():
    api_src = (ROOT / "galaxy" / "web" / "resource_api.py").read_text(encoding="utf-8")
    assert "_PooledConnProxy" in api_src
    assert "get_site_pool" in api_src
    assert "_record_error_log" in api_src
    assert 'INSERT INTO "__Error Log"' in api_src


def test_bug_021_amend_creates_draft_and_redirects():
    svc = (ROOT / "galaxy" / "document" / "service.py").read_text(encoding="utf-8")
    amend_block = svc.split("def amend(")[1].split("def _bundle(")[0]
    assert "self.create(context, doctype, seed)" in amend_block
    assert '"redirect_url"' in amend_block
    assert 'after_amend' in amend_block

    js = (ROOT / "galaxy" / "static" / "desk-form.js").read_text(encoding="utf-8")
    assert "result.data?.redirect_url" in js
