"""Galaxy database abstraction layer (Foundation milestone F3).

SQLAlchemy Core is the database toolkit; Galaxy metadata stays the source
of truth (FD-002, FD-003, FD-004).  This package provides:

    capabilities   dialect capability reporting
    identifiers    IdentifierPolicy for physical/logical names
    engine         DatabaseEngineRegistry (per-site engine handles)
    transactions   transaction scope API
    introspection  normalized ActualSchema
    dialects/      GalaxyDialect contract + PostgreSQL/MariaDB adapters

The legacy ``galaxy.database`` psycopg layer remains in place during the
migration to this abstraction; nothing here re-merges metadata.
"""

from galaxy.db.capabilities import (
    CAPABILITY_NAMES,
    CONFORMANT,
    EXPERIMENTAL,
    SUPPORT_LEVELS,
    SUPPORTED,
    Capabilities,
    UnknownCapabilityError,
)
from galaxy.db.engine import (
    DEFAULT_HANDLE_MAX_AGE,
    DatabaseEngineRegistry,
    EngineHandle,
    default_registry,
)
from galaxy.db.identifiers import (
    IDENTIFIER_CATEGORIES,
    IdentifierPolicy,
    IdentifierRule,
    InvalidIdentifierError,
    default_policy,
)
from galaxy.db.introspection import (
    ActualSchema,
    ColumnSchema,
    ForeignKeySchema,
    IndexSchema,
)

__all__ = [
    "CAPABILITY_NAMES",
    "CONFORMANT",
    "DEFAULT_HANDLE_MAX_AGE",
    "EXPERIMENTAL",
    "IDENTIFIER_CATEGORIES",
    "SUPPORTED",
    "SUPPORT_LEVELS",
    "ActualSchema",
    "Capabilities",
    "ColumnSchema",
    "DatabaseEngineRegistry",
    "EngineHandle",
    "ForeignKeySchema",
    "IdentifierPolicy",
    "IdentifierRule",
    "IndexSchema",
    "InvalidIdentifierError",
    "UnknownCapabilityError",
    "default_policy",
    "default_registry",
]
