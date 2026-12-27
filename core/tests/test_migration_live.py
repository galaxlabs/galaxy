"""Live PostgreSQL F5 migration service tests."""

from __future__ import annotations

import uuid

import pytest
import sqlalchemy as sa
from galaxy.bootstrap.site import bootstrap_site
from galaxy.db.engine import default_registry
from galaxy.migration import (
    MigrationApproval,
    MigrationApprovalError,
    MigrationError,
    MigrationLockError,
    MigrationService,
    StaleMigrationPlanError,
)
from galaxy.model.meta_service import MetaService


def _service(site_config, conn) -> MigrationService:
    result = bootstrap_site(site_config)
    assert result.ok, result.error
    registry = default_registry()
    handle = registry.create_engine(site_config)
    return MigrationService(
        MetaService(conn, site_config.identity), handle, site_config.identity
    )


def _add_doctype(conn, *, name: str = "F5 Customer", table: str = "tabF5Customer"):
    conn.execute(
        'INSERT INTO "__DocType" '
        "(id, name, label, application, module, storage_mode, table_name) "
        "VALUES (%s, %s, %s, %s, %s, 'table', %s)",
        (str(uuid.uuid4()), name, name, "Galaxy Core", "Core", table),
    )
    conn.execute(
        'INSERT INTO "__Metadata Version" '
        "(id, doctype, metadata_version, metadata_hash, customization_version) "
        "VALUES (%s, %s, 1, %s, 0)",
        (str(uuid.uuid4()), name, uuid.uuid4().hex),
    )
    conn.commit()


def _add_field(
    conn,
    *,
    doctype: str = "F5 Customer",
    fieldname: str,
    nullable: bool = True,
    indexed: bool = False,
    unique: bool = False,
):
    parent_id = conn.execute(
        'SELECT id FROM "__DocType" WHERE name = %s', (doctype,)
    ).fetchone()["id"]
    conn.execute(
        'INSERT INTO "__DocField" '
        "(id, name, parent_id, parent_doctype, parent_field, fieldname, label, "
        "fieldtype, nullable, indexed, unique_) VALUES "
        "(%s, %s, %s, 'DocType', 'fields', %s, %s, 'Data', %s, %s, %s)",
        (
            str(uuid.uuid4()),
            f"{doctype}-{fieldname}",
            parent_id,
            fieldname,
            fieldname.title(),
            nullable,
            indexed,
            unique,
        ),
    )
    conn.execute(
        'UPDATE "__Metadata Version" SET metadata_version = metadata_version + 1, '
        "metadata_hash = %s WHERE doctype = %s",
        (uuid.uuid4().hex, doctype),
    )
    conn.commit()


def test_live_create_table_index_apply_and_drift(site_config, conn):
    service = _service(site_config, conn)
    _add_doctype(conn)
    _add_field(conn, fieldname="email", indexed=True)
    plan = service.preview("F5 Customer")
    ops = [operation.kind for operation in plan.operations]
    assert ops[0] == "create_table"
    assert "create_index" in ops
    assert all(operation.risk == "A" for operation in plan.operations)
    record = service.apply(plan.plan_hash, executed_by="Administrator", doctype="F5 Customer")
    assert record["status"] == "applied"
    assert service.detect_drift("F5 Customer").drifted is False
    assert service.history(limit=1)[0]["plan_hash"] == plan.plan_hash

    _add_doctype(conn, name="F5 Unique", table="tabF5Unique")
    _add_field(conn, doctype="F5 Unique", fieldname="email", unique=True)
    unique_plan = service.preview("F5 Unique")
    # Brand-new empty tables classify initial UNIQUE indexes as Class A (v0.19.1).
    assert unique_plan.risk == "A"
    assert any(operation.unique for operation in unique_plan.operations)


def test_live_nullable_add_and_stale_plan(site_config, conn):
    service = _service(site_config, conn)
    _add_doctype(conn)
    first = service.preview("F5 Customer")
    service.apply(first.plan_hash, executed_by="Administrator", doctype="F5 Customer")
    _add_field(conn, fieldname="phone")
    add_plan = service.preview("F5 Customer")
    assert [operation.kind for operation in add_plan.operations] == ["add_column"]
    service.apply(add_plan.plan_hash, executed_by="Administrator", doctype="F5 Customer")

    stable = service.preview("F5 Customer")
    _add_field(conn, fieldname="address")
    with pytest.raises(StaleMigrationPlanError):
        service.apply(stable.plan_hash, executed_by="Administrator", doctype="F5 Customer")


def test_live_destructive_drop_blocked_and_failed_record(site_config, conn):
    service = _service(site_config, conn)
    _add_doctype(conn)
    _add_field(conn, fieldname="legacy")
    initial = service.preview("F5 Customer")
    service.apply(initial.plan_hash, executed_by="Administrator", doctype="F5 Customer")
    conn.execute(
        'DELETE FROM "__DocField" WHERE name = %s',
        ("F5 Customer-legacy",),
    )
    conn.execute(
        'UPDATE "__Metadata Version" SET metadata_version = metadata_version + 1, '
        "metadata_hash = %s WHERE doctype = %s",
        (uuid.uuid4().hex, "F5 Customer"),
    )
    conn.commit()
    destructive = service.preview("F5 Customer")
    assert destructive.risk == "C"
    with pytest.raises(MigrationApprovalError):
        service.apply(
            destructive.plan_hash,
            executed_by="Administrator",
            request_id="drop-blocked",
            doctype="F5 Customer",
        )
    failed = service.history(limit=1)[0]
    assert failed["status"] == "failed"
    assert failed["request_id"] == "drop-blocked"


def test_live_concurrent_lock_and_not_null_failure_record(site_config, conn):
    service = _service(site_config, conn)
    _add_doctype(conn)
    initial = service.preview("F5 Customer")
    service.apply(initial.plan_hash, executed_by="Administrator", doctype="F5 Customer")

    _add_field(conn, fieldname="blocked")
    locked_plan = service.preview("F5 Customer")
    holder = service.engine_handle.engine.connect()
    try:
        assert service.engine_handle.dialect.acquire_migration_lock(holder, service._lock_key())
        holder.commit()
        with pytest.raises(MigrationLockError):
            service.apply(
                locked_plan.plan_hash,
                executed_by="Administrator",
                doctype="F5 Customer",
            )
    finally:
        service.engine_handle.dialect.release_migration_lock(holder, service._lock_key())
        holder.commit()
        holder.close()

    service.apply(
        service.preview("F5 Customer").plan_hash,
        executed_by="Administrator",
        doctype="F5 Customer",
    )
    with service.engine_handle.engine.begin() as connection:
        connection.execute(sa.text(
            'INSERT INTO "tabF5Customer" ("id", "name") VALUES (:id, :name)'
        ), {"id": str(uuid.uuid4()), "name": "F5-EXISTING-1"})
    _add_field(conn, fieldname="required_value", nullable=False)
    not_null = service.preview("F5 Customer")
    assert not_null.risk == "B"
    assert not_null.required_backfill is True
    approval = MigrationApproval(approved_by="Administrator", risk_b_approved=True)
    with pytest.raises(MigrationError, match="migration apply failed"):
        service.apply(
            not_null.plan_hash,
            approval=approval,
            executed_by="Administrator",
            request_id="not-null-failure",
            doctype="F5 Customer",
        )
    failed = service.history(limit=1)[0]
    assert failed["status"] == "failed"
    assert failed["request_id"] == "not-null-failure"
    assert failed["error_message"]
