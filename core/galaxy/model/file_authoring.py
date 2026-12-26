"""File-based DocType authoring (Phase 5).

Philosophical equivalent of Frappe's JSON-based DocType definitions.
DocType definitions live as JSON files on disk; the system can
bootstrap and rebuild from files alone.

Directory structure:
    modules/<module>/doctype/<doctype>/<doctype>.json
    modules/<module>/doctype/<doctype>/<doctype>.py  (optional controller)

Usage:
    from galaxy.model.file_authoring import FileAuthoringService

    authoring = FileAuthoringService(conn, identity, modules_root)
    authoring.sync_all()  # Sync all module JSON files to database
    authoring.export("Customer")  # Export DocType to JSON file
"""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

import psycopg

from galaxy.config import SiteIdentity
from galaxy.database import assert_connection_identity
from galaxy.model.compiler import compile_doctype
from galaxy.model.field_type_registry import FieldTypeRegistry
from galaxy.model.meta_service import MetaService

AGGREGATE_CHILDREN = (
    "permissions", "actions", "links", "states", "views", "indexes",
    "constraints",
)


class FileAuthoringError(ValueError):
    pass


class FileAuthoringService:
    """Sync DocType definitions between JSON files and database."""

    def __init__(
        self,
        conn: psycopg.Connection,
        identity: SiteIdentity,
        modules_root: Path | str,
        meta_service: MetaService | None = None,
    ):
        self.conn = conn
        self.identity = identity
        self.modules_root = Path(modules_root)
        self.meta_service = meta_service
        if conn is not None and identity is not None:
            assert_connection_identity(conn, identity, require_kernel=True)
            if meta_service is None:
                self.meta_service = MetaService(conn, identity)

    def sync_all(self) -> dict[str, str]:
        """Sync all module JSON files to database.

        Returns dict of {doctype: "created"|"updated"|"skipped"}.
        """
        results: dict[str, str] = {}
        for doctype_path in self.modules_root.rglob("*.json"):
            if not doctype_path.name.endswith(".json"):
                continue
            try:
                result = self.sync_file(doctype_path)
                results[result["doctype"]] = result["action"]
            except FileAuthoringError:
                results[doctype_path.stem] = "error"
        return results

    def sync_file(self, json_path: Path) -> dict[str, str]:
        """Sync a single JSON file to database."""
        definition = self._load_json(json_path)
        doctype = definition.get("name")
        if not doctype:
            raise FileAuthoringError(f"JSON file missing 'name': {json_path}")

        existing = self._get_existing(doctype)

        if existing:
            self._update_doctype(doctype, definition)
            return {"doctype": doctype, "action": "updated"}
        else:
            self._create_doctype(doctype, definition)
            return {"doctype": doctype, "action": "created"}

    def export(self, doctype: str, target_dir: Path | None = None) -> Path:
        """Export a DocType definition to JSON file."""
        bundle = self.meta_service.get_meta(doctype)
        definition = self._build_definition(bundle)
        if target_dir is None:
            target_dir = self.modules_root
        module = bundle.module or "Core"
        output_dir = target_dir / module / "doctype" / doctype
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"{doctype}.json"
        output_path.write_text(
            json.dumps(self._jsonable(definition), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        return output_path

    def list_files(self) -> list[Path]:
        """List all DocType JSON files in modules root."""
        return sorted(self.modules_root.rglob("*.json"))

    def _load_json(self, path: Path) -> dict[str, Any]:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            raise FileAuthoringError(f"Failed to load {path}: {exc}") from exc

    def _compute_hash(self, definition: dict) -> str:
        return hashlib.sha256(
            json.dumps(definition, sort_keys=True).encode()
        ).hexdigest()

    def _get_existing(self, doctype: str) -> dict | None:
        row = self.conn.execute(
            'SELECT name FROM "__DocType" WHERE name = %s',
            (doctype,),
        ).fetchone()
        return dict(row) if row else None

    def _create_doctype(
        self, doctype: str, definition: dict
    ) -> None:
        bundle = compile_doctype(definition, registry=FieldTypeRegistry.instance())
        row_id = str(uuid.uuid4())
        app = definition.get("application", "")
        module = definition.get("module", "")

        # Insert DocType row
        self.conn.execute(
            'INSERT INTO "__DocType" '
            '(id, name, label, application, module, storage_mode, table_name, '
            'is_child, is_single, is_tree, kind, '
            'owner, created_at, modified_at) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                row_id, doctype, definition.get("label", doctype),
                app, module,
                definition.get("storage_mode", "table"),
                definition.get("table_name", f"tab{doctype.replace(' ', '')}"),
                bool(definition.get("is_child", False)),
                bool(definition.get("is_single", False)),
                bool(definition.get("is_tree", False)),
                definition.get("kind", "master"),
                "Administrator",
                self._now(), self._now(),
            ),
        )

        # Insert fields
        self._sync_fields(doctype, row_id, definition.get("fields", []))

        # Insert aggregate children
        for collection in AGGREGATE_CHILDREN:
            self._sync_collection(doctype, row_id, collection, definition.get(collection, []))

        # Create metadata version
        self.conn.execute(
            'INSERT INTO "__Metadata Version" '
            '(id, doctype, metadata_version, metadata_hash, schema_hash, '
            'ui_hash, permission_hash, source_app, compiled_at, installed_at) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                str(uuid.uuid4()), doctype, 1,
                bundle.metadata_hash, bundle.schema_hash,
                bundle.ui_hash, bundle.permission_hash,
                app, self._now(), self._now(),
            ),
        )

    def _update_doctype(
        self, doctype: str, definition: dict
    ) -> None:
        bundle = compile_doctype(definition, registry=FieldTypeRegistry.instance())
        existing = self.conn.execute(
            'SELECT id FROM "__DocType" WHERE name = %s', (doctype,)
        ).fetchone()
        if not existing:
            raise FileAuthoringError(f"DocType {doctype!r} not found for update")
        row_id = existing["id"]

        # Update DocType row
        self.conn.execute(
            'UPDATE "__DocType" SET '
            'label = %s, application = %s, module = %s, storage_mode = %s, '
            'table_name = %s, is_child = %s, is_single = %s, is_tree = %s, '
            'kind = %s, modified_at = %s '
            'WHERE id = %s',
            (
                definition.get("label", doctype),
                definition.get("application", ""),
                definition.get("module", ""),
                definition.get("storage_mode", "table"),
                definition.get("table_name", f"tab{doctype.replace(' ', '')}"),
                bool(definition.get("is_child", False)),
                bool(definition.get("is_single", False)),
                bool(definition.get("is_tree", False)),
                definition.get("kind", "master"),
                self._now(),
                row_id,
            ),
        )

        # Sync fields and collections
        self._sync_fields(doctype, row_id, definition.get("fields", []))
        for collection in AGGREGATE_CHILDREN:
            self._sync_collection(doctype, row_id, collection, definition.get(collection, []))

        # Update metadata version
        self.conn.execute(
            'UPDATE "__Metadata Version" SET '
            'metadata_hash = %s, schema_hash = %s, ui_hash = %s, '
            'permission_hash = %s, modified_at = %s '
            'WHERE doctype = %s',
            (
                bundle.metadata_hash, bundle.schema_hash,
                bundle.ui_hash, bundle.permission_hash,
                self._now(), doctype,
            ),
        )

    def _sync_fields(
        self, doctype: str, parent_id: str, fields: list[dict]
    ) -> None:
        # Delete existing fields
        self.conn.execute(
            'DELETE FROM "__DocField" WHERE parent_id = %s AND parent_field = %s',
            (parent_id, "fields"),
        )
        # Insert new fields
        for idx, field in enumerate(fields):
            field_id = str(uuid.uuid4())
            self.conn.execute(
                'INSERT INTO "__DocField" '
                '(id, name, parent_id, parent_doctype, parent_field, '
                'fieldname, label, fieldtype, idx, required, nullable, '
                'in_list_view, hidden, read_only, options, child_doctype, '
                'dynamic_link_source, depends_on, searchable, sortable, '
                'filterable, unique_, indexed, default_value, length, precision, scale, '
                'description, placeholder, help_text, is_system, '
                'owner, created_at, modified_at) '
                'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
                (
                    field_id,
                    f"{doctype}-{field.get('fieldname', idx)}",
                    parent_id, "DocType", "fields",
                    field.get("fieldname", ""),
                    field.get("label", ""),
                    field.get("fieldtype", "Data"),
                    idx,
                    bool(field.get("required", False)),
                    bool(field.get("nullable", True)),
                    bool(field.get("in_list_view", False)),
                    bool(field.get("hidden", False)),
                    bool(field.get("read_only", False)),
                    field.get("options"),
                    field.get("child_doctype"),
                    field.get("dynamic_link_source"),
                    field.get("depends_on"),
                    bool(field.get("searchable", False)),
                    bool(field.get("sortable", False)),
                    bool(field.get("filterable", False)),
                    bool(field.get("unique", False)),
                    bool(field.get("indexed", False)),
                    field.get("default"),
                    field.get("length"),
                    field.get("precision"),
                    field.get("scale"),
                    field.get("description"),
                    field.get("placeholder"),
                    field.get("help_text"),
                    bool(field.get("is_system", False)),
                    "Administrator",
                    self._now(),
                    self._now(),
                ),
            )

    def _sync_collection(
        self, doctype: str, parent_id: str, collection: str, rows: list[dict]
    ) -> None:
        table_map = {
            "permissions": "__DocPerm",
            "actions": "__DocAction",
            "links": "__DocLink",
            "states": "__DocState",
            "views": "__DocView",
            "indexes": "__DocIndex",
            "constraints": "__DocConstraint",
        }
        table = table_map.get(collection)
        if not table:
            return

        # Delete existing
        self.conn.execute(
            f'DELETE FROM {table} WHERE parent_id = %s AND parent_field = %s',
            (parent_id, collection),
        )

        # Insert new
        for idx, row in enumerate(rows):
            columns = ["id", "name", "parent_id", "parent_doctype", "parent_field", "idx", "owner", "created_at", "modified_at"]
            values = [str(uuid.uuid4()), f"{doctype}-{collection}-{idx}", parent_id, "DocType", collection, idx, "Administrator", self._now(), self._now()]

            for key, value in row.items():
                if key not in ("name", "owner", "created_at", "modified_at"):
                    columns.append(key)
                    values.append(value)

            placeholders = ", ".join(["%s"] * len(columns))
            column_names = ", ".join(columns)
            self.conn.execute(
                f'INSERT INTO {table} ({column_names}) VALUES ({placeholders})',
                values,
            )

    def _build_definition(self, bundle) -> dict[str, Any]:
        """Build a JSON-serializable definition from a compiled bundle."""
        definition = {
            "name": bundle.doctype,
            "label": bundle.label,
            "application": bundle.application,
            "module": bundle.module,
            "kind": bundle.kind,
            "storage_mode": bundle.storage_mode,
            "table_name": bundle.table_name,
            "is_child": bundle.is_child,
            "is_single": bundle.is_single,
            "is_tree": bundle.is_tree,
        }

        # Add DocType properties
        for key, value in bundle.doctype_properties.items():
            if key not in definition and value is not None:
                definition[key] = value

        # Add fields (only authored, not system)
        definition["fields"] = [
            {k: v for k, v in field.to_dict().items() if v is not None and k not in ("is_system",)}
            for field in bundle.fields if not field.is_system
        ]

        # Add aggregate children
        for collection in AGGREGATE_CHILDREN:
            rows = getattr(bundle, collection, [])
            if rows:
                definition[collection] = [dict(row) for row in rows]

        return definition

    def _now(self) -> str:
        from datetime import UTC, datetime
        return datetime.now(UTC).isoformat()

    @staticmethod
    def _jsonable(value: Any) -> Any:
        import json

        from galaxy.document.models import thaw
        return json.loads(json.dumps(thaw(value), default=str))


__all__ = ["FileAuthoringError", "FileAuthoringService"]
