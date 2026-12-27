"""The single runtime gateway for installed, compiled metadata."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

import psycopg

from galaxy.config import SiteIdentity
from galaxy.database import assert_connection_identity
from galaxy.model.compiler import CompiledMetaBundle, compile_doctype
from galaxy.model.field_type_registry import FieldTypeRegistry

AGGREGATE_TABLES = {
    "permissions": "__DocPerm", "actions": "__DocAction",
    "links": "__DocLink", "states": "__DocState", "views": "__DocView",
    "indexes": "__DocIndex", "constraints": "__DocConstraint",
}


@dataclass(frozen=True)
class MetaContext:
    """Identity inputs that can affect metadata compilation/projection."""

    site: str
    fingerprint: str
    tenant: str | None = None
    principal: str | None = None
    permission_version: int = 0


@dataclass
class MetaService:
    """Read installed metadata and cache only immutable compiled bundles."""

    conn: psycopg.Connection
    identity: SiteIdentity
    registry: FieldTypeRegistry = field(default_factory=FieldTypeRegistry.instance)
    default_context: MetaContext | None = None
    _cache: dict[tuple[Any, ...], CompiledMetaBundle] = field(
        default_factory=dict, init=False, repr=False
    )
    def __post_init__(self) -> None:
        assert_connection_identity(self.conn, self.identity, require_kernel=True)
        if self.default_context is not None:
            self._validated_context(self.default_context)

    def _doctype_row(self, name: str) -> dict | None:
        return self.conn.execute(
            'SELECT d.* FROM "__DocType" d WHERE d.name = %s AND '
            '(d.application = \'Galaxy Core\' OR NOT EXISTS ('
            'SELECT 1 FROM "__Installed Application" a '
            'WHERE a.application = d.application AND a.enabled = FALSE))',
            (name,),
        ).fetchone()

    def _doctype_rows(self) -> list[dict]:
        return self.conn.execute(
            'SELECT d.* FROM "__DocType" d '
            "WHERE d.application = 'Galaxy Core' OR NOT EXISTS ("
            'SELECT 1 FROM "__Installed Application" a '
            'WHERE a.application = d.application AND a.enabled = FALSE) '
            "ORDER BY name"
        ).fetchall()

    def _field_rows(self, doctype: str) -> list[dict]:
        return self.conn.execute(
            'SELECT f.* FROM "__DocField" f '
            'JOIN "__DocType" d ON d.id = f.parent_id '
            'WHERE d.name = %s AND f.parent_field = \'fields\' '
            'ORDER BY f.idx, f.fieldname',
            (doctype,),
        ).fetchall()

    def _aggregate_rows(self, doctype: str, collection: str) -> list[dict]:
        table = AGGREGATE_TABLES[collection]
        rows = self.conn.execute(
            f'SELECT c.* FROM "{table}" c '
            'JOIN "__DocType" d ON d.id = c.parent_id '
            'WHERE d.name = %s AND c.parent_doctype = \'DocType\' '
            'AND c.parent_field = %s ORDER BY c.idx, c.name',
            (doctype, collection),
        ).fetchall()
        return [self._normalize_child_row(dict(row)) for row in rows]

    def _custom_field_rows(self, doctype: str) -> list[dict]:
        rows = self.conn.execute(
            'SELECT * FROM "__Custom Field" '
            "WHERE target_doctype = %s AND enabled = TRUE "
            "ORDER BY customization_version, idx, fieldname, name",
            (doctype,),
        ).fetchall()
        overlays = []
        for row in rows:
            overlay = self._field_to_def(row)
            overlay["insert_after"] = row["insert_after"]
            overlay["enabled"] = row["enabled"]
            overlays.append(overlay)
        return overlays

    def _property_override_rows(self, doctype: str) -> list[dict]:
        rows = self.conn.execute(
            'SELECT * FROM "__Property Override" '
            "WHERE target_doctype = %s AND enabled = TRUE "
            "ORDER BY customization_version, fieldname, property, name",
            (doctype,),
        ).fetchall()
        return [
            {
                "fieldname": row["fieldname"],
                row["property"]: self._property_value(row["property_value"]),
            }
            for row in rows
        ]

    def get_meta(
        self,
        context_or_doctype: MetaContext | str,
        doctype: str | None = None,
        *,
        context: MetaContext | None = None,
    ) -> CompiledMetaBundle:
        """Return effective metadata; supports both get_meta(doctype) and
        get_meta(context, doctype)."""
        resolved_context, name = self._resolve_request(
            context_or_doctype, doctype, context
        )
        version = self._version_token(name)
        key = (
            self.identity.fingerprint,
            resolved_context.site,
            resolved_context.tenant,
            resolved_context.principal,
            resolved_context.permission_version,
            name,
            version,
            self.registry.generation,
        )
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        row = self._doctype_row(name)
        if not row:
            raise KeyError(f"unknown doctype: {name}")
        definition = dict(row)
        definition["search_fields"] = self._property_value(row.get("search_fields"))
        for collection in AGGREGATE_TABLES:
            definition[collection] = self._aggregate_rows(name, collection)
        bundle = compile_doctype(
            definition,
            fields=[self._field_to_def(item) for item in self._field_rows(name)],
            registry=self.registry,
            custom_fields=self._custom_field_rows(name),
            property_overrides=self._property_override_rows(name),
            customization_version=version[2],
        )
        self._cache[key] = bundle
        return bundle

    def list_meta(self, context: MetaContext | None = None) -> list[CompiledMetaBundle]:
        return [
            self.get_meta(context, row["name"])
            if context is not None else self.get_meta(row["name"])
            for row in self._doctype_rows()
        ]

    def get_fields(self, context_or_doctype, doctype=None):
        return self.get_meta(context_or_doctype, doctype).fields

    def get_field(self, context_or_doctype, doctype_or_field, fieldname=None):
        if fieldname is None:
            bundle = self.get_meta(context_or_doctype)
            name = doctype_or_field
        else:
            bundle = self.get_meta(context_or_doctype, doctype_or_field)
            name = fieldname
        try:
            return bundle.field_map[name]
        except KeyError:
            raise KeyError(f"unknown field {bundle.doctype}.{name}") from None

    def get_relations(self, context_or_doctype, doctype=None):
        return tuple(self.get_meta(context_or_doctype, doctype).relations())

    def get_storage_schema(self, context_or_doctype, doctype=None):
        return self.get_meta(context_or_doctype, doctype).storage_schema

    def get_hashes(self, context_or_doctype, doctype=None):
        bundle = self.get_meta(context_or_doctype, doctype)
        return MappingProxyType({
            "metadata_hash": bundle.effective_metadata_hash,
            "effective_metadata_hash": bundle.effective_metadata_hash,
            "schema_hash": bundle.schema_hash,
            "ui_hash": bundle.ui_hash,
            "permission_hash": bundle.permission_hash,
        })

    def list_field_types(self) -> tuple[str, ...]:
        return tuple(self.registry.all())

    def get_field_type(self, name: str):
        return self.registry.get(name)

    def resolve_field_type_db(self, name: str) -> str | None:
        return self.registry.resolve_db_type(name)

    def invalidate(
        self,
        context_or_doctype: MetaContext | str | None = None,
        doctype: str | None = None,
    ) -> None:
        """Invalidate one context/DocType, one DocType, or the whole cache."""
        if context_or_doctype is None:
            self._cache = {
                key: value
                for key, value in self._cache.items()
                if key[0] != self.identity.fingerprint
            }
            return
        if isinstance(context_or_doctype, MetaContext):
            context = self._validated_context(context_or_doctype)
            name = doctype
            self._cache = {
                key: value for key, value in self._cache.items()
                if not (
                    key[:5] == (
                        context.fingerprint, context.site, context.tenant, context.principal,
                        context.permission_version,
                    ) and (name is None or key[5] == name)
                )
            }
            return
        name = context_or_doctype
        self._cache = {
            key: value
            for key, value in self._cache.items()
            if not (
                key[0] == self.identity.fingerprint and key[5] == name
            )
        }

    def _resolve_request(self, first, second, explicit_context):
        if isinstance(first, MetaContext):
            if second is None:
                raise TypeError("doctype is required with a MetaContext")
            return self._validated_context(first), second
        if second is not None:
            raise TypeError("use get_meta(context, doctype) or get_meta(doctype)")
        return self._validated_context(explicit_context or self._default_context()), first

    def _default_context(self) -> MetaContext:
        return self.default_context or MetaContext(
            site=self.identity.site_key, fingerprint=self.identity.fingerprint
        )

    def _validated_context(self, context: MetaContext) -> MetaContext:
        if (
            context.site != self.identity.site_key
            or context.fingerprint != self.identity.fingerprint
        ):
            raise ValueError(
                "metadata context identity does not match MetaService identity"
            )
        return context

    def _version_token(self, doctype: str) -> tuple[int, str, int]:
        row = self.conn.execute(
            """
            SELECT metadata_version, metadata_hash,
                   GREATEST(
                       customization_version,
                       COALESCE((SELECT MAX(customization_version)
                           FROM "__Custom Field"
                           WHERE target_doctype = %s AND enabled = TRUE), 0),
                       COALESCE((SELECT MAX(customization_version)
                           FROM "__Property Override"
                           WHERE target_doctype = %s AND enabled = TRUE), 0)
                   ) AS customization_version
            FROM "__Metadata Version" WHERE doctype = %s
            """,
            (doctype, doctype, doctype),
        ).fetchone()
        if not row:
            return (0, "", 0)
        return (
            int(row["metadata_version"]),
            row["metadata_hash"],
            int(row["customization_version"]),
        )

    @staticmethod
    def _property_value(value: str | None) -> Any:
        if value is None:
            return None
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return value

    @staticmethod
    def _field_to_def(row: dict) -> dict:
        mapping = {
            "fieldname": "fieldname", "label": "label",
            "fieldtype": "fieldtype", "idx": "idx",
            "required": "required", "nullable": "nullable",
            "unique": "unique_", "indexed": "indexed",
            "default": "default_value", "length": "length",
            "precision": "precision", "scale": "scale",
            "read_only": "read_only", "immutable": "immutable",
            "hidden": "hidden", "sensitive": "sensitive",
            "searchable": "searchable", "sortable": "sortable",
            "filterable": "filterable", "in_list_view": "in_list_view",
            "options": "options", "relation_target": "relation_target",
            "dynamic_link_source": "dynamic_link_source",
            "child_doctype": "child_doctype", "depends_on": "depends_on",
            "visible_when": "visible_when", "required_when": "required_when",
            "read_only_when": "read_only_when",
            "permission_level": "permission_level",
            "masking_policy": "masking_policy", "component": "component",
            "placeholder": "placeholder", "help_text": "help_text",
            "description": "description", "width": "width",
            "columns": "columns",
            "presentation_options": "presentation_options",
            "is_system": "is_system",
            "fetch_from": "fetch_from",
            "fetch_if_empty": "fetch_if_empty",
            "mandatory_depends_on": "mandatory_depends_on",
            "read_only_depends_on": "read_only_depends_on",
            "ignore_user_permissions": "ignore_user_permissions",
            "allow_on_submit": "allow_on_submit",
            "translatable": "translatable",
            "set_only_once": "set_only_once",
            "no_copy": "no_copy",
            "print_hide": "print_hide",
            "report_hide": "report_hide",
            "in_standard_filter": "in_standard_filter",
            "in_global_search": "in_global_search",
            "bold": "bold",
            "allow_in_quick_entry": "allow_in_quick_entry",
            "allow_bulk_edit": "allow_bulk_edit",
            "link_filters": "link_filters",
        }
        return {key: row[column] for key, column in mapping.items() if column in row}

    @staticmethod
    def _normalize_child_row(row: dict) -> dict:
        if "unique_" in row:
            row["unique"] = row.pop("unique_")
        for key in ("fields", "reference_fields", "config"):
            if key in row:
                row[key] = MetaService._property_value(row[key])
        for key in (
            "id", "name", "parent_id", "parent_doctype", "parent_field", "idx",
            "owner", "created_at", "modified_at",
        ):
            row.pop(key, None)
        return row
