"""Metadata and document-service adapter for Galaxy Desk."""

from __future__ import annotations

import json
from typing import Any

import psycopg

from galaxy.config import SiteIdentity
from galaxy.database import assert_connection_identity
from galaxy.document import (
    DocumentContext,
    DocumentPermissionError,
    DocumentService,
    DocumentStorageError,
    DocumentValidationError,
)
from galaxy.document.audit import PersistentAuditHook
from galaxy.document.models import thaw
from galaxy.document.policy import RoleBasedAuthorizationPolicy
from galaxy.model.compiler import CompiledMetaBundle
from galaxy.model.meta_service import MetaContext, MetaService

PROTECTED_METADATA_DOCTYPES = frozenset({
    "DocType", "DocField", "DocPerm", "DocAction", "DocLink", "DocState",
    "DocView", "DocIndex", "DocConstraint", "Metadata Version",
    "Custom Field", "Property Override",
})

METADATA_PERSISTENCE_PROPERTIES = frozenset({
    "id", "owner", "created_at", "created_by", "modified_at", "modified_by",
    "revision", "lifecycle_state", "docstatus", "is_archived",
})


class DeskData:
    """Project compiled metadata and authorized documents into Desk models."""

    def __init__(
        self,
        conn: psycopg.Connection,
        *,
        identity: SiteIdentity,
        principal: str = "Administrator",
    ):
        self.conn = conn
        self.identity = identity
        assert_connection_identity(conn, identity, require_kernel=True)
        self.context = DocumentContext(
            identity.site_key,
            identity.fingerprint,
            principal=principal,
            system=principal == "Administrator",
        )
        meta_context = MetaContext(
            identity.site_key, identity.fingerprint, principal=principal
        )
        self.meta = MetaService(
            conn, identity, default_context=meta_context
        )
        self.documents = DocumentService(
            conn,
            identity,
            self.meta,
            policy=RoleBasedAuthorizationPolicy(conn),
            audit=PersistentAuditHook(conn, site_key=identity.site_key),
            context=self.context,
        )
        self._availability: dict[str, bool] = {}

    def applications(self) -> list[dict[str, Any]]:
        try:
            result = self.documents.list(
                self.context, "Application", {"limit": 200, "sort": "name"}
            )
        except DocumentPermissionError:
            return []
        return [item.to_dict() for item in result.items]

    def doctype_bundles(self) -> list[CompiledMetaBundle]:
        return self.meta.list_meta()

    def desk_doctype_bundles(self) -> list[CompiledMetaBundle]:
        return [
            bundle for bundle in self.meta.list_meta() if self.can(bundle, "read")
        ]

    def doctype_bundle(self, name: str) -> CompiledMetaBundle:
        return self.meta.get_meta(name)

    def doctype_exists(self, name: str) -> bool:
        try:
            self.meta.get_meta(name)
        except KeyError:
            return False
        return True

    def can(self, bundle: CompiledMetaBundle, action: str) -> bool:
        if action != "read" and self.is_protected(bundle):
            return False
        if bundle.is_child or bundle.is_single or bundle.storage_mode != "table":
            return False
        if not self.documents.policy.authorize(self.context, action, bundle):
            return False
        available = self._availability.get(bundle.doctype)
        if available is None:
            try:
                self.documents.list(
                    self.context, bundle.doctype, {"limit": 0, "sort": "name"}
                )
                available = True
            except (
                DocumentPermissionError,
                DocumentStorageError,
                DocumentValidationError,
            ):
                available = False
            self._availability[bundle.doctype] = available
        return available

    @staticmethod
    def is_protected(bundle: CompiledMetaBundle) -> bool:
        return (
            bundle.application == "Galaxy Core"
            and bundle.doctype in PROTECTED_METADATA_DOCTYPES
        )

    def capabilities(self, bundle: CompiledMetaBundle) -> dict[str, bool]:
        return {
            "read": self.can(bundle, "read"),
            "create": self.can(bundle, "create"),
            "write": self.can(bundle, "write"),
            "delete": self.can(bundle, "delete"),
            "submit": self.can(bundle, "submit"),
            "cancel": self.can(bundle, "cancel"),
            "amend": self.can(bundle, "amend"),
        }

    def list_records(self, bundle: CompiledMetaBundle, *, limit: int = 200, offset: int = 0):
        result = self.documents.list(
            self.context, bundle.doctype,
            {"limit": limit, "offset": offset, "sort": "name", "order": "asc"},
        )
        return [item.to_dict() for item in result.items]

    def list_page(self, bundle: CompiledMetaBundle, *, limit: int = 50, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
        result = self.documents.list(
            self.context, bundle.doctype,
            {"limit": limit, "offset": offset, "sort": "name", "order": "asc"},
        )
        return [item.to_dict() for item in result.items], int(result.total)

    def list_all_records(self, bundle: CompiledMetaBundle, *, page_size: int = 200, max_rows: int = 5000):
        """Paginate through all readable records for accurate Report/Kanban totals."""
        items: list[dict[str, Any]] = []
        offset = 0
        while offset < max_rows:
            batch = self.documents.list(
                self.context, bundle.doctype,
                {"limit": min(page_size, max_rows - offset), "offset": offset, "sort": "name", "order": "asc"},
            )
            items.extend(item.to_dict() for item in batch.items)
            if len(batch.items) < page_size:
                break
            offset += page_size
        return items

    def record(self, bundle: CompiledMetaBundle, name: str) -> dict[str, Any]:
        return self.documents.get(self.context, bundle.doctype, name).to_dict()

    def new_record(self, bundle: CompiledMetaBundle) -> dict[str, Any]:
        return self.documents.new(self.context, bundle.doctype).to_dict()

    def child_bundles(self, bundle: CompiledMetaBundle):
        return {
            field.fieldname: self.meta.get_meta(field.child_doctype or "")
            for field in bundle.fields if field.is_child_table
        }

    def metadata_bundle_dict(self, bundle: CompiledMetaBundle) -> dict[str, Any]:
        result = self.bundle_dict(bundle)
        result["child_meta"] = {
            child.doctype: self.bundle_dict(child)
            for child in self.child_bundles(bundle).values()
        }
        return result

    def form_context(
        self,
        bundle: CompiledMetaBundle,
        document: dict[str, Any],
        children: dict[str, CompiledMetaBundle],
    ) -> dict[str, Any]:
        return self.jsonable({
            "meta": self.bundle_dict(bundle),
            "child_meta": {
                child.doctype: self.bundle_dict(child)
                for child in children.values()
            },
            "doc": self.document_dict(bundle, document, children),
        })

    @classmethod
    def document_dict(
        cls,
        bundle: CompiledMetaBundle,
        document: dict[str, Any],
        children: dict[str, CompiledMetaBundle] | None = None,
    ) -> dict[str, Any]:
        children = children or {}
        result: dict[str, Any] = {"doctype": bundle.doctype}
        for field in bundle.fields:
            if field.sensitive or field.fieldname not in document:
                continue
            value = document[field.fieldname]
            child = children.get(field.fieldname)
            if field.is_child_table and child:
                value = [
                    cls.document_dict(child, row)
                    for row in value or []
                ]
            result[field.fieldname] = value
        return result

    def count(self, doctype: str) -> int:
        if doctype.startswith("__"):
            aliases = {
                "__Application", "__Module Def", "__DocType", "__DocField", "__User"
            }
            if doctype not in aliases:
                return 0
            return int(self.conn.execute(
                f'SELECT COUNT(*) AS n FROM "{doctype}"'
            ).fetchone()["n"])
        try:
            return self.documents.list(
                self.context, doctype, {"limit": 1, "sort": "name"}
            ).total
        except (
            DocumentPermissionError,
            DocumentStorageError,
            DocumentValidationError,
            KeyError,
        ):
            return 0

    def kernel_version(self) -> int | None:
        row = self.conn.execute(
            "SELECT MAX(version) AS value FROM __kernel_schema_version"
        ).fetchone()
        return int(row["value"]) if row and row["value"] else None

    def migration_records(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            'SELECT migration_id, doctype, risk_level, status, application, '
            'executed_at, created_at FROM "__Migration Record" '
            "ORDER BY created_at DESC LIMIT %s",
            (limit,),
        ).fetchall()
        return [self.jsonable(dict(row)) for row in rows]

    def users(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            'SELECT name, full_name, email, enabled, is_administrator, '
            'last_login_at, created_at FROM "__User" ORDER BY name'
        ).fetchall()
        return [self.jsonable(dict(row)) for row in rows]

    @staticmethod
    def bundle_dict(bundle: CompiledMetaBundle) -> dict[str, Any]:
        def metadata_rows(rows) -> list[dict[str, Any]]:
            return [
                {
                    key: value for key, value in thaw(row).items()
                    if key not in METADATA_PERSISTENCE_PROPERTIES
                }
                for row in rows
            ]

        result = {
            key: value for key, value in thaw(bundle.doctype_properties).items()
            if key not in METADATA_PERSISTENCE_PROPERTIES
        }
        result.update(thaw(bundle.doctype_flags))
        authored_fields = [
            field.to_dict() for field in bundle.fields if not field.is_system
        ]
        standard_fields = [
            field.to_dict() for field in bundle.fields if field.is_system
        ]
        layout = bundle.layout.to_dict()
        layout_fieldnames = {
            field["fieldname"] for field in authored_fields
        } | {"name"}
        for tab in layout["tabs"]:
            for section in tab["sections"]:
                for column in section["columns"]:
                    column["children"] = [
                        child for child in column["children"]
                        if child["fieldname"] in layout_fieldnames
                    ]

        result.update({
            "name": bundle.doctype,
            "doctype": bundle.doctype,
            "label": bundle.label,
            "kind": bundle.kind,
            "application": bundle.application,
            "module": bundle.module,
            "storage_mode": bundle.storage_mode,
            "table_name": bundle.table_name,
            "is_child": bundle.is_child,
            "is_single": bundle.is_single,
            "is_tree": bundle.is_tree,
            "title_field": bundle.doctype_properties.get("title_field"),
            "customization_version": bundle.customization_version,
            "schema_version": bundle.schema_version,
            "metadata_version": bundle.metadata_version,
            "metadata_hash": bundle.metadata_hash,
            "effective_metadata_hash": bundle.effective_metadata_hash,
            "schema_hash": bundle.schema_hash,
            "ui_hash": bundle.ui_hash,
            "permission_hash": bundle.permission_hash,
            "fields": authored_fields,
            "standard_fields": standard_fields,
            "layout": layout,
            "permissions": metadata_rows(bundle.permissions),
            "actions": metadata_rows(bundle.actions),
            "links": metadata_rows(bundle.links),
            "states": metadata_rows(bundle.states),
            "views": metadata_rows(bundle.views),
            "indexes": metadata_rows(bundle.indexes),
            "constraints": metadata_rows(bundle.constraints),
            "diagnostics": list(bundle.diagnostics),
        })
        return DeskData.jsonable(result)

    @staticmethod
    def jsonable(value: Any) -> Any:
        return json.loads(json.dumps(thaw(value), default=str))
