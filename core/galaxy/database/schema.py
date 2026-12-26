"""Identifier quoting and safe SQL fragment helpers."""

from __future__ import annotations


def quote_ident(name: str) -> str:
    """Quote a PostgreSQL identifier, refusing injection patterns.

    Only simple identifiers are allowed; anything else raises ValueError.
    """
    if not name or len(name) > 63:
        raise ValueError(f"invalid identifier length: {name!r}")
    if not all(c.isalnum() or c == "_" for c in name):
        raise ValueError(f"invalid identifier characters: {name!r}")
    return '"' + name + '"'
