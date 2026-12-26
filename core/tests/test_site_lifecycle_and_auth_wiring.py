"""Tests for Module 1: standard site directories and Auth <-> Runtime v11 wiring."""

from __future__ import annotations

import time

from starlette.testclient import TestClient

from galaxy.bootstrap.site import bootstrap_site
from galaxy.config import SITE_SUBDIRS, create_site_config
from galaxy.core.runtime_services import AuditService, SessionService
from galaxy.database import connect_site
from galaxy.web import create_app
from galaxy.web.auth import reset_password, seed_administrator


def test_site_dirs_and_auth_runtime_wiring(site_config, tmp_path):
    t0 = time.perf_counter()
    fresh_cfg = create_site_config(
        tmp_path / "fresh-sites",
        "fresh-mod1.local",
        db_name=site_config.db_name,
        db_host=site_config.db_host,
        db_port=site_config.db_port,
        db_user=site_config.db_user,
        db_password=site_config.db_password,
        environment="local",
    )
    t_cfg = time.perf_counter() - t0

    for rel in SITE_SUBDIRS:
        assert (fresh_cfg.path.parent / rel).is_dir(), f"missing site dir: {rel}"

    t1 = time.perf_counter()
    res = bootstrap_site(site_config)
    t_boot = time.perf_counter() - t1
    assert res.ok, res.error

    # Verify bootstrap_site also ensures standard dirs on pre-existing sites
    for rel in SITE_SUBDIRS:
        assert (site_config.path.parent / rel).is_dir(), f"missing site dir after bootstrap: {rel}"

    # Idempotent second bootstrap should be near-instant
    t2 = time.perf_counter()
    res2 = bootstrap_site(site_config)
    t_boot2 = time.perf_counter() - t2
    assert res2.ok

    admin_pw = seed_administrator(site_config, password="TestPassword!123")
    assert admin_pw == "TestPassword!123"

    print(
        f"\nBENCH_GALAXY create_site={t_cfg*1000:.1f}ms "
        f"bootstrap_cold={t_boot*1000:.1f}ms bootstrap_warm={t_boot2*1000:.1f}ms"
    )

    app = create_app(site_config, secret_key="test-secret-mod1")
    with TestClient(app, base_url=f"http://{site_config.site_key}") as client:
        # Failed login logs auth.login_failed without storing password
        bad = client.post(
            "/login",
            data={"username": "Administrator", "password": "WrongSecretPassword"},
            follow_redirects=False,
        )
        assert bad.status_code == 401

        # Successful login creates __Session, __Audit Log, __Event Outbox
        ok = client.post(
            "/login",
            data={"username": "Administrator", "password": "TestPassword!123"},
            follow_redirects=False,
        )
        assert ok.status_code == 303

        conn = connect_site(site_config)
        try:
            sessions = SessionService(conn).list_active()
            assert len(sessions) == 1
            assert sessions[0]["user_name"] == "Administrator"

            # Revoking session server-side immediately invalidates the cookie
            assert SessionService(conn).revoke(sessions[0]["id"]) is True
            after_revoke = client.get("/studio/ops", follow_redirects=False)
            assert after_revoke.status_code == 303
            assert after_revoke.headers["location"] == "/login"

            # Log back in, then reset_password must revoke active sessions
            ok2 = client.post(
                "/login",
                data={"username": "Administrator", "password": "TestPassword!123"},
                follow_redirects=False,
            )
            assert ok2.status_code == 303
            assert len(SessionService(conn).list_active()) == 1
            assert reset_password(site_config, "Administrator", "NewStrongPass!456") is True
            assert len(SessionService(conn).list_active()) == 0

            # Verify logout clears session too
            ok3 = client.post(
                "/login",
                data={"username": "Administrator", "password": "NewStrongPass!456"},
                follow_redirects=False,
            )
            assert ok3.status_code == 303
            out = client.post("/logout", follow_redirects=False)
            assert out.status_code == 303
            assert len(SessionService(conn).list_active()) == 0

            # Verify audit chain integrity and ensure no password leaked
            chain = AuditService(conn, site_key=site_config.identity.site_key).verify_chain()
            assert chain["ok"] is True
            recent = AuditService(conn, site_key=site_config.identity.site_key).list_recent(20)
            actions = {r["action"] for r in recent}
            assert {"auth.login_failed", "auth.login", "auth.logout", "auth.password_reset"} <= actions
            for r in recent:
                assert "WrongSecretPassword" not in r["payload_json"]
                assert "NewStrongPass!456" not in r["payload_json"]
        finally:
            conn.close()
