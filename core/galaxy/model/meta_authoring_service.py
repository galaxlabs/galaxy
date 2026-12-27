"""Durable Studio metadata drafts and server-owned migration previews."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Mapping
from typing import Any

import psycopg

from galaxy.config import SiteIdentity
from galaxy.core.loader import _default_table_name, _validate_doctype, install_core_metadata
from galaxy.database import assert_connection_identity
from galaxy.migration import MigrationService
from galaxy.model.compiler import compile_doctype
from galaxy.model.field_type_registry import FieldTypeRegistry
from galaxy.model.meta_models import DocTypeDraft

AGGREGATE_COLLECTIONS = (
    "permissions", "actions", "links", "states", "views", "indexes",
    "constraints",
)
DEFAULT_SYSTEM_MANAGER_PERMISSION = {
    "role": "System Manager",
    "permission_level": "admin",
    "read": True,
    "write": True,
    "create": True,
    "delete": True,
    "submit": True,
    "cancel": True,
    "amend": True,
    "export": True,
    "import": True,
    "share": True,
    "print": True,
    "if_owner": False,
}
ABSENT_BASE_PREFIX = "absent:"
PERSISTENCE_PROPERTIES = frozenset({
    "id", "owner", "created_at", "created_by", "modified_at", "modified_by",
    "revision", "lifecycle_state", "docstatus", "is_archived", "doctype",
    "parent_id", "parent_doctype", "parent_field",
})
# JSON keys carried by browser rows that are not editable authoring properties.
_BROWSER_ROW_EXCLUDE = frozenset({
    "id", "name", "owner", "created_at", "created_by", "modified_at",
    "modified_by", "revision", "docstatus", "idx", "doctype",
})


class MetadataAuthoringError(ValueError):
    pass


class MetadataDraftConflictError(MetadataAuthoringError):
    pass


class MetadataActivationError(MetadataAuthoringError):
    pass


class MetadataAuthoringService:
    def __init__(
        self,
        conn: psycopg.Connection,
        identity: SiteIdentity,
        migration: MigrationService,
    ):
        self.conn = conn
        self.identity = identity
        self.migration = migration
        assert_connection_identity(conn, identity, require_kernel=True)

    def save_draft(
        self,
        definition_name: str,
        definition: Mapping[str, Any],
        *,
        expected_metadata_hash: str,
        principal: str,
        request_id: str | None,
    ) -> dict[str, Any]:
        current = self._version(definition_name)
        if current["metadata_hash"] != expected_metadata_hash:
            raise MetadataDraftConflictError(
                "the active metadata changed after the Builder was loaded"
            )
        normalized = self._normalize(definition_name, definition)
        # Pydantic contract validation before compile (reserved names,
        # fieldtypes, storage, cross-field references).
        try:
            DocTypeDraft.model_validate(normalized)
        except Exception as exc:
            raise MetadataAuthoringError(f"invalid metadata: {exc}") from exc
        bundle = self._compile(normalized)
        definition_json = json.dumps(
            normalized, sort_keys=True, separators=(",", ":")
        )
        draft_hash = hashlib.sha256(definition_json.encode()).hexdigest()
        existing = self.conn.execute(
            'SELECT * FROM "__Metadata Draft" '
            'WHERE doctype = %s AND draft_hash = %s',
            (definition_name, draft_hash),
        ).fetchone()
        if existing:
            return self._draft_dict(existing)
        revision = self.conn.execute(
            'SELECT COALESCE(MAX(revision), 0) + 1 AS value '
            'FROM "__Metadata Draft" WHERE doctype = %s',
            (definition_name,),
        ).fetchone()["value"]
        draft_id = str(uuid.uuid4())
        validation = {
            "valid": True,
            "effective_metadata_hash": bundle.effective_metadata_hash,
            "schema_hash": bundle.schema_hash,
            "ui_hash": bundle.ui_hash,
            "permission_hash": bundle.permission_hash,
        }
        self.conn.execute(
            'INSERT INTO "__Metadata Draft" '
            '(id, doctype, base_metadata_hash, draft_hash, revision, '
            'definition_json, validation_json, status, created_by, modified_by) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                draft_id, definition_name, expected_metadata_hash, draft_hash,
                revision, definition_json, json.dumps(validation), "validated",
                principal, principal,
            ),
        )
        self._audit(
            "metadata_draft_saved", definition_name, draft_id, draft_hash,
            None, principal, request_id, validation,
        )
        self.conn.commit()
        return self.get_draft(draft_id)

    def save_new_draft(
        self,
        definition: Mapping[str, Any],
        *,
        principal: str,
        request_id: str | None,
    ) -> dict[str, Any]:
        definition_name = str(definition.get("name") or "").strip()
        if not definition_name:
            raise MetadataAuthoringError("definition name is required")
        if self._installed(definition_name):
            raise MetadataDraftConflictError("DocType definition already exists")
        normalized = self._normalize_new(definition_name, definition)
        bundle = self._validate_candidate(normalized)
        table_name = bundle.table_name
        if table_name and self._table_owned(table_name):
            raise MetadataDraftConflictError(
                f"physical table {table_name!r} is already managed or exists"
            )
        return self._persist_draft(
            definition_name,
            normalized,
            bundle,
            expected_metadata_hash=self.absent_base_hash(),
            principal=principal,
            request_id=request_id,
        )

    def preview(
        self,
        draft_id: str,
        *,
        principal: str,
        request_id: str | None,
    ) -> dict[str, Any]:
        draft = self.get_draft(draft_id)
        self._assert_base(draft)
        bundle = self._validate_candidate(draft["definition"])
        plan = self.migration.preview_bundles((bundle,))
        self.conn.execute(
            'UPDATE "__Metadata Draft" SET status = %s, '
            'migration_plan_hash = %s, modified_by = %s, modified_at = now() '
            'WHERE id = %s',
            ("previewed", plan.plan_hash, principal, draft_id),
        )
        details = {
            "plan_hash": plan.plan_hash,
            "risk": plan.risk,
            "approval_required": plan.approval_required,
            "warnings": list(plan.warnings),
            "operations": [operation.to_dict() for operation in plan.operations],
            "sql_preview": [list(statements) for statements in plan.sql_preview],
            "expires_at": plan.expires_at.isoformat(),
            "ddl_applied": False,
            "can_activate": (
                draft["base_metadata_hash"] == self.absent_base_hash()
                and plan.risk == "A"
                and all(operation.supported for operation in plan.operations)
            ),
        }
        self._audit(
            "metadata_migration_previewed", draft["doctype"], draft_id,
            draft["draft_hash"], plan.plan_hash, principal, request_id, details,
        )
        self.conn.commit()
        return {"draft": self.get_draft(draft_id), "migration": details}

    def activate_new(
        self,
        draft_id: str,
        *,
        expected_plan_hash: str,
        principal: str,
        request_id: str | None,
    ) -> dict[str, Any]:
        draft = self.get_draft(draft_id)
        if draft["base_metadata_hash"] != self.absent_base_hash():
            raise MetadataActivationError(
                "Studio activation is limited to new site-owned DocTypes"
            )
        if draft["status"] not in {"previewed", "applying", "failed"}:
            raise MetadataActivationError("a current migration preview is required")
        if draft.get("migration_plan_hash") != expected_plan_hash:
            raise MetadataDraftConflictError("migration preview is stale")
        if self._installed(draft["doctype"]):
            raise MetadataDraftConflictError("DocType definition already exists")

        bundle = self._validate_candidate(draft["definition"])
        plan = self.migration.preview_bundles((bundle,))
        applied = self.conn.execute(
            'SELECT * FROM "__Migration Record" WHERE operation_id = %s '
            'AND plan_hash = %s AND status = %s ORDER BY created_at DESC LIMIT 1',
            (draft_id, expected_plan_hash, "applied"),
        ).fetchone()
        resuming_after_ddl = applied is not None and not plan.operations
        if plan.plan_hash != expected_plan_hash and not resuming_after_ddl:
            raise MetadataDraftConflictError(
                "metadata or physical schema changed after preview"
            )
        if plan.risk != "A" or any(not operation.supported for operation in plan.operations):
            raise MetadataActivationError(
                "Studio activation currently permits additive Class A plans only"
            )

        self.conn.execute(
            'UPDATE "__Metadata Draft" SET status = %s, modified_by = %s, '
            'modified_at = now() WHERE id = %s',
            ("applying", principal, draft_id),
        )
        self.conn.commit()
        migration_record = dict(applied) if resuming_after_ddl else (
            self.migration.apply_bundles(
                plan.plan_hash,
                executed_by=principal,
                request_id=request_id,
                operation_id=draft_id,
            )
        )
        try:
            self._install_site_definition(draft["definition"])
            self.conn.execute(
                'UPDATE "__Metadata Draft" SET status = %s, modified_by = %s, '
                'modified_at = now() WHERE id = %s',
                ("activated", principal, draft_id),
            )
            details = {
                "migration_id": migration_record["migration_id"],
                "plan_hash": expected_plan_hash,
                "doctype": draft["doctype"],
                "records_url": f"/records/{draft['doctype']}",
                "new_record_url": f"/records/{draft['doctype']}/new",
                "definition_url": f"/records/DocType/{draft['doctype']}",
            }
            self._audit(
                "metadata_activated", draft["doctype"], draft_id,
                draft["draft_hash"], plan.plan_hash, principal, request_id,
                details,
            )
            self.conn.commit()
            self.migration.meta_service.invalidate()
            self.migration.meta_service.get_meta(draft["doctype"])
            return {"draft": self.get_draft(draft_id), "activation": details}
        except Exception as exc:
            self.conn.rollback()
            self.conn.execute(
                'UPDATE "__Metadata Draft" SET status = %s, modified_by = %s, '
                'modified_at = now() WHERE id = %s',
                ("failed", principal, draft_id),
            )
            self.conn.commit()
            raise MetadataActivationError(
                f"schema applied but metadata activation failed; retry activation: {exc}"
            ) from exc

    def activate_existing(
        self,
        draft_id: str,
        *,
        expected_plan_hash: str,
        principal: str,
        request_id: str | None,
    ) -> dict[str, Any]:
        """Apply an additive Class A ALTER TABLE draft to an existing site-owned DocType."""
        draft = self.get_draft(draft_id)
        doctype = draft["doctype"]
        if draft["base_metadata_hash"] == self.absent_base_hash():
            return self.activate_new(
                draft_id,
                expected_plan_hash=expected_plan_hash,
                principal=principal,
                request_id=request_id,
            )
        version = self._version(doctype)
        if version and version["source_app"]:
            raise MetadataActivationError(
                "Source-owned DocTypes cannot be altered from Studio"
            )
        if draft["status"] not in {"previewed", "applying", "failed"}:
            raise MetadataActivationError("a current migration preview is required")
        if draft.get("migration_plan_hash") != expected_plan_hash:
            raise MetadataDraftConflictError("migration preview is stale")

        bundle = self._validate_candidate(draft["definition"])
        plan = self.migration.preview_bundles((bundle,))
        if plan.plan_hash != expected_plan_hash:
            raise MetadataDraftConflictError(
                "metadata or physical schema changed after preview"
            )
        if plan.risk != "A" or any(not op.supported for op in plan.operations):
            raise MetadataActivationError(
                "Studio activation permits additive Class A ALTER plans only (no automatic DROP)"
            )

        self.conn.execute(
            'UPDATE "__Metadata Draft" SET status = %s, modified_by = %s, '
            'modified_at = now() WHERE id = %s',
            ("applying", principal, draft_id),
        )
        self.conn.commit()

        migration_record = self.migration.apply_bundles(
            plan.plan_hash,
            executed_by=principal,
            request_id=request_id,
            operation_id=draft_id,
        )
        try:
            self._install_site_definition(draft["definition"])
            self.conn.execute(
                'UPDATE "__Metadata Draft" SET status = %s, modified_by = %s, '
                'modified_at = now() WHERE id = %s',
                ("activated", principal, draft_id),
            )
            details = {
                "migration_id": migration_record["migration_id"],
                "plan_hash": expected_plan_hash,
                "doctype": doctype,
                "records_url": f"/records/{doctype}",
                "definition_url": f"/records/DocType/{doctype}",
            }
            self._audit(
                "metadata_altered", doctype, draft_id,
                draft["draft_hash"], plan.plan_hash, principal, request_id,
                details,
            )
            try:
                from galaxy.core.runtime_services import AuditService
                AuditService(self.conn, site_key=self.identity.site_key).append(
                    actor=principal, action="doctype.alter", doctype=doctype,
                    payload=details, commit=False,
                )
            except Exception:
                pass
            self.conn.commit()
            self.migration.meta_service.invalidate()
            self.migration.meta_service.get_meta(doctype)
            return {"draft": self.get_draft(draft_id), "activation": details}
        except Exception as exc:
            self.conn.rollback()
            self.conn.execute(
                'UPDATE "__Metadata Draft" SET status = %s, modified_by = %s, '
                'modified_at = now() WHERE id = %s',
                ("failed", principal, draft_id),
            )
            self.conn.commit()
            raise MetadataActivationError(
                f"ALTER TABLE applied but metadata update failed: {exc}"
            ) from exc

    def delete_site_doctype(
        self,
        doctype: str,
        *,
        confirm_name: str,
        principal: str,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        """Safely delete a site-owned DocType and drop its physical table."""
        if confirm_name != doctype:
            raise MetadataAuthoringError(
                "Confirmation name does not match DocType name"
            )
        dt_row = self.conn.execute(
            'SELECT id, name, table_name FROM "__DocType" WHERE name = %s',
            (doctype,),
        ).fetchone()
        if not dt_row:
            raise MetadataAuthoringError(f"DocType {doctype!r} not found")
        version = self._version(doctype)
        if version and version["source_app"]:
            raise MetadataAuthoringError(
                "Source-owned or core DocTypes cannot be deleted from Studio"
            )
        # Block deleting a child/linked DocType still referenced by another DocType
        refs = self.conn.execute(
            'SELECT DISTINCT dt.name FROM "__DocField" df '
            'JOIN "__DocType" dt ON dt.id = df.parent_id '
            'WHERE (df.child_doctype = %s OR df.relation_target = %s OR '
            '       (df.fieldtype IN (\'Table\', \'Table MultiSelect\', \'Link\') AND df.options = %s)) '
            'AND dt.name <> %s ORDER BY dt.name',
            (doctype, doctype, doctype, doctype),
        ).fetchall()
        if refs:
            parents = ", ".join(r["name"] for r in refs)
            raise MetadataAuthoringError(
                f"Cannot delete {doctype!r} because it is still referenced by: {parents}"
            )

        table_name = dt_row["table_name"]
        dt_id = dt_row["id"]
        # Validate table identifier strictly before DROP TABLE
        if table_name and (
            not table_name.replace("_", "").isalnum()
            or table_name.startswith("__")
        ):
            raise MetadataAuthoringError(f"Refusing to drop unsafe table name: {table_name!r}")

        if table_name:
            self.conn.execute(f'DROP TABLE IF EXISTS "{table_name}" CASCADE')

        for child_table in (
            "__DocField", "__DocPerm", "__DocAction", "__DocLink",
            "__DocState", "__DocView", "__DocIndex", "__DocConstraint",
        ):
            self.conn.execute(
                f'DELETE FROM "{child_table}" WHERE parent_id = %s OR parent_doctype = %s',
                (dt_id, doctype),
            )
        self.conn.execute('DELETE FROM "__Metadata Version" WHERE doctype = %s', (doctype,))
        # Null out FK references from drafts in audit events before removing drafts
        self.conn.execute(
            'UPDATE "__Metadata Audit Event" SET draft_id = NULL WHERE doctype = %s',
            (doctype,),
        )
        self.conn.execute('DELETE FROM "__Metadata Draft" WHERE doctype = %s', (doctype,))
        self.conn.execute('DELETE FROM "__DocType" WHERE id = %s', (dt_id,))

        details = {"doctype": doctype, "dropped_table": table_name}
        try:
            from galaxy.core.runtime_services import AuditService
            AuditService(self.conn, site_key=self.identity.site_key).append(
                actor=principal, action="doctype.delete", doctype=doctype,
                payload=details, commit=False,
            )
        except Exception:
            pass
        self.conn.commit()
        self.migration.meta_service.invalidate()
        return details

    def get_draft(self, draft_id: str) -> dict[str, Any]:
        row = self.conn.execute(
            'SELECT * FROM "__Metadata Draft" WHERE id = %s', (draft_id,)
        ).fetchone()
        if not row:
            raise MetadataAuthoringError("metadata draft not found")
        return self._draft_dict(row)

    def list_drafts(self, *, include_terminal: bool = False) -> list[dict[str, Any]]:
        terminal = "" if include_terminal else (
            "AND status NOT IN ('activated', 'rejected', 'superseded')"
        )
        rows = self.conn.execute(
            'SELECT * FROM "__Metadata Draft" WHERE base_metadata_hash = %s '
            + terminal
            + ' ORDER BY modified_at DESC, doctype, revision DESC LIMIT 200'
            , (self.absent_base_hash(),)
        ).fetchall()
        return [self._draft_dict(row) for row in rows]

    def reject_draft(
        self,
        draft_id: str,
        *,
        principal: str,
        request_id: str | None,
    ) -> dict[str, Any]:
        draft = self.get_draft(draft_id)
        if draft["status"] in {"applying", "activated"}:
            raise MetadataAuthoringError(
                f"draft in {draft['status']!r} state cannot be deleted"
            )
        if draft["status"] == "rejected":
            return draft
        self.conn.execute(
            'UPDATE "__Metadata Draft" SET status = %s, '
            'migration_plan_hash = NULL, modified_by = %s, modified_at = now() '
            'WHERE id = %s',
            ("rejected", principal, draft_id),
        )
        self._audit(
            "metadata_draft_rejected", draft["doctype"], draft_id,
            draft["draft_hash"], draft.get("migration_plan_hash"), principal,
            request_id, {"previous_status": draft["status"]},
        )
        self.conn.commit()
        return self.get_draft(draft_id)

    def _compile(self, definition: dict[str, Any]):
        registry = FieldTypeRegistry.instance()
        applications = {
            row["name"] for row in self.conn.execute(
                'SELECT name FROM "__Application" WHERE enabled = TRUE'
            ).fetchall()
        }
        modules = {
            row["name"] for row in self.conn.execute(
                'SELECT name FROM "__Module Def" WHERE enabled = TRUE'
            ).fetchall()
        }
        _validate_doctype(definition, registry, applications, modules)
        return compile_doctype(definition)

    def _validate_candidate(self, definition: dict[str, Any]):
        try:
            DocTypeDraft.model_validate(definition)
        except Exception as exc:
            raise MetadataAuthoringError(f"invalid metadata: {exc}") from exc
        bundle = self._compile(definition)
        for field in bundle.fields:
            if field.is_child_table:
                target = self.conn.execute(
                    'SELECT is_child FROM "__DocType" WHERE name = %s',
                    (field.child_doctype,),
                ).fetchone()
                if not target or not target["is_child"]:
                    raise MetadataAuthoringError(
                        f"field {field.fieldname!r} targets unknown or non-child "
                        f"DocType {field.child_doctype!r}; create and activate the "
                        "child DocType first"
                    )
            elif field.fieldtype == "Link":
                target = field.relation_target or field.options
                if target and not self._installed(target):
                    raise MetadataAuthoringError(
                        f"field {field.fieldname!r} targets unknown DocType {target!r}"
                    )
        return bundle

    def _normalize(
        self, definition_name: str, definition: Mapping[str, Any]
    ) -> dict[str, Any]:
        if definition.get("name") != definition_name:
            raise MetadataAuthoringError("definition name cannot be changed")
        current = self.conn.execute(
            'SELECT * FROM "__DocType" WHERE name = %s', (definition_name,)
        ).fetchone()
        if not current:
            raise MetadataAuthoringError("DocType definition not found")
        allowed = set(current.keys()) - PERSISTENCE_PROPERTIES
        normalized = {
            key: definition.get(key, current[key])
            for key in allowed
        }
        normalized["name"] = definition_name
        normalized["fields"] = self._rows(definition.get("fields", []))
        for collection in AGGREGATE_COLLECTIONS:
            norm_rows = self._rows(definition.get(collection, []))
            if collection == "permissions":
                self._guard_system_manager_perms(norm_rows)
            normalized[collection] = norm_rows
        return normalized

    def _normalize_new(
        self, definition_name: str, definition: Mapping[str, Any]
    ) -> dict[str, Any]:
        normalized = {
            key: value for key, value in definition.items()
            if key not in PERSISTENCE_PROPERTIES
        }
        normalized.update({
            "name": definition_name,
            "label": definition.get("label") or definition_name,
            "application": definition.get("application") or "Galaxy Core",
            "module": definition.get("module") or "Core",
            "kind": definition.get("kind") or (
                "child" if definition.get("is_child") else "master"
            ),
            "storage_mode": definition.get("storage_mode") or "table",
            "table_name": definition.get("table_name") or _default_table_name(
                definition_name
            ),
            "schema_version": int(definition.get("schema_version") or 1),
            "metadata_version": int(definition.get("metadata_version") or 1),
        })
        normalized["fields"] = self._rows(definition.get("fields", []))
        for collection in AGGREGATE_COLLECTIONS:
            rows = definition.get(collection, [])
            if collection == "permissions" and not rows:
                rows = [DEFAULT_SYSTEM_MANAGER_PERMISSION]
            norm_rows = self._rows(rows)
            if collection == "permissions":
                self._guard_system_manager_perms(norm_rows)
            normalized[collection] = norm_rows
        return normalized

    @staticmethod
    def _guard_system_manager_perms(norm_rows: list[dict[str, Any]]) -> None:
        for perm in norm_rows:
            if perm.get("role") == "System Manager":
                for key in ("read", "write", "create", "delete"):
                    if key not in perm or perm[key] is None:
                        perm[key] = DEFAULT_SYSTEM_MANAGER_PERMISSION[key]

    def _persist_draft(
        self,
        definition_name: str,
        normalized: dict[str, Any],
        bundle,
        *,
        expected_metadata_hash: str,
        principal: str,
        request_id: str | None,
    ) -> dict[str, Any]:
        definition_json = json.dumps(
            normalized, sort_keys=True, separators=(",", ":")
        )
        draft_hash = hashlib.sha256(definition_json.encode()).hexdigest()
        existing = self.conn.execute(
            'SELECT * FROM "__Metadata Draft" '
            'WHERE doctype = %s AND draft_hash = %s',
            (definition_name, draft_hash),
        ).fetchone()
        if existing:
            return self._draft_dict(existing)
        revision = self.conn.execute(
            'SELECT COALESCE(MAX(revision), 0) + 1 AS value '
            'FROM "__Metadata Draft" WHERE doctype = %s',
            (definition_name,),
        ).fetchone()["value"]
        draft_id = str(uuid.uuid4())
        validation = {
            "valid": True,
            "effective_metadata_hash": bundle.effective_metadata_hash,
            "schema_hash": bundle.schema_hash,
            "ui_hash": bundle.ui_hash,
            "permission_hash": bundle.permission_hash,
        }
        self.conn.execute(
            'INSERT INTO "__Metadata Draft" '
            '(id, doctype, base_metadata_hash, draft_hash, revision, '
            'definition_json, validation_json, status, created_by, modified_by) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                draft_id, definition_name, expected_metadata_hash, draft_hash,
                revision, definition_json, json.dumps(validation), "validated",
                principal, principal,
            ),
        )
        self._audit(
            "metadata_draft_saved", definition_name, draft_id, draft_hash,
            None, principal, request_id, validation,
        )
        self.conn.commit()
        return self.get_draft(draft_id)

    def absent_base_hash(self) -> str:
        return f"{ABSENT_BASE_PREFIX}{self.identity.fingerprint}"

    def _assert_base(self, draft: Mapping[str, Any]) -> None:
        if draft["base_metadata_hash"] == self.absent_base_hash():
            if self._installed(draft["doctype"]):
                raise MetadataDraftConflictError("DocType definition already exists")
            return
        current = self._version(draft["doctype"])
        if current["metadata_hash"] != draft["base_metadata_hash"]:
            raise MetadataDraftConflictError(
                "the active metadata changed after this draft was created"
            )

    def _installed(self, doctype: str) -> bool:
        return self.conn.execute(
            'SELECT 1 FROM "__DocType" WHERE name = %s', (doctype,)
        ).fetchone() is not None

    def _table_owned(self, table_name: str) -> bool:
        managed = self.conn.execute(
            'SELECT 1 FROM "__DocType" WHERE table_name = %s', (table_name,)
        ).fetchone()
        physical = self.conn.execute(
            'SELECT 1 AS value FROM information_schema.tables '
            'WHERE table_schema = current_schema() AND table_name = %s',
            (table_name,),
        ).fetchone()
        return managed is not None or bool(physical and physical["value"])

    def _install_site_definition(self, definition: dict[str, Any]) -> None:
        applications = [dict(row) for row in self.conn.execute(
            'SELECT name, app_name, label, version, publisher, description, '
            'package_name, source_type, source_path, manifest_version, '
            'framework_version_min, framework_version_max, is_core, enabled, '
            'metadata_hash FROM "__Application" WHERE enabled = TRUE'
        ).fetchall()]
        modules = [dict(row) for row in self.conn.execute(
            'SELECT name, module_name, label, application, description, icon, '
            'sequence, is_core, hidden, enabled FROM "__Module Def" '
            'WHERE enabled = TRUE'
        ).fetchall()]
        install_core_metadata(
            self.conn,
            site_name=self.identity.site_key,
            metadata={
                "applications": applications,
                "modules": modules,
                "doctypes": [definition],
            },
            auto_commit=False,
            site_owned_doctypes={definition["name"]},
            update_snapshot=False,
            sync_catalog=False,
        )

    @staticmethod
    def _rows(rows: Any) -> list[dict[str, Any]]:
        if not isinstance(rows, list):
            raise MetadataAuthoringError("metadata collections must be arrays")
        result = []
        for index, row in enumerate(rows):
            if not isinstance(row, Mapping):
                raise MetadataAuthoringError("metadata rows must be objects")
            item = {
                key: value for key, value in row.items()
                if key not in PERSISTENCE_PROPERTIES
            }
            item["idx"] = index
            result.append(item)
        return result

    def _version(self, doctype: str):
        row = self.conn.execute(
            'SELECT metadata_hash, source_app FROM "__Metadata Version" '
            'WHERE doctype = %s', (doctype,)
        ).fetchone()
        if not row:
            raise MetadataAuthoringError("metadata version not found")
        return row

    def _audit(
        self,
        event_type: str,
        doctype: str,
        draft_id: str,
        candidate_hash: str,
        plan_hash: str | None,
        principal: str,
        request_id: str | None,
        details: Mapping[str, Any],
    ) -> None:
        self.conn.execute(
            'INSERT INTO "__Metadata Audit Event" '
            '(id, event_type, doctype, draft_id, candidate_hash, plan_hash, '
            'principal, request_id, details_json) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                str(uuid.uuid4()), event_type, doctype, draft_id,
                candidate_hash, plan_hash, principal, request_id,
                json.dumps(details, sort_keys=True),
            ),
        )

    @staticmethod
    def _draft_dict(row) -> dict[str, Any]:
        result = dict(row)
        result["id"] = str(result["id"])
        result["definition"] = json.loads(result.pop("definition_json"))
        result["validation"] = json.loads(result.pop("validation_json"))
        return result
