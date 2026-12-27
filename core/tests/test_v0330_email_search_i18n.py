"""Regression tests for v0.33.0 (Kernel v18 __Email Queue, CORE-23 Global Search, PUB-12 i18n)."""

from pathlib import Path

from galaxy.bootstrap.kernel import KERNEL_MIGRATIONS
from galaxy.core.email import EmailMessage, render_email_template
from galaxy.core.i18n import is_rtl, translate

ROOT = Path(__file__).resolve().parents[1]


def test_mod_04_kernel_v18_email_queue_and_template():
    versions = [v for v, _, _ in KERNEL_MIGRATIONS]
    assert max(versions) >= 18
    v18_sql = next(sql for v, _, sql in KERNEL_MIGRATIONS if v == 18)
    assert 'CREATE TABLE IF NOT EXISTS "__Email Queue"' in v18_sql

    rendered = render_email_template("Hello {name}, invoice {inv} is {missing}.", {"name": "Ali", "inv": "INV-1"})
    assert rendered == "Hello Ali, invoice INV-1 is {missing}."
    msg = EmailMessage(recipient="ali@example.com", subject="Hi", body=rendered)
    assert msg.recipient == "ali@example.com"


def test_core_23_global_search_route_wired():
    init_py = (ROOT / "galaxy" / "web" / "__init__.py").read_text(encoding="utf-8")
    assert "search.global_search" in init_py
    src = (ROOT / "galaxy" / "web" / "search.py").read_text(encoding="utf-8")
    assert "service.policy.authorize(context, \"read\", bundle)" in src
    assert "service.search_links(" in src


def test_pub_12_urdu_i18n_and_rtl():
    assert is_rtl("ur") is True
    assert is_rtl("ur-PK") is True
    assert is_rtl("en") is False
    assert translate("Save", "ur") == "محفوظ کریں"
    assert translate("Submit", "ur") == "جمع کریں"
    assert translate("UnknownKey", "ur") == "UnknownKey"
    assert translate("Save", "en") == "Save"
