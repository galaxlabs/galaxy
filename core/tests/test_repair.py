"""R1 repair tests: compiler correctness, hashes, MetaService, metadata sync.

Covers audit findings R1-1 .. R1-7.
"""

from __future__ import annotations

import copy

import pytest
from galaxy.bootstrap.site import bootstrap_site
from galaxy.core.loader import (
    MetadataError,
    install_core_metadata,
    validate_field_definition,
)
from galaxy.core.metadata import CORE_METADATA
from galaxy.model.compiler import compile_doctype
from galaxy.model.meta_service import MetaService

from galaxy.model.field_type_registry import FieldTypeRegistry


def _bootstrap(cfg):
    result = bootstrap_site(cfg)
    assert result.ok, f"bootstrap failed: {result.error}"


def _doctype(name: str) -> dict:
    for dt in CORE_METADATA["doctypes"]:
        if dt["name"] == name:
            return copy.deepcopy(dt)
    raise KeyError(name)


# ---------------------------------------------------------------------------
# R1-2: normal/child system-field injection
# ---------------------------------------------------------------------------

def test_normal_doctype_has_no_child_parent_fields():
    bundle = compile_doctype(_doctype("Application"))
    names = set(bundle.field_map)
    # common system fields present
    for f in ("id", "name", "owner", "created_at", "modified_at", "revision",
              "docstatus", "is_archived"):
        assert f in names, f
    # parent linkage fields ABSENT on a normal document
    for f in ("parent_id", "parent_doctype", "parent_field", "idx"):
        assert f not in names, f


def test_child_doctype_gets_parent_fields():
    child = {
        "name": "Child Row",
        "label": "Child Row",
        "application": "Galaxy Core",
        "kind": "child",
        "is_child": True,
        "storage_mode": "table",
        "table_name": "tabChild Row",
        "fields": [{"fieldname": "value", "label": "Value",
                    "fieldtype": "Data"}],
    }
    bundle = compile_doctype(child)
    names = set(bundle.field_map)
    for f in ("id", "name", "owner", "created_at", "parent_id",
              "parent_doctype", "parent_field", "idx", "value"):
        assert f in names, f


def test_child_doctype_includes_common_and_parent_fields_only():
    child = {
        "name": "Child Row",
        "label": "Child Row",
        "is_child": True,
        "storage_mode": "table",
        "table_name": "tabChild Row",
        "fields": [{"fieldname": "value", "label": "Value",
                    "fieldtype": "Data"}],
    }
    bundle = compile_doctype(child)
    # idx is child-only and must be there
    assert "idx" in bundle.field_map
    # no stray common field missing
    for f in ("id", "name", "owner", "created_at", "modified_at"):
        assert f in bundle.field_map, f


# ---------------------------------------------------------------------------
# R1-3: Table fields are relationships, not columns
# ---------------------------------------------------------------------------

def test_table_field_not_a_db_column():
    parent = {
        "name": "Parent Doc",
        "label": "Parent Doc",
        "kind": "master",
        "storage_mode": "table",
        "table_name": "tabParent Doc",
        "fields": [
            {"fieldname": "title", "label": "Title", "fieldtype": "Data"},
            {"fieldname": "items", "label": "Items", "fieldtype": "Table",
             "child_doctype": "Child Row", "options": "Child Row"},
        ],
    }
    bundle = compile_doctype(parent)
    items = bundle.field_map["items"]
    assert items.is_child_table is True
    assert items.is_relation is True
    assert items.creates_column is False
    assert items.storage_kind == "child_table"
    col_names = {f.fieldname for f in bundle.db_columns()}
    assert "title" in col_names
    assert "items" not in col_names


def test_layout_field_not_a_db_column():
    dt = _doctype("DocType")
    dt["fields"].append({"fieldname": "sb_main", "label": "Main",
                         "fieldtype": "Section Break"})
    bundle = compile_doctype(dt)
    assert bundle.field_map["sb_main"].creates_column is False
    assert bundle.field_map["sb_main"].storage_kind == "layout"


# ---------------------------------------------------------------------------
# R1-4: Secret sensitive_default
# ---------------------------------------------------------------------------

def test_secret_field_is_sensitive_by_default():
    dt = _doctype("Application")
    dt["fields"].append({"fieldname": "api_token", "label": "API Token",
                         "fieldtype": "Secret"})
    bundle = compile_doctype(dt)
    assert bundle.field_map["api_token"].sensitive is True


def test_non_secret_field_not_sensitive():
    bundle = compile_doctype(_doctype("DocType"))
    assert bundle.field_map["label"].sensitive is False


# ---------------------------------------------------------------------------
# R1-5: complete effective hash + separate schema hash
# ---------------------------------------------------------------------------

def test_effective_hash_changes_when_hidden_changes():
    plain = compile_doctype(_doctype("DocType"))
    changed = _doctype("DocType")
    for f in changed["fields"]:
        if f["fieldname"] == "label":
            f["hidden"] = True
    overridden = compile_doctype(changed)
    assert plain.effective_metadata_hash != overridden.effective_metadata_hash


def test_effective_hash_changes_on_label_change():
    plain = compile_doctype(_doctype("DocType"))
    changed = _doctype("DocType")
    for f in changed["fields"]:
        if f["fieldname"] == "label":
            f["label"] = "Renamed"
    overridden = compile_doctype(changed)
    assert plain.effective_metadata_hash != overridden.effective_metadata_hash


def test_schema_hash_stable_across_ui_changes():
    plain = compile_doctype(_doctype("DocType"))
    changed = _doctype("DocType")
    for f in changed["fields"]:
        if f["fieldname"] == "label":
            f["hidden"] = True  # UI-only change
    overridden = compile_doctype(changed)
    assert plain.schema_hash == overridden.schema_hash


def test_schema_hash_changes_on_required_change():
    plain = compile_doctype(_doctype("DocType"))
    changed = _doctype("DocType")
    for f in changed["fields"]:
        if f["fieldname"] == "namespace":  # not required in baseline
            f["required"] = True
    overridden = compile_doctype(changed)
    assert plain.schema_hash != overridden.schema_hash


def test_hashes_stable_across_compiles():
    a = compile_doctype(_doctype("DocType"))
    b = compile_doctype(_doctype("DocType"))
    assert a.effective_metadata_hash == b.effective_metadata_hash
    assert a.schema_hash == b.schema_hash


# ---------------------------------------------------------------------------
# R1-6: Metadata Version populated during install
# ---------------------------------------------------------------------------

def test_metadata_version_populated(site_config, conn):
    _bootstrap(site_config)
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=CORE_METADATA, auto_commit=True)
    row = conn.execute(
        'SELECT metadata_version, metadata_hash, customization_version '
        'FROM "__Metadata Version" WHERE doctype = %s', ("DocType",)
    ).fetchone()
    assert row
    assert row["metadata_version"] == 1
    assert row["metadata_hash"]
    assert row["customization_version"] == 0


def test_metadata_version_rows_for_each_doctype(site_config, conn):
    _bootstrap(site_config)
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=CORE_METADATA, auto_commit=True)
    rows = conn.execute(
        'SELECT doctype FROM "__Metadata Version" ORDER BY doctype'
    ).fetchall()
    names = {r["doctype"] for r in rows}
    assert {"Application", "DocType", "DocField", "Module Def"} <= names


# ---------------------------------------------------------------------------
# R1-7: deterministic sync (upsert, not DO NOTHING)
# ---------------------------------------------------------------------------

def test_sync_updates_changed_label(site_config, conn):
    _bootstrap(site_config)
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=CORE_METADATA, auto_commit=True)
    # simulate a package change: label of Application changes
    changed = copy.deepcopy(CORE_METADATA)
    for app in changed["applications"]:
        if app["app_name"] == "galaxy_core":
            app["label"] = "Galaxy Core RENAMED"
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=changed, auto_commit=True)
    row = conn.execute(
        'SELECT label FROM "__Application" WHERE app_name = %s',
        ("galaxy_core",),
    ).fetchone()
    assert row["label"] == "Galaxy Core RENAMED"


def test_sync_updates_changed_field(site_config, conn):
    _bootstrap(site_config)
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=CORE_METADATA, auto_commit=True)
    changed = copy.deepcopy(CORE_METADATA)
    for dt in changed["doctypes"]:
        if dt["name"] == "DocType":
            for f in dt["fields"]:
                if f["fieldname"] == "label":
                    f["label"] = "Label X"
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=changed, auto_commit=True)
    row = conn.execute(
        'SELECT f.label FROM "__DocField" f '
        'JOIN "__DocType" d ON d.id = f.parent_id '
        "WHERE d.name = 'DocType' AND f.parent_field = 'fields' "
        "AND f.fieldname = 'label'"
    ).fetchone()
    assert row["label"] == "Label X"


def test_sync_does_not_duplicate_rows(site_config, conn):
    _bootstrap(site_config)
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=CORE_METADATA, auto_commit=True)
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=CORE_METADATA, auto_commit=True)
    row = conn.execute('SELECT COUNT(*) AS n FROM "__Application"').fetchone()
    assert row["n"] == 1
    row = conn.execute(
        'SELECT COUNT(*) AS n FROM "__DocField" f '
        'JOIN "__DocType" d ON d.id = f.parent_id '
        "WHERE d.name = 'DocType' AND f.parent_field = 'fields'"
    ).fetchone()
    assert row["n"] > 0


# ---------------------------------------------------------------------------
# R1-1: MetaService is the runtime metadata authority
# ---------------------------------------------------------------------------

def test_meta_service_returns_compiled_bundle(site_config, conn):
    _bootstrap(site_config)
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=CORE_METADATA, auto_commit=True)
    service = MetaService(conn, site_config.identity)
    bundle = service.get_meta("DocType")
    assert bundle.doctype == "DocType"
    assert bundle.table_name == "__DocType"
    assert bundle.effective_metadata_hash
    # fieldmap contains declared + system fields
    assert "label" in bundle.field_map
    assert "created_at" in bundle.field_map


def test_meta_service_reflects_synced_field_change(site_config, conn):
    _bootstrap(site_config)
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=CORE_METADATA, auto_commit=True)
    changed = copy.deepcopy(CORE_METADATA)
    for dt in changed["doctypes"]:
        if dt["name"] == "DocType":
            for f in dt["fields"]:
                if f["fieldname"] == "label":
                    f["label"] = "Label Y"
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=changed, auto_commit=True)
    service = MetaService(conn, site_config.identity)
    bundle = service.get_meta("DocType")
    assert bundle.field_map["label"].label == "Label Y"


def test_meta_service_list_compiles_all(site_config, conn):
    _bootstrap(site_config)
    install_core_metadata(conn, site_name=site_config.site_name,
                          metadata=CORE_METADATA, auto_commit=True)
    service = MetaService(conn, site_config.identity)
    bundles = service.list_meta()
    expected = {
        "Application", "Module Def", "DocType", "DocField",
        "Metadata Version", "Migration Record", "Metadata Draft",
        "Custom Field", "Property Override", "Installed Application",
        "DocPerm", "DocAction", "DocLink", "DocState", "DocView",
        "DocIndex", "DocConstraint",
        "Role", "User", "User Role", "User Permission", "Session",
        "Print Format", "Part Registry", "Audit Log", "Event Outbox", "Job",
    }
    assert expected.issubset({b.doctype for b in bundles})


# ---------------------------------------------------------------------------
# R1-17/R1-18: validation
# ---------------------------------------------------------------------------

def test_loader_rejects_table_field_without_child_doctype(site_config, conn):
    dt = {
        "name": "Bad Parent",
        "label": "Bad Parent",
        "storage_mode": "table",
        "table_name": "tabBadParent",
        "fields": [{"fieldname": "items", "fieldtype": "Table"}],
    }
    with pytest.raises(MetadataError):
        install_core_metadata(
            conn, site_name=site_config.site_name,
            metadata={"applications": [], "modules": [],
                      "doctypes": [dt]},
            auto_commit=False,
        )


def test_loader_rejects_indexed_table_field():
    registry = FieldTypeRegistry.instance()
    with pytest.raises(MetadataError):
        validate_field_definition(
            {"fieldname": "items", "fieldtype": "Table",
             "child_doctype": "Child", "options": "Child",
             "indexed": True},
            registry,
        )


def test_loader_rejects_unknown_application_reference(site_config, conn):
    dt = {
        "name": "Orphan Doc",
        "label": "Orphan Doc",
        "application": "No Such App",
        "storage_mode": "table",
        "table_name": "tabOrphanDoc",
        "fields": [],
    }
    with pytest.raises(MetadataError):
        install_core_metadata(
            conn, site_name=site_config.site_name,
            metadata={"applications": [], "modules": [], "doctypes": [dt]},
            auto_commit=False,
        )
