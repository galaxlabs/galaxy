"""Tests for v0.11.0 ported features: Data Import/Export, Masking, and RTL Print."""

from __future__ import annotations

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.core.masking import mask_value
from galaxy.core.printing import render_document_html
from galaxy.model.compiler import compile_doctype
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def test_mask_value_policies():
    assert mask_value("ali@example.com", "email") == "a••@example.com"
    assert mask_value("03001234567", "phone").startswith("0300")
    assert mask_value("03001234567", "phone").endswith("567")
    assert mask_value("secret", "full") == "••••••"
    assert mask_value("abcdef", "partial") == "ab••ef"
    assert mask_value(None, "partial") == ""


def test_render_document_html_rtl_and_xss_safe_and_omits_sensitive():
    bundle = compile_doctype(
        {"name": "Book", "storage_mode": "table"},
        fields=[
            {"fieldname": "title", "label": "عنوان", "fieldtype": "Data", "idx": 1},
            {"fieldname": "api_secret", "label": "Secret", "fieldtype": "Secret", "sensitive": True, "idx": 2},
        ],
    )
    html_out = render_document_html(
        bundle,
        {"name": "BK-1", "title": "<script>alert(1)</script> المقدمہ", "api_secret": "TOP_SECRET"},
        lang="ur",
    )
    assert 'dir="rtl"' in html_out
    assert "Noto Nastaliq Urdu" in html_out
    assert "<script>" not in html_out
    assert "&lt;script&gt;" in html_out
    assert "TOP_SECRET" not in html_out


def test_import_export_and_print_api_end_to_end(site_config):
    bootstrap_site(site_config)
    seed_administrator(site_config, "AdminPass123!")

    app = create_app(site_config, secret_key="test-secret-key-for-v0110-port-123456")
    client = TestClient(app, base_url=f"http://{site_config.site_name}")

    # Auth required
    assert client.get("/api/v1/export/Role?fmt=csv").status_code == 401
    assert client.post("/api/v1/import/Role?fmt=csv", content=b"role_name\nEditor\n").status_code == 401

    r_login = client.post(
        "/login",
        data={"username": "Administrator", "password": "AdminPass123!"},
        follow_redirects=False,
    )
    assert r_login.status_code in {302, 303}
    csrf = client.get("/api/v1/auth/me").json()["data"]["csrf_token"]

    # Dry-run CSV import
    csv_payload = "name,description\nEditor,Editorial team\nReviewer,QA team\n"
    r_dry = client.post(
        "/api/v1/import/Role?fmt=csv&dry_run=1",
        headers={"x-csrf-token": csrf},
        content=csv_payload.encode("utf-8"),
    )
    assert r_dry.status_code == 200
    assert r_dry.json()["data"]["dry_run"] is True
    assert r_dry.json()["data"]["success_count"] == 2

    # Real CSV import
    r_imp = client.post(
        "/api/v1/import/Role?fmt=csv",
        headers={"x-csrf-token": csrf},
        content=csv_payload.encode("utf-8"),
    )
    assert r_imp.status_code == 200
    assert r_imp.json()["data"]["success_count"] == 2

    # Export JSON omits User.password_hash
    r_exp = client.get("/api/v1/export/User?fmt=json")
    assert r_exp.status_code == 200
    assert "password_hash" not in r_exp.text
    assert "attachment" in (r_exp.headers.get("content-disposition") or "").lower()

    # Printable RTL HTML view
    r_print = client.get("/api/v1/print/User/Administrator?lang=ur")
    assert r_print.status_code == 200
    assert 'dir="rtl"' in r_print.text
    assert "password_hash" not in r_print.text
