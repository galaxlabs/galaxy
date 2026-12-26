"""F3 live tests against PostgreSQL: engine registry, introspection,
migration locks, transactions, and provisioning.

Requires a reachable PostgreSQL server (see tests/conftest.py for the
connection defaults and override env vars).
"""

from __future__ import annotations

import os
import uuid

import psycopg
import pytest
import sqlalchemy as sa
from galaxy.bootstrap.site import bootstrap_site
from galaxy.db.dialects.postgres import PostgresDialect
from galaxy.db.engine import DatabaseEngineRegistry, default_registry
from galaxy.db.transactions import savepoint, transaction

from galaxy.config import create_site_config

# Connection defaults match tests/conftest.py; read directly from the
# environment to avoid cross-package ``tests`` namespace imports.
DB_HOST = os.environ.get("GALAXY_TEST_DB_HOST", "localhost")
DB_PORT = int(os.environ.get("GALAXY_TEST_DB_PORT", "5432"))
DB_USER = os.environ.get("GALAXY_TEST_DB_USER", "postgres")
DB_PASSWORD = os.environ.get("GALAXY_TEST_DB_PASSWORD", "postgres")


def _admin_url() -> str:
    return (
        f"postgresql+psycopg://{DB_USER}:{DB_PASSWORD}@"
        f"{DB_HOST}:{DB_PORT}/postgres"
    )


@pytest.fixture(scope="module")
def admin_engine():
    engine = sa.create_engine(_admin_url(), isolation_level="AUTOCOMMIT")
    yield engine
    engine.dispose()


@pytest.fixture()
def live_site(admin_engine, tmp_path):
    """Create a throwaway site DB + engine handle; drop it after the test."""
    dialect = PostgresDialect()
    site_name = f"f3{uuid.uuid4().hex[:8]}.local"
    cfg = create_site_config(
        sites_dir=str(tmp_path),
        site_name=site_name,
        db_host=DB_HOST,
        db_port=DB_PORT,
        db_user=DB_USER,
        db_password=DB_PASSWORD,
    )
    with admin_engine.connect() as conn:
        dialect.create_database(conn, cfg.db_name)

    registry = DatabaseEngineRegistry()
    registry.register_dialect("postgresql", dialect)
    handle = registry.create_engine(cfg)
    try:
        yield cfg, registry, handle
    finally:
        registry.dispose_engine(site_name)
        with admin_engine.connect() as conn:
            conn.execute(
                sa.text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :d AND pid <> pg_backend_pid()"
                ),
                {"d": cfg.db_name},
            )
            conn.execute(
                sa.text(f'DROP DATABASE IF EXISTS "{cfg.db_name}"')
            )


# ---------------------------------------------------------------------------
# Engine registry
# ---------------------------------------------------------------------------

def test_engine_health_check(live_site):
    cfg, registry, handle = live_site
    assert handle.health_check() is False
    result = bootstrap_site(cfg)
    assert result.ok, result.error
    assert handle.health_check() is True
    assert registry.health_check(cfg.site_name) is True


def test_engine_capabilities(live_site):
    cfg, registry, _ = live_site
    caps = registry.get_capabilities(cfg.site_name)
    assert caps.supports("advisory_lock") is True
    assert caps.support_level == "conformant"


def test_engine_cached_per_site(live_site):
    cfg, registry, handle = live_site
    again = registry.create_engine(cfg)
    assert again is handle


def test_engine_dispose_removes_handle(live_site):
    cfg, registry, _ = live_site
    registry.dispose_engine(cfg.site_name)
    with pytest.raises(KeyError):
        registry.get_engine(cfg.site_name)


def test_default_registry_has_postgresql():
    registry = default_registry()
    assert "postgresql" in registry.dialect_names()


def test_get_engine_missing_site_raises():
    registry = DatabaseEngineRegistry()
    with pytest.raises(KeyError):
        registry.get_engine("nope.local")


# ---------------------------------------------------------------------------
# Introspection (normalized ActualSchema)
# ---------------------------------------------------------------------------

def test_inspect_schema_returns_normalized(live_site):
    _, _, handle = live_site
    dialect = handle.dialect
    ddl = dialect.compile_create_table({
        "table": "customer",
        "columns": [
            {"name": "name", "logical_type": "Data", "nullable": False},
            {"name": "credit_limit", "logical_type": "Currency",
             "nullable": True, "precision": 18, "scale": 6},
            {"name": "active", "logical_type": "Check", "nullable": True},
        ],
    })
    with handle.engine.begin() as conn:
        for stmt in ddl:
            conn.execute(sa.text(stmt))

    result = dialect.inspect_schema(handle.engine, "customer")
    assert result["table"] == "customer"
    assert set(result["columns"]) == {"name", "credit_limit", "active"}
    schema = result["schema"]
    col_map = schema.column_map()
    assert col_map["name"].nullable is False
    assert col_map["credit_limit"].nullable is True
    assert "NUMERIC" in col_map["credit_limit"].type
    assert result["signature"]
    # signature is stable across repeated introspection
    again = dialect.inspect_schema(handle.engine, "customer")
    assert again["signature"] == result["signature"]


def test_inspect_schema_missing_table_raises(live_site):
    _, _, handle = live_site
    from galaxy.db.dialects.base import DialectError

    with pytest.raises(DialectError):
        handle.dialect.inspect_schema(handle.engine, "no_such_table")


def test_signature_changes_when_column_added(live_site):
    _, _, handle = live_site
    dialect = handle.dialect
    with handle.engine.begin() as conn:
        conn.execute(sa.text(
            'CREATE TABLE t_sig (a TEXT)'
        ))
    before = dialect.inspect_schema(handle.engine, "t_sig")["signature"]
    with handle.engine.begin() as conn:
        conn.execute(sa.text(dialect.compile_add_column({
            "table": "t_sig",
            "column": {"name": "b", "logical_type": "Int", "nullable": True},
        })))
    after = dialect.inspect_schema(handle.engine, "t_sig")["signature"]
    assert before != after


# ---------------------------------------------------------------------------
# Migration lock
# ---------------------------------------------------------------------------

def test_migration_lock_acquire_release(live_site):
    _, _, handle = live_site
    dialect = handle.dialect
    with handle.engine.connect() as conn:
        assert dialect.acquire_migration_lock(conn, 4242) is True
        dialect.release_migration_lock(conn, 4242)


def test_migration_lock_is_exclusive_across_connections(live_site):
    _, _, handle = live_site
    dialect = handle.dialect
    conn_a = handle.engine.connect()
    conn_b = handle.engine.connect()
    try:
        assert dialect.acquire_migration_lock(conn_a, 777) is True
        # second connection cannot take the same lock while it is held
        assert dialect.acquire_migration_lock(conn_b, 777) is False
        dialect.release_migration_lock(conn_a, 777)
        # now the second connection can acquire it
        assert dialect.acquire_migration_lock(conn_b, 777) is True
        dialect.release_migration_lock(conn_b, 777)
    finally:
        conn_a.close()
        conn_b.close()


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------

def test_transaction_commits_on_success(live_site):
    _, _, handle = live_site
    with handle.engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE t_tx (v TEXT)"))
    with transaction(handle.engine) as conn:
        conn.execute(sa.text("INSERT INTO t_tx (v) VALUES ('a')"))
    with handle.engine.connect() as conn:
        n = conn.execute(sa.text("SELECT COUNT(*) FROM t_tx")).scalar()
    assert n == 1


def test_transaction_rolls_back_on_error(live_site):
    _, _, handle = live_site
    with handle.engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE t_tx2 (v TEXT)"))
    with pytest.raises(RuntimeError):
        with transaction(handle.engine) as conn:
            conn.execute(sa.text("INSERT INTO t_tx2 (v) VALUES ('a')"))
            raise RuntimeError("boom")
    with handle.engine.connect() as conn:
        n = conn.execute(sa.text("SELECT COUNT(*) FROM t_tx2")).scalar()
    assert n == 0


def test_savepoint_rolls_back_inner_only(live_site):
    _, _, handle = live_site
    with handle.engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE t_sp (v TEXT)"))
    with transaction(handle.engine) as conn:
        conn.execute(sa.text("INSERT INTO t_sp (v) VALUES ('keep')"))
        with pytest.raises(RuntimeError):
            with savepoint(conn):
                conn.execute(sa.text("INSERT INTO t_sp (v) VALUES ('drop')"))
                raise RuntimeError("inner failure")
    with handle.engine.connect() as conn:
        rows = [r[0] for r in conn.execute(sa.text("SELECT v FROM t_sp"))]
    assert rows == ["keep"]


# ---------------------------------------------------------------------------
# Provisioning (runtime role + database)
# ---------------------------------------------------------------------------

def test_provision_runtime_role_not_superuser(admin_engine):
    dialect = PostgresDialect()
    db_name = "galaxy_f3_prov_live"
    role = f"galaxy_{db_name}"[:63]
    with admin_engine.connect() as conn:
        # clean leftovers
        conn.execute(sa.text(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = :d"), {"d": db_name})
        conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{db_name}"'))
        conn.execute(sa.text(f'DROP ROLE IF EXISTS "{role}"'))
        try:
            dialect.create_runtime_role(conn, role, "prov-pass-123")
            dialect.create_database(conn, db_name, owner=role)
            row = conn.execute(
                sa.text(
                    "SELECT rolsuper, rolcreatedb, rolcreaterole, "
                    "rolreplication, rolbypassrls FROM "
                    "pg_roles WHERE rolname = :r"),
                {"r": role},
            ).fetchone()
            assert row[0] is False
            assert row[1] is False
            assert row[2] is False
            assert row[3] is False
            assert row[4] is False
            assert dialect.database_exists(conn, db_name) is True
            identity = conn.execute(sa.text(
                "SELECT owner.rolname, "
                "has_database_privilege('public', d.datname, 'CONNECT') "
                "FROM pg_database d JOIN pg_roles owner ON owner.oid = d.datdba "
                "WHERE d.datname = :name"
            ), {"name": db_name}).fetchone()
            assert identity == (role, False)
        finally:
            conn.execute(sa.text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = :d"), {"d": db_name})
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{db_name}"'))
            conn.execute(sa.text(f'DROP ROLE IF EXISTS "{role}"'))


def test_provision_rejects_bad_identifier(admin_engine):
    dialect = PostgresDialect()
    from galaxy.db.dialects.base import DialectError

    with admin_engine.connect() as conn:
        with pytest.raises(DialectError):
            dialect.create_database(conn, 'bad"name')
        with pytest.raises(DialectError):
            dialect.create_runtime_role(conn, 'bad"role', "pw")


def test_two_runtime_roles_cannot_cross_connect(admin_engine):
    dialect = PostgresDialect()
    suffix = uuid.uuid4().hex[:8]
    databases = [f"galaxy_iso_a_{suffix}", f"galaxy_iso_b_{suffix}"]
    roles = [f"galaxy_{name}"[:63] for name in databases]
    passwords = ["site-a-password", "site-b-password"]
    with admin_engine.connect() as conn:
        try:
            for database, role, password in zip(
                databases, roles, passwords, strict=True
            ):
                dialect.create_runtime_role(conn, role, password)
                dialect.create_database(conn, database, owner=role)
            own = psycopg.connect(
                host=DB_HOST,
                port=DB_PORT,
                user=roles[0],
                password=passwords[0],
                dbname=databases[0],
                connect_timeout=5,
            )
            own.close()
            with pytest.raises(psycopg.OperationalError):
                psycopg.connect(
                    host=DB_HOST,
                    port=DB_PORT,
                    user=roles[0],
                    password=passwords[0],
                    dbname=databases[1],
                    connect_timeout=5,
                )
        finally:
            for database in databases:
                conn.execute(sa.text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname = :database"
                ), {"database": database})
                conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{database}"'))
            for role in roles:
                conn.execute(sa.text(f'DROP ROLE IF EXISTS "{role}"'))
