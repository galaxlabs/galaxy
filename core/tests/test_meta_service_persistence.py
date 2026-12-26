"""F4 persisted metadata overlay and compiled-cache integration tests."""

from __future__ import annotations

import uuid

import pytest
from galaxy.bootstrap.site import bootstrap_site
from galaxy.model.compiler import MetadataOverlayError
from galaxy.model.meta_service import MetaContext, MetaService


def _bootstrap(config):
    result = bootstrap_site(config)
    assert result.ok, result.error


def _custom_field(conn, name, *, fieldname, insert_after=None, enabled=True,
                  version=1, idx=0):
    conn.execute(
        'INSERT INTO "__Custom Field" '
        '(id, name, target_doctype, fieldname, label, fieldtype, insert_after, '
        'idx, enabled, customization_version) '
        'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
        (str(uuid.uuid4()), name, "Application", fieldname, fieldname.title(),
         "Data", insert_after, idx, enabled, version),
    )


def _override(conn, name, *, property_name, value, enabled=True, version=1):
    conn.execute(
        'INSERT INTO "__Property Override" '
        '(id, name, target_doctype, fieldname, property, property_value, '
        'enabled, customization_version) '
        'VALUES (%s, %s, %s, %s, %s, %s, %s, %s)',
        (str(uuid.uuid4()), name, "Application", "label", property_name,
         value, enabled, version),
    )


def test_kernel_v3_tables_and_metadata_version_hashes(site_config, conn):
    _bootstrap(site_config)
    columns = {
        row["column_name"]
        for row in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = %s",
            ("__Metadata Version",),
        ).fetchall()
    }
    assert {
        "standard_version", "schema_hash", "ui_hash", "permission_hash",
        "source_app", "source_app_version", "compiled_at", "installed_at",
    } <= columns
    for table in ("__Custom Field", "__Property Override"):
        assert conn.execute(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name = %s", (table,)
        ).fetchone()

    row = conn.execute(
        'SELECT metadata_hash, schema_hash, ui_hash, permission_hash, '
        'standard_version, source_app, source_app_version, compiled_at, '
        'installed_at FROM "__Metadata Version" WHERE doctype = %s',
        ("Application",),
    ).fetchone()
    assert all(row[key] for key in (
        "metadata_hash", "schema_hash", "ui_hash", "permission_hash",
        "source_app", "source_app_version", "compiled_at", "installed_at",
    ))
    assert row["standard_version"] == 1


def test_persisted_overlays_order_and_disabled_rows(site_config, conn):
    _bootstrap(site_config)
    _custom_field(conn, "cf-second", fieldname="custom_second",
                  insert_after="app_name", idx=20)
    _custom_field(conn, "cf-first", fieldname="custom_first",
                  insert_after="app_name", idx=10)
    _custom_field(conn, "cf-disabled", fieldname="custom_disabled",
                  insert_after="app_name", enabled=False, version=2)
    _override(conn, "po-label", property_name="label", value="Site Label")
    _override(conn, "po-disabled", property_name="hidden", value="true",
              enabled=False, version=2)
    conn.commit()

    bundle = MetaService(conn, site_config.identity).get_meta("Application")
    names = [field.fieldname for field in bundle.fields]
    anchor = names.index("app_name")
    assert names[anchor:anchor + 3] == [
        "app_name", "custom_first", "custom_second",
    ]
    assert "custom_disabled" not in bundle.field_map
    assert bundle.field_map["label"].label == "Site Label"
    assert bundle.field_map["label"].hidden is False
    assert bundle.customization_version == 1


def test_persisted_duplicate_and_unsupported_overlays_fail(site_config, conn):
    _bootstrap(site_config)
    _custom_field(conn, "cf-one", fieldname="duplicate")
    _custom_field(conn, "cf-two", fieldname="duplicate")
    conn.commit()
    with pytest.raises(MetadataOverlayError, match="duplicate Custom Field"):
        MetaService(conn, site_config.identity).get_meta("Application")

    conn.execute('DELETE FROM "__Custom Field"')
    _override(conn, "po-unsupported", property_name="fieldtype", value="Text")
    conn.commit()
    with pytest.raises(MetadataOverlayError, match="unsupported"):
        MetaService(conn, site_config.identity).get_meta("Application")

    conn.execute('DELETE FROM "__Property Override"')
    _override(conn, "po-one", property_name="label", value="One")
    _override(conn, "po-two", property_name="label", value="Two")
    conn.commit()
    with pytest.raises(MetadataOverlayError, match="duplicate Property Override"):
        MetaService(conn, site_config.identity).get_meta("Application")


def test_cache_invalidation_and_context_api(site_config, conn, monkeypatch):
    _bootstrap(site_config)
    _override(conn, "po-label", property_name="label", value="Before")
    conn.commit()

    import galaxy.model.meta_service as meta_service_module

    calls = 0
    original_compile = meta_service_module.compile_doctype

    def counted_compile(*args, **kwargs):
        nonlocal calls
        calls += 1
        return original_compile(*args, **kwargs)

    monkeypatch.setattr(meta_service_module, "compile_doctype", counted_compile)
    service = MetaService(conn, site_config.identity)
    context = MetaContext(
        site=site_config.site_name,
        fingerprint=site_config.identity.fingerprint,
        principal="Administrator",
    )
    first = service.get_meta(context, "Application")
    second = service.get_meta(context, "Application")
    assert first is second
    assert calls == 1
    assert service.get_field(context, "Application", "label").label == "Before"
    assert service.get_fields(context, "Application") is first.fields
    assert service.get_storage_schema(context, "Application") == first.storage_schema
    assert service.get_hashes(context, "Application")["schema_hash"]
    assert isinstance(service.get_relations(context, "Application"), tuple)
    assert "Data" in service.list_field_types()

    conn.execute(
        'UPDATE "__Property Override" SET property_value = %s WHERE name = %s',
        ("After", "po-label"),
    )
    conn.commit()
    assert service.get_meta(context, "Application") is first
    service.invalidate(context, "Application")
    refreshed = service.get_meta(context, "Application")
    assert refreshed.field_map["label"].label == "After"
    assert calls == 2

    other_principal = MetaContext(
        site=site_config.site_name,
        fingerprint=site_config.identity.fingerprint,
        principal="User",
    )
    assert service.get_meta(other_principal, "Application") is not refreshed
    with pytest.raises(ValueError, match="does not match"):
        service.get_meta(
            MetaContext(site="other.local", fingerprint="other"), "Application"
        )


def test_metaservice_loads_complete_doctype_aggregate(site_config, conn):
    _bootstrap(site_config)
    bundle = MetaService(conn, site_config.identity).get_meta("DocType")
    assert bundle.doctype_properties["lifecycle_mode"] == "simple"
    assert bundle.doctype_properties["default_sort_field"] == "name"
    assert bundle.field_map["fields"].child_doctype == "DocField"
    assert bundle.field_map["constraints"].child_doctype == "DocConstraint"
    assert bundle.layout.tabs
