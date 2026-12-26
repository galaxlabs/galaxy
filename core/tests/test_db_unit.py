"""F3 unit tests: capabilities, identifier policy, dialect DDL/type logic.

These run without a live database.  Live PostgreSQL behavior is covered in
``test_db_live.py``.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from galaxy.db.capabilities import (
    CONFORMANT,
    SUPPORTED,
    Capabilities,
    UnknownCapabilityError,
)
from galaxy.db.dialects.base import DialectError, GalaxyDialect
from galaxy.db.dialects.mysql import MySQLDialect
from galaxy.db.dialects.postgres import PostgresDialect
from galaxy.db.identifiers import (
    IDENTIFIER_CATEGORIES,
    InvalidIdentifierError,
    default_policy,
)

# ---------------------------------------------------------------------------
# Capabilities
# ---------------------------------------------------------------------------

def test_capabilities_supports_known_feature():
    caps = Capabilities(json=True, advisory_lock=True, support_level=CONFORMANT)
    assert caps.supports("json") is True
    assert caps.supports("advisory_lock") is True
    assert caps.supports("partial_index") is False


def test_capabilities_unknown_feature_raises():
    caps = Capabilities()
    with pytest.raises(UnknownCapabilityError):
        caps.supports("not_a_capability")


def test_capabilities_invalid_support_level_raises():
    with pytest.raises(ValueError):
        Capabilities(support_level="bogus")


def test_capabilities_to_dict_roundtrip():
    caps = Capabilities(json=True, returning=True, support_level=SUPPORTED)
    d = caps.to_dict()
    assert d["json"] is True
    assert d["returning"] is True
    assert d["support_level"] == SUPPORTED
    assert d["partial_index"] is False


# ---------------------------------------------------------------------------
# Identifier policy
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("category", sorted(IDENTIFIER_CATEGORIES))
def test_policy_known_categories(category):
    policy = default_policy()
    assert policy.rule(category).max_length > 0


@pytest.mark.parametrize("name,category", [
    ("galaxy_demo_local", "database"),
    ("default.local", "site"),
    ("Module Def", "doctype_key"),
    ("credit_limit", "fieldname"),
    ("galaxy_core", "app"),
    ("core", "module"),
    ("tab_customer", "table"),
])
def test_policy_accepts_valid(name, category):
    assert default_policy().validate(name, category) == name


@pytest.mark.parametrize("name,category", [
    ('x"y', "database"),
    ("UPPER", "database"),
    ("1leading", "database"),
    ("has space", "fieldname"),
    ("x" * 64, "database"),
    ("drop;--", "table"),
])
def test_policy_rejects_invalid(name, category):
    with pytest.raises(InvalidIdentifierError):
        default_policy().validate(name, category)


def test_policy_unknown_category_raises():
    with pytest.raises(InvalidIdentifierError):
        default_policy().validate("x", "not_a_category")


# ---------------------------------------------------------------------------
# PostgreSQL dialect (pure logic, no DB)
# ---------------------------------------------------------------------------

def test_pg_name_and_capabilities():
    pg = PostgresDialect()
    assert pg.name() == "postgresql"
    assert pg.supports("json") is True
    assert pg.supports("advisory_lock") is True
    assert pg.supports("transactional_ddl") is True
    assert pg.capabilities.support_level == CONFORMANT


def test_pg_quote_identifier():
    pg = PostgresDialect()
    assert pg.quote_identifier("customer") == '"customer"'
    with pytest.raises(DialectError):
        pg.quote_identifier('bad"name')


def test_pg_normalize_identifier_sanitizes_and_rejects():
    pg = PostgresDialect()
    assert pg.normalize_identifier("Bad Name") == "bad_name"
    assert pg.normalize_identifier("__Module Def_name_application_key") == "__module_def_name_application_key"
    with pytest.raises(DialectError):
        pg.normalize_identifier("123invalid")
    with pytest.raises(DialectError):
        pg.normalize_identifier("has-hyphen")


def test_pg_map_field_type():
    pg = PostgresDialect()
    assert pg.map_field_type(SimpleNamespace(fieldtype="Data")) == "TEXT"
    assert pg.map_field_type(SimpleNamespace(fieldtype="Check")) == "BOOLEAN"
    assert pg.map_field_type(SimpleNamespace(fieldtype="Datetime")) == "TIMESTAMPTZ"
    assert pg.map_field_type(SimpleNamespace(fieldtype="JSON")) == "JSONB"
    assert pg.map_field_type(
        SimpleNamespace(fieldtype="Currency", precision=18, scale=6)
    ) == "NUMERIC(18,6)"


def test_pg_map_field_type_unknown_raises():
    pg = PostgresDialect()
    with pytest.raises(DialectError):
        pg.map_field_type(SimpleNamespace(fieldtype="NotAType"))


def test_pg_compile_add_column():
    pg = PostgresDialect()
    sql = pg.compile_add_column({
        "table": "customer",
        "column": {"name": "credit_limit", "logical_type": "Currency",
                   "nullable": True, "precision": 18, "scale": 6},
    })
    assert sql == (
        'ALTER TABLE "customer" ADD COLUMN "credit_limit" NUMERIC(18,6)'
    )


def test_pg_compile_create_table():
    pg = PostgresDialect()
    stmts = pg.compile_create_table({
        "table": "customer",
        "columns": [
            {"name": "name", "logical_type": "Data", "nullable": False},
            {"name": "age", "logical_type": "Int", "nullable": True},
        ],
    })
    assert len(stmts) == 1
    assert 'CREATE TABLE IF NOT EXISTS "customer"' in stmts[0]
    assert '"name" TEXT NOT NULL' in stmts[0]
    assert '"age" INTEGER' in stmts[0]


def test_pg_compile_index_unique():
    pg = PostgresDialect()
    sql = pg.compile_index({
        "table": "customer", "name": "uniq_email",
        "columns": ["email"], "unique": True,
    })
    assert sql == (
        'CREATE UNIQUE INDEX IF NOT EXISTS "uniq_email" ON "customer" '
        '("email")'
    )


def test_pg_compile_constraint_foreign_key():
    pg = PostgresDialect()
    sql = pg.compile_constraint({
        "table": "order", "name": "fk_customer", "kind": "foreign_key",
        "columns": ["customer"], "referred_table": "customer",
        "referred_columns": ["name"],
    })
    assert 'FOREIGN KEY ("customer") REFERENCES "customer" ("name")' in sql


# ---------------------------------------------------------------------------
# MySQL dialect (pure logic, no DB / no driver)
# ---------------------------------------------------------------------------

def test_mysql_name_and_capabilities():
    my = MySQLDialect()
    assert my.name() == "mariadb"
    assert my.supports("json") is True
    assert my.supports("advisory_lock") is True
    assert my.supports("transactional_ddl") is False
    assert my.supports("schema_tenants") is False
    assert my.capabilities.support_level == SUPPORTED


def test_mysql_quote_identifier_backticks():
    my = MySQLDialect()
    assert my.quote_identifier("customer") == "`customer`"
    with pytest.raises(DialectError):
        my.quote_identifier("bad`name")


def test_mysql_map_field_type():
    my = MySQLDialect()
    assert my.map_field_type(SimpleNamespace(fieldtype="Check")) == "TINYINT(1)"
    assert my.map_field_type(SimpleNamespace(fieldtype="Datetime")) == "DATETIME(6)"
    assert my.map_field_type(SimpleNamespace(fieldtype="JSON")) == "JSON"
    assert my.map_field_type(
        SimpleNamespace(fieldtype="Currency", precision=18, scale=6)
    ) == "DECIMAL(18,6)"


def test_mysql_normalize_boolean():
    my = MySQLDialect()
    assert my.normalize_boolean(True) == 1
    assert my.normalize_boolean(0) == 0


def test_mysql_compile_add_column():
    my = MySQLDialect()
    sql = my.compile_add_column({
        "table": "customer",
        "column": {"name": "credit_limit", "logical_type": "Currency",
                   "nullable": True, "precision": 18, "scale": 6},
    })
    assert sql == (
        "ALTER TABLE `customer` ADD COLUMN `credit_limit` DECIMAL(18,6)"
    )


def test_dialect_contract_is_abstract():
    import inspect

    assert inspect.isabstract(GalaxyDialect)
