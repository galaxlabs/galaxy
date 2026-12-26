"""PostgreSQL connection management (FD002).

The database layer is the only place that talks to PostgreSQL.
V1: one site = one database (FD003).

R2-8: database/role identifiers are strictly validated and built with
psycopg.sql.Identifier (no hand-built quoted SQL).
R2-9: site provisioning creates a dedicated per-site role (non-superuser)
and makes it the database owner; runtime uses that role, never superuser.
"""

from __future__ import annotations

import re

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from galaxy.config import SiteConfig, SiteIdentity

# PostgreSQL identifiers: lowercase/digits/underscore, cannot start with a
# digit, 1..63 chars (PostgreSQL truncates beyond 63 silently).
_IDENT_RE = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


class DatabaseError(Exception):
    """Raised for connection or DDL failures."""


def validate_db_identifier(name: str, *, kind: str = "identifier") -> str:
    """Strictly validate a PostgreSQL database/role identifier (R2-8)."""
    if not name or not isinstance(name, str):
        raise DatabaseError(f"invalid {kind}: empty")
    if not _IDENT_RE.match(name):
        raise DatabaseError(
            f"invalid {kind} {name!r}: must match [a-z_][a-z0-9_]* "
            "(max 63 chars)"
        )
    return name


def site_role_name(db_name: str) -> str:
    """Derive the per-site role from the database name (max 63 chars)."""
    validate_db_identifier(db_name, kind="database name")
    role = f"galaxy_{db_name}"[:63]
    return validate_db_identifier(role, kind="role name")


def _dsn(
    host: str,
    port: int,
    user: str,
    password: str,
    dbname: str,
) -> str:
    return (
        f"host={host} port={port} user={user} password={password} "
        f"dbname={dbname} connect_timeout=5"
    )


def connect_admin(
    *,
    host: str = "localhost",
    port: int = 5432,
    user: str = "postgres",
    password: str = "postgres",
) -> psycopg.Connection:
    """Connect to the maintenance database to create/drop site databases."""
    try:
        conn = psycopg.connect(
            _dsn(host, port, user, password, "postgres"),
            autocommit=True,
        )
    except psycopg.OperationalError as exc:
        raise DatabaseError(
            f"cannot connect to PostgreSQL at {host}:{port} as {user}: {exc}"
        ) from exc
    return conn


def database_exists(
    conn: psycopg.Connection, db_name: str
) -> bool:
    row = conn.execute(
        "SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)
    ).fetchone()
    return row is not None


def role_exists(conn: psycopg.Connection, role: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)
    ).fetchone()
    return row is not None


def _validate_conn(conn: psycopg.Connection) -> None:
    """Admin connections must be autocommit (DDL outside transactions)."""
    if not conn.autocommit:
        raise DatabaseError(
            "admin connection must be autocommit to run DDL"
        )


def create_role(conn: psycopg.Connection, role: str, password: str) -> None:
    """Create a non-superuser per-site role (R2-9)."""
    _validate_conn(conn)
    validate_db_identifier(role, kind="role name")
    if role_exists(conn, role):
        conn.execute(
            sql.SQL(
                "ALTER ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB "
                "NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
            ).format(
                sql.Identifier(role), sql.Literal(password))
        )
        return
    conn.execute(
        sql.SQL(
            "CREATE ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
            "NOREPLICATION NOBYPASSRLS PASSWORD {}"
        ).format(sql.Identifier(role), sql.Literal(password))
    )


def drop_role(conn: psycopg.Connection, role: str) -> None:
    _validate_conn(conn)
    validate_db_identifier(role, kind="role name")
    if role_exists(conn, role):
        conn.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(
            sql.Identifier(role)))


def create_database(conn: psycopg.Connection, db_name: str,
                    owner: str | None = None) -> None:
    """Create a site database, optionally owned by a dedicated role."""
    _validate_conn(conn)
    validate_db_identifier(db_name, kind="database name")
    if owner:
        validate_db_identifier(owner, kind="role name")
    if not database_exists(conn, db_name):
        if owner:
            conn.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(
                sql.Identifier(db_name), sql.Identifier(owner)))
        else:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(
                sql.Identifier(db_name)))
    if owner:
        conn.execute(sql.SQL("ALTER DATABASE {} OWNER TO {}").format(
            sql.Identifier(db_name), sql.Identifier(owner)))
    conn.execute(sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(
        sql.Identifier(db_name)))


def inspect_role_safety(conn: psycopg.Connection, role: str) -> dict[str, bool]:
    """Return restricted-runtime role flags for later doctor checks."""
    validate_db_identifier(role, kind="role name")
    row = conn.execute(
        "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
        "rolreplication, rolbypassrls FROM pg_roles WHERE rolname = %s",
        (role,),
    ).fetchone()
    if row is None:
        raise DatabaseError(f"runtime role does not exist: {role}")
    if isinstance(row, dict):
        values = row
    else:
        keys = (
            "rolcanlogin", "rolsuper", "rolcreatedb", "rolcreaterole",
            "rolreplication", "rolbypassrls",
        )
        values = dict(zip(keys, row, strict=True))
    return {key: bool(value) for key, value in values.items()}


def _verify_provisioning(
    conn: psycopg.Connection, db_name: str, role: str
) -> None:
    flags = inspect_role_safety(conn, role)
    unsafe = (
        "rolsuper", "rolcreatedb", "rolcreaterole", "rolreplication",
        "rolbypassrls",
    )
    if not flags["rolcanlogin"] or any(flags[key] for key in unsafe):
        raise DatabaseError(f"runtime role {role!r} has unsafe attributes")
    row = conn.execute(
        "SELECT owner.rolname AS owner, "
        "has_database_privilege('public', d.datname, 'CONNECT') AS public_connect "
        "FROM pg_database d JOIN pg_roles owner ON owner.oid = d.datdba "
        "WHERE d.datname = %s",
        (db_name,),
    ).fetchone()
    if row is None:
        raise DatabaseError(f"database does not exist after provisioning: {db_name}")
    owner = row["owner"] if isinstance(row, dict) else row[0]
    public_connect = row["public_connect"] if isinstance(row, dict) else row[1]
    if owner != role or public_connect:
        raise DatabaseError(
            f"unsafe database identity for {db_name!r}: "
            f"owner={owner!r}, public_connect={bool(public_connect)}"
        )


def drop_database(conn: psycopg.Connection, db_name: str) -> None:
    _validate_conn(conn)
    validate_db_identifier(db_name, kind="database name")
    conn.execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        "WHERE datname = %s AND pid <> pg_backend_pid()",
        (db_name,),
    )
    conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(
        sql.Identifier(db_name)))


def provision_site_database(
    admin: psycopg.Connection,
    db_name: str,
    site_password: str,
) -> str:
    """Create role + database owned by the role, return the role name.

    Runtime uses the per-site role (never the superuser) (R2-9).
    """
    validate_db_identifier(db_name, kind="database name")
    role = site_role_name(db_name)
    create_role(admin, role, site_password)
    create_database(admin, db_name, owner=role)
    _verify_provisioning(admin, db_name, role)
    return role


def connect_site(
    cfg: SiteConfig,
) -> psycopg.Connection:
    """Connect to a site database (row factory = dict, autocommit off).

    Bootstrap/migration code drives explicit transactions through
    commit()/rollback().  The advisory lock is session-scoped and must
    be released in the same connection.
    """
    try:
        conn = psycopg.connect(
            _dsn(
                cfg.db_host,
                cfg.db_port,
                cfg.db_user,
                cfg.db_password,
                cfg.db_name,
            ),
            row_factory=dict_row,
            autocommit=False,
        )
    except psycopg.OperationalError as exc:
        raise DatabaseError(
            f"cannot connect to site database {cfg.db_name}: {exc}"
        ) from exc
    try:
        assert_connection_identity(conn, cfg.identity)
        # Identity reads must not leak an implicit transaction to callers.
        conn.rollback()
    except Exception:
        conn.close()
        raise
    return conn


def _row_value(row, key: str, index: int):
    if hasattr(row, "_mapping"):
        return row._mapping[key]
    if isinstance(row, dict):
        return row[key]
    return row[index]


def assert_connection_identity(
    conn, identity: SiteIdentity, *, require_kernel: bool = False
) -> None:
    """Fail closed unless a psycopg/SQLAlchemy connection matches the site."""
    is_sqlalchemy = conn.__class__.__module__.startswith("sqlalchemy")
    if is_sqlalchemy:
        from sqlalchemy import text

        def execute(statement, params=None):
            return conn.execute(text(statement), params or {})
    else:
        execute = conn.execute

    row = execute(
        "SELECT current_database() AS database, current_user AS username"
    ).fetchone()
    kernel = execute("SELECT to_regclass('__kernel_meta') AS kernel").fetchone()
    if row is None:
        raise DatabaseError("database connection identity query returned no row")
    database = _row_value(row, "database", 0)
    username = _row_value(row, "username", 1)
    if database != identity.db_name or username != identity.db_user:
        raise DatabaseError(
            "database connection identity mismatch: "
            f"expected {identity.db_name}/{identity.db_user}, "
            f"got {database}/{username}"
        )
    kernel_exists = kernel is not None and _row_value(kernel, "kernel", 0) is not None
    if not kernel_exists:
        if require_kernel:
            raise DatabaseError("site kernel is not bootstrapped")
        return
    if is_sqlalchemy:
        site_row = execute(
            "SELECT value FROM __kernel_meta WHERE key = :key", {"key": "site_name"}
        ).fetchone()
    else:
        site_row = execute(
            "SELECT value FROM __kernel_meta WHERE key = %s", ("site_name",)
        ).fetchone()
    actual_site = None if site_row is None else _row_value(site_row, "value", 0)
    if actual_site != identity.site_key:
        raise DatabaseError(
            f"kernel site identity mismatch: expected {identity.site_key!r}, "
            f"got {actual_site!r}"
        )


def begin(conn: psycopg.Connection) -> None:
    """Open a transaction.

    connect_site starts with autocommit off, so the first statement
    already runs inside a transaction.  This is a no-op that exists for
    API symmetry with commit()/rollback().
    """
    pass


def commit(conn: psycopg.Connection) -> None:
    conn.commit()


def rollback(conn: psycopg.Connection) -> None:
    conn.rollback()


def advisory_lock(conn: psycopg.Connection, key: int) -> bool:
    """Try to acquire a PostgreSQL advisory lock.  Returns True if held."""
    row = conn.execute("SELECT pg_try_advisory_lock(%s)", (key,)).fetchone()
    if row is None:
        return False
    if isinstance(row, dict):
        return bool(next(iter(row.values())))
    return bool(row[0])


def advisory_unlock(conn: psycopg.Connection, key: int) -> None:
    conn.execute("SELECT pg_advisory_unlock(%s)", (key,))
