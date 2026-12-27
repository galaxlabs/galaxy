"""Zero-dependency thread-safe per-site PostgreSQL connection pool."""

from __future__ import annotations

import queue
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock
from typing import Any

import psycopg
from psycopg.rows import dict_row

from galaxy.config import SiteConfig
from galaxy.database import _dsn

_POOLS_LOCK = Lock()
_POOLS: dict[str, SiteConnectionPool] = {}


class SiteConnectionPool:
    """Bounded LIFO pool of psycopg connections for a single site database."""

    def __init__(self, dsn: str, *, max_size: int = 10) -> None:
        self._dsn = dsn
        self._max_size = max(1, max_size)
        self._idle: queue.LifoQueue[psycopg.Connection] = queue.LifoQueue(
            maxsize=self._max_size
        )

    def acquire(self) -> psycopg.Connection:
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                return psycopg.connect(self._dsn, row_factory=dict_row)
            if conn.closed or conn.broken:
                continue
            try:
                conn.execute("SELECT 1")
                conn.rollback()
                return conn
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass

    def release(self, conn: psycopg.Connection) -> None:
        if conn.closed or conn.broken:
            return
        try:
            conn.rollback()
        except Exception:
            try:
                conn.close()
            except Exception:
                pass
            return
        try:
            self._idle.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except Exception:
                pass

    def close_all(self) -> None:
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                return
            try:
                conn.close()
            except Exception:
                pass


def get_site_pool(cfg: SiteConfig, *, max_size: int = 10) -> SiteConnectionPool:
    dsn = _dsn(cfg.db_host, cfg.db_port, cfg.db_user, cfg.db_password, cfg.db_name)
    key = f"{cfg.identity.fingerprint}:{dsn}"
    with _POOLS_LOCK:
        pool = _POOLS.get(key)
        if pool is None:
            pool = SiteConnectionPool(dsn, max_size=max_size)
            _POOLS[key] = pool
        return pool


@contextmanager
def pooled_site_connection(cfg: SiteConfig) -> Iterator[psycopg.Connection]:
    """Borrow a clean site DB connection and return it on exit."""
    pool = get_site_pool(cfg)
    conn = pool.acquire()
    try:
        yield conn
    finally:
        pool.release(conn)


def close_all_pools() -> None:
    with _POOLS_LOCK:
        pools = list(_POOLS.values())
        _POOLS.clear()
    for pool in pools:
        pool.close_all()
