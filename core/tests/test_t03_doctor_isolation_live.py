from __future__ import annotations

from pathlib import Path

import psycopg
from galaxy.bootstrap.site import bootstrap_site
from psycopg import sql
from psycopg.rows import dict_row

from galaxy.commands.doctor import run_doctor


def _checks(result):
    return {check["name"]: check for check in result.checks}


def _admin_database(admin_conn, statement: str, database: str, role: str | None = None):
    values = [sql.Identifier(database)]
    if role is not None:
        values.append(sql.Identifier(role))
    admin_conn.execute(sql.SQL(statement).format(*values))


def test_doctor_includes_complete_isolation_status(site_config):
    assert bootstrap_site(site_config).ok
    result = run_doctor(site_config)
    checks = _checks(result)
    expected = {
        "config db_type",
        "config tenancy_mode",
        "site root safety",
        "public root safety",
        "staging root safety",
        "configured vs actual database/user",
        "database owner is runtime role",
        "runtime role safety flags",
        "runtime role memberships",
        "PUBLIC CONNECT revoked",
        "kernel site key",
        "other managed database access",
        "service engine identity",
    }
    assert expected <= checks.keys()
    assert all(
        checks[name]["ok"]
        for name in expected - {"other managed database access"}
    ), result.render()
    assert "accessible other galaxy_* databases:" in checks[
        "other managed database access"
    ]["detail"]


def test_doctor_fails_when_another_managed_site_database_is_accessible(
    live_site_pair, admin_conn
):
    a, b = live_site_pair.a, live_site_pair.b
    _admin_database(
        admin_conn,
        "GRANT CONNECT ON DATABASE {} TO PUBLIC",
        b.config.db_name,
    )
    try:
        check = _checks(run_doctor(a.config))["other managed database access"]
        assert not check["ok"]
        assert b.config.db_name in check["detail"]
    finally:
        _admin_database(
            admin_conn,
            "REVOKE CONNECT ON DATABASE {} FROM PUBLIC",
            b.config.db_name,
        )


def test_doctor_detects_wrong_database_owner(site_config, admin_conn):
    assert bootstrap_site(site_config).ok
    _admin_database(
        admin_conn,
        "ALTER DATABASE {} OWNER TO postgres",
        site_config.db_name,
    )
    _admin_database(
        admin_conn,
        "GRANT CONNECT ON DATABASE {} TO {}",
        site_config.db_name,
        site_config.db_user,
    )
    try:
        check = _checks(run_doctor(site_config))["database owner is runtime role"]
        assert not check["ok"]
        assert "postgres" in check["detail"]
    finally:
        _admin_database(
            admin_conn,
            "ALTER DATABASE {} OWNER TO {}",
            site_config.db_name,
            site_config.db_user,
        )


def test_doctor_detects_reversible_unsafe_role_flag(site_config, admin_conn):
    assert bootstrap_site(site_config).ok
    admin_conn.execute(
        sql.SQL("ALTER ROLE {} CREATEDB").format(sql.Identifier(site_config.db_user))
    )
    try:
        check = _checks(run_doctor(site_config))["runtime role safety flags"]
        assert not check["ok"]
        assert "rolcreatedb" in check["detail"]
    finally:
        admin_conn.execute(
            sql.SQL("ALTER ROLE {} NOCREATEDB").format(
                sql.Identifier(site_config.db_user)
            )
        )


def test_doctor_detects_public_connect(site_config, admin_conn):
    assert bootstrap_site(site_config).ok
    _admin_database(
        admin_conn,
        "GRANT CONNECT ON DATABASE {} TO PUBLIC",
        site_config.db_name,
    )
    try:
        check = _checks(run_doctor(site_config))["PUBLIC CONNECT revoked"]
        assert not check["ok"]
        assert check["detail"] == "PUBLIC can CONNECT"
    finally:
        _admin_database(
            admin_conn,
            "REVOKE CONNECT ON DATABASE {} FROM PUBLIC",
            site_config.db_name,
        )


def test_doctor_detects_wrong_kernel_site(site_config, conn):
    assert bootstrap_site(site_config).ok
    conn.execute(
        "UPDATE __kernel_meta SET value = %s WHERE key = %s",
        ("other.local", "site_name"),
    )
    conn.commit()
    try:
        def raw_connect(cfg):
            return psycopg.connect(
                host=cfg.db_host,
                port=cfg.db_port,
                dbname=cfg.db_name,
                user=cfg.db_user,
                password=cfg.db_password,
                row_factory=dict_row,
            )

        check = _checks(run_doctor(site_config, connect=raw_connect))["kernel site key"]
        assert not check["ok"]
        assert "other.local" in check["detail"]
    finally:
        conn.execute(
            "UPDATE __kernel_meta SET value = %s WHERE key = %s",
            (site_config.site_key, "site_name"),
        )
        conn.commit()


def test_doctor_detects_wrong_db_type_mode_and_root(site_config, tmp_path):
    assert bootstrap_site(site_config).ok
    original_path = site_config.path
    site_config.db_type = "sqlite"
    site_config.tenancy_mode = "shared_tenant"
    site_config.path = Path(tmp_path) / "wrong-root" / "site_config.json"
    checks = _checks(run_doctor(site_config))
    assert not checks["config db_type"]["ok"]
    assert not checks["config tenancy_mode"]["ok"]
    assert not checks["site root safety"]["ok"]
    assert not checks["service engine identity"]["ok"]
    site_config.path = original_path


def test_doctor_is_read_only_for_database_config_and_site_files(site_config, conn):
    assert bootstrap_site(site_config).ok
    conn.execute(
        'SELECT table_name FROM information_schema.tables WHERE table_schema = \'public\' '
        "ORDER BY table_name"
    )
    before_kernel = conn.execute(
        "SELECT key, value, updated_at FROM __kernel_meta ORDER BY key"
    ).fetchall()
    before_migrations = conn.execute(
        'SELECT id, status, created_at FROM "__Migration Record" ORDER BY id'
    ).fetchall()
    conn.rollback()
    before_config = site_config.path.read_bytes()
    before_files = sorted(
        (path.relative_to(site_config.path.parent), path.read_bytes())
        for path in site_config.path.parent.rglob("*")
        if path.is_file()
    )

    run_doctor(site_config)

    after_kernel = conn.execute(
        "SELECT key, value, updated_at FROM __kernel_meta ORDER BY key"
    ).fetchall()
    after_migrations = conn.execute(
        'SELECT id, status, created_at FROM "__Migration Record" ORDER BY id'
    ).fetchall()
    assert after_kernel == before_kernel
    assert after_migrations == before_migrations
    assert site_config.path.read_bytes() == before_config
    assert sorted(
        (path.relative_to(site_config.path.parent), path.read_bytes())
        for path in site_config.path.parent.rglob("*")
        if path.is_file()
    ) == before_files
