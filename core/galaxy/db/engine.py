"""DatabaseEngineRegistry (Foundation section 11, F3).

One engine per site, cached by site identity.  No single global engine is
used blindly for every site: the request flow resolves site/tenant first,
then obtains that site's engine handle.  Handles have a bounded lifetime,
explicit dispose, a health check, and pool settings chosen by environment.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import sqlalchemy as sa

from galaxy.config import SiteIdentity
from galaxy.database import assert_connection_identity
from galaxy.db.dialects.base import GalaxyDialect

# Default bounded lifetime for a cached engine handle (seconds).
DEFAULT_HANDLE_MAX_AGE = 3600.0


@dataclass
class EngineHandle:
    """A cached SQLAlchemy engine bound to one site and its dialect."""

    identity: SiteIdentity
    fingerprint: str
    db_name: str
    db_user: str
    engine: sa.Engine
    dialect: GalaxyDialect
    created_at: float = field(default_factory=time.monotonic)

    def is_expired(self, max_age: float = DEFAULT_HANDLE_MAX_AGE) -> bool:
        return (time.monotonic() - self.created_at) > max_age

    def dispose(self) -> None:
        self.engine.dispose()

    def health_check(self) -> bool:
        try:
            with self.engine.connect() as conn:
                assert_connection_identity(conn, self.identity, require_kernel=True)
            return True
        except Exception:
            return False

    @property
    def site(self) -> str:
        return self.identity.site_key


def _pool_kwargs(site_config) -> dict:
    """Pool settings by environment (section 11)."""
    runtime = getattr(site_config, "runtime", None)
    production = bool(getattr(runtime, "production_mode", False))
    if production:
        return {"pool_size": 10, "max_overflow": 20, "pool_pre_ping": True}
    return {"pool_size": 5, "max_overflow": 10, "pool_pre_ping": True}


class DatabaseEngineRegistry:
    """Per-site engine cache plus dialect registration."""

    def __init__(self) -> None:
        self._dialects: dict[str, GalaxyDialect] = {}
        self._handles: dict[str, EngineHandle] = {}

    # -- dialect registration ----------------------------------------------
    def register_dialect(self, name: str, adapter: GalaxyDialect) -> None:
        self._dialects[name] = adapter

    def get_dialect(self, name: str) -> GalaxyDialect:
        try:
            return self._dialects[name]
        except KeyError:
            raise KeyError(
                f"no dialect registered for {name!r}; registered: "
                f"{sorted(self._dialects)}"
            ) from None

    def dialect_names(self) -> list[str]:
        return sorted(self._dialects)

    # -- engine lifecycle ---------------------------------------------------
    def create_engine(self, site_config) -> EngineHandle:
        """Create (and cache) an engine handle for a site."""
        identity = site_config.identity
        site = identity.site_key
        existing = self._handles.get(site)
        if existing is not None and existing.fingerprint != identity.fingerprint:
            raise RuntimeError(
                f"site identity changed for {site!r}; dispose the stale engine first"
            )
        if existing is not None and not existing.is_expired():
            return existing
        if existing is not None:
            existing.dispose()

        dialect = self.get_dialect(site_config.db_type)
        url = dialect.connection_url(site_config)
        engine = sa.create_engine(url, **_pool_kwargs(site_config))

        def verify_connection(dbapi_connection, _connection_record) -> None:
            assert_connection_identity(dbapi_connection, identity)
            dbapi_connection.rollback()

        sa.event.listen(engine, "connect", verify_connection)
        handle = EngineHandle(
            identity=identity,
            fingerprint=identity.fingerprint,
            db_name=identity.db_name,
            db_user=identity.db_user,
            engine=engine,
            dialect=dialect,
        )
        self._handles[site] = handle
        return handle

    def get_engine(self, site: str) -> EngineHandle:
        try:
            handle = self._handles[site]
        except KeyError:
            raise KeyError(
                f"no engine for site {site!r}; call create_engine first"
            ) from None
        if handle.is_expired():
            handle.dispose()
            del self._handles[site]
            raise KeyError(f"engine for site {site!r} expired")
        return handle

    def dispose_engine(self, site: str) -> None:
        handle = self._handles.pop(site, None)
        if handle is not None:
            handle.dispose()

    def dispose_all(self) -> None:
        for site in list(self._handles):
            self.dispose_engine(site)

    # -- health / capabilities ---------------------------------------------
    def health_check(self, site: str) -> bool:
        try:
            return self.get_engine(site).health_check()
        except KeyError:
            return False

    def get_capabilities(self, site: str):
        return self.get_engine(site).dialect.capabilities


def default_registry() -> DatabaseEngineRegistry:
    """Registry preloaded with known SQL dialect compilers."""
    from galaxy.db.dialects.mysql import MySQLDialect
    from galaxy.db.dialects.postgres import PostgresDialect

    registry = DatabaseEngineRegistry()
    registry.register_dialect("postgresql", PostgresDialect())
    registry.register_dialect("mariadb", MySQLDialect())
    return registry
