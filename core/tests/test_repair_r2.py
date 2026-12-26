"""R2 repair tests: DB provisioning, secret resolution, admin guard.

Covers audit findings R2-8 .. R2-12.
"""

from __future__ import annotations

import pytest
from galaxy.bootstrap.site import bootstrap_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator

from galaxy.config import (
    SecretKeyError,
    SiteConfig,
    ensure_site_secret,
    resolve_secret_key,
)
from galaxy.database import (
    DatabaseError,
    create_database,
    database_exists,
    drop_database,
    inspect_role_safety,
    provision_site_database,
    role_exists,
    site_role_name,
    validate_db_identifier,
)


@pytest.fixture()
def client(site_config):
    result = bootstrap_site(site_config)
    assert result.ok, f"bootstrap failed: {result.error}"
    seed_administrator(site_config, password="Admin!12345")
    from starlette.testclient import TestClient
    app = create_app(site_config, secret_key="test-secret")
    with TestClient(app, base_url=f"http://{site_config.site_key}") as c:
        yield c


# ---------------------------------------------------------------------------
# R2-8: strict identifier validation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    'x"y', "x'; DROP TABLE", "has space", "UPPER", "1leading", "x" * 64,
])
def test_validate_db_identifier_rejects(bad):
    with pytest.raises(DatabaseError):
        validate_db_identifier(bad, kind="database name")


@pytest.mark.parametrize("good", [
    "galaxy_demo_local", "galaxy_a1", "_site",
])
def test_validate_db_identifier_accepts(good):
    assert validate_db_identifier(good, kind="database name") == good


def test_site_role_name_derivation():
    role = site_role_name("galaxy_demo_local")
    assert role.startswith("galaxy_")
    validate_db_identifier(role, kind="role name")


def test_create_database_rejects_bad_identifier(admin_conn):
    with pytest.raises(DatabaseError):
        create_database(admin_conn, 'bad"name')


# ---------------------------------------------------------------------------
# R2-9: per-site role provisioning
# ---------------------------------------------------------------------------

def test_provision_site_database_creates_role_and_db(admin_conn):
    db_name = "galaxy_r2_prov_test"
    role = site_role_name(db_name)
    # clean up any leftovers from a prior run
    drop_database(admin_conn, db_name)
    if role_exists(admin_conn, role):
        admin_conn.execute(f"DROP ROLE IF EXISTS {role}")
    try:
        # Exercise the existing-database repair path (admin initially owns it).
        create_database(admin_conn, db_name)
        provisioned = provision_site_database(admin_conn, db_name,
                                               "test-password-123")
        assert provisioned == role
        assert role_exists(admin_conn, role)
        assert database_exists(admin_conn, db_name)
        flags = inspect_role_safety(admin_conn, role)
        assert flags == {
            "rolcanlogin": True,
            "rolsuper": False,
            "rolcreatedb": False,
            "rolcreaterole": False,
            "rolreplication": False,
            "rolbypassrls": False,
        }
        row = admin_conn.execute(
            "SELECT owner.rolname, "
            "has_database_privilege('public', d.datname, 'CONNECT') "
            "FROM pg_database d JOIN pg_roles owner ON owner.oid = d.datdba "
            "WHERE d.datname = %s", (db_name,)
        ).fetchone()
        assert row == (role, False)
    finally:
        drop_database(admin_conn, db_name)
        admin_conn.execute(f"DROP ROLE IF EXISTS {role}")


def test_provision_site_database_rejects_bad_name(admin_conn):
    with pytest.raises(DatabaseError):
        provision_site_database(admin_conn, 'bad"name', "pw")


# ---------------------------------------------------------------------------
# R2-11: secret resolution, fail closed in production
# ---------------------------------------------------------------------------

def test_resolve_secret_from_env():
    cfg = SiteConfig(
        site_name="s", path=__import__("pathlib").Path("x"),
        db_name="db", secret_key_ref="env:GALAXY_TEST_KEY",
    )
    key = resolve_secret_key(cfg, env={"GALAXY_TEST_KEY": "super-secret"})
    assert key == "super-secret"


def test_resolve_secret_missing_env_raises():
    cfg = SiteConfig(
        site_name="s", path=__import__("pathlib").Path("x"),
        db_name="db", secret_key_ref="env:MISSING_KEY",
    )
    with pytest.raises(SecretKeyError):
        resolve_secret_key(cfg, env={})


def test_resolve_secret_from_literal():
    cfg = SiteConfig(
        site_name="s", path=__import__("pathlib").Path("x"),
        db_name="db", secret_key_ref="literal:fixed-value",
    )
    assert resolve_secret_key(cfg) == "fixed-value"


def test_unknown_scheme_raises():
    cfg = SiteConfig(
        site_name="s", path=__import__("pathlib").Path("x"),
        db_name="db", secret_key_ref="nope:foo",
    )
    with pytest.raises(SecretKeyError):
        resolve_secret_key(cfg)


def test_production_missing_key_fails_closed(tmp_path):
    cfg = SiteConfig(
        site_name="prod.local",
        path=tmp_path / "prod.local" / "site_config.json",
        db_name="galaxy_prod",
        secret_key_ref="env:GALAXY_SECRET_KEY",
        raw={"production_mode": True, "environment": "server"},
    )
    with pytest.raises(SecretKeyError):
        ensure_site_secret(cfg, env={})


def test_local_auto_generates_site_secret(tmp_path):
    cfg = SiteConfig(
        site_name="dev.local",
        path=tmp_path / "dev.local" / "site_config.json",
        db_name="galaxy_dev",
        secret_key_ref="env:GALAXY_SECRET_KEY",
        raw={"production_mode": False, "environment": "local"},
    )
    key = ensure_site_secret(cfg, env={})
    assert len(key) >= 32
    # persists for the next run
    key2 = ensure_site_secret(cfg, env={})
    assert key2 == key


# ---------------------------------------------------------------------------
# R2-12: Administrator-only console/API (web-level)
# ---------------------------------------------------------------------------

def test_meta_api_forbidden_for_non_admin(client):
    # seed a non-admin user
    from galaxy.web.auth import hash_password
    conn = __import__("galaxy.database", fromlist=["connect_site"]).connect_site(
        client.app.state.cfg)
    try:
        conn.execute(
            'INSERT INTO "__User" (id, name, password_hash, enabled, '
            "is_administrator) VALUES (gen_random_uuid(), 'normaluser', %s, "
            "TRUE, FALSE)", (hash_password("Password!123"),))
        conn.commit()
    finally:
        conn.close()
    # login as normal user
    client.post("/login", data={"username": "normaluser",
                                "password": "Password!123"})
    r = client.get("/api/v1/meta/doctypes")
    assert r.status_code == 403
    r = client.get("/console")
    assert r.status_code == 403


def test_console_page_requires_auth(client):
    r = client.get("/console", follow_redirects=False)
    assert r.status_code == 303


def test_admin_can_access_console_and_api(client):
    client.post("/login", data={"username": "Administrator",
                                "password": "Admin!12345"})
    assert client.get("/console").status_code == 200
    assert client.get("/api/v1/meta/doctypes").status_code == 200
