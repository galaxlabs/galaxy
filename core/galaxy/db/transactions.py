"""Transaction scope API (Foundation section F3 / doc 37).

Services receive a transaction scope; repositories never commit on their
own.  ``transaction`` yields a connection bound to a single
commit-on-success unit of work.  ``savepoint`` provides a nested rollback
point inside an already-open transaction.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import sqlalchemy as sa


@contextmanager
def transaction(engine: sa.Engine) -> Iterator[sa.engine.Connection]:
    """One commit-on-success transaction scope.

    Commits when the block exits normally, rolls back on any exception.
    """
    with engine.begin() as conn:
        yield conn


@contextmanager
def savepoint(conn: sa.engine.Connection) -> Iterator[sa.engine.Connection]:
    """A nested savepoint inside an open transaction.

    Rolls back only the savepoint on error, leaving the outer transaction
    usable.  Requires a dialect that supports savepoints.
    """
    nested = conn.begin_nested()
    try:
        yield conn
    except Exception:
        nested.rollback()
        raise
    else:
        nested.commit()


def read_only(engine: sa.Engine) -> Iterator[sa.engine.Connection]:
    """Open a connection for read-only work (no commit expected)."""
    with engine.connect() as conn:
        yield conn
