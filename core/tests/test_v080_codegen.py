"""Tests for v0.8.0 UI Polish and Codegen Studio MVP (5 generators + API + UI)."""

from __future__ import annotations

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.codegen import SUPPORTED_TARGETS, generate_code
from galaxy.model.compiler import compile_doctype
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def _sample_bundle():
    return compile_doctype(
        {"name": "Sales Invoice", "storage_mode": "table", "table_name": "tabSalesInvoice"},
        fields=[
            {"fieldname": "customer", "label": "Customer", "fieldtype": "Data", "required": True, "idx": 1},
            {"fieldname": "grand_total", "label": "Grand Total", "fieldtype": "Currency", "required": True, "idx": 2},
            {"fieldname": "status", "label": "Status", "fieldtype": "Select", "options": "Draft\nSubmitted", "idx": 3},
            {"fieldname": "api_secret", "label": "API Secret", "fieldtype": "Secret", "sensitive": True, "idx": 4},
        ],
    )


def test_codegen_all_5_targets_currency_decimal_and_secret_stripping():
    bundle = _sample_bundle()
    assert set(SUPPORTED_TARGETS) == {"sql", "openapi", "fastapi", "django", "typescript"}

    fn_sql, sql = generate_code(bundle, target="sql", dialect="postgres")
    assert fn_sql.endswith(".sql")
    assert "NUMERIC(18,4)" in sql
    assert "FLOAT" not in sql.upper() and "DOUBLE" not in sql.upper()
    assert "CHECK" in sql and "'Draft'" in sql

    fn_oa, oa = generate_code(bundle, target="openapi")
    assert fn_oa.endswith(".json")
    assert "api_secret" not in oa
    assert "grand_total" in oa

    fn_fa, fa = generate_code(bundle, target="fastapi")
    assert fn_fa.endswith(".py")
    assert "grand_total: Decimal" in fa
    assert "api_secret" not in fa

    fn_dj, dj = generate_code(bundle, target="django")
    assert fn_dj.endswith(".py")
    assert "DecimalField(max_digits=18, decimal_places=4" in dj
    assert "'api_secret'" not in dj

    fn_ts, ts = generate_code(bundle, target="typescript")
    assert fn_ts.endswith(".ts")
    assert "api_secret" not in ts
    assert "z.enum(" in ts


def test_codegen_api_and_studio_page_auth_and_download(site_config):
    bootstrap_site(site_config)
    seed_administrator(site_config, "AdminPass123!")

    app = create_app(site_config, secret_key="test-secret-key-for-v080-codegen-123456")
    client = TestClient(app, base_url=f"http://{site_config.site_name}")

    # Auth required
    assert client.get("/api/v1/codegen/User?target=typescript").status_code == 401
    assert client.get("/studio/codegen", follow_redirects=False).status_code in {302, 303}

    # Login
    r_login = client.post(
        "/login",
        data={"username": "Administrator", "password": "AdminPass123!"},
        follow_redirects=False,
    )
    assert r_login.status_code in {302, 303}

    # API JSON preview strips User.password_hash
    r_api = client.get("/api/v1/codegen/User?target=typescript")
    assert r_api.status_code == 200
    data = r_api.json()["data"]
    assert "password_hash" not in data["code"]

    # Download header
    r_dl = client.get("/api/v1/codegen/User?target=sql&dialect=postgres&download=1")
    assert r_dl.status_code == 200
    assert "attachment" in (r_dl.headers.get("content-disposition") or "").lower()

    # Studio HTML page
    r_page = client.get("/studio/codegen?doctype=User&target=fastapi")
    assert r_page.status_code == 200
    assert "Export Standalone Code" in r_page.text
    assert "password_hash" not in r_page.text
