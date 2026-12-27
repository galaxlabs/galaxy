"""Metadata-driven PostgreSQL document aggregate service."""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

from galaxy.config import SiteIdentity
from galaxy.database import assert_connection_identity
from galaxy.document.audit import AuditHook, NoOpAuditHook
from galaxy.document.errors import (
    DocumentConflictError,
    DocumentNotFoundError,
    DocumentPermissionError,
    DocumentStorageError,
    DocumentValidationError,
)
from galaxy.document.models import Document, DocumentContext, DocumentListResult, thaw
from galaxy.document.policy import AuthorizationPolicy, DefaultAuthorizationPolicy
from galaxy.model.compiler import CompiledField, CompiledMetaBundle
from galaxy.model.field_type_registry import FieldTypeError, FieldTypeRegistry
from galaxy.model.lifecycle import lifecycle as _lifecycle
from galaxy.model.meta_service import MetaContext, MetaService

_CONTROLLED_SYSTEM_FIELDS = frozenset({
    "id", "owner", "created_at", "created_by", "modified_at", "modified_by",
    "revision", "parent_id", "parent_doctype", "parent_field", "idx",
    "lifecycle_state", "docstatus", "is_archived",
})
_DOCFIELD_ALIASES = {"unique": "unique_", "default": "default_value"}

_INT_DEFAULT_TYPES = frozenset({"Int", "BigInt", "Rating", "Duration"})
_FLOAT_DEFAULT_TYPES = frozenset({"Float", "Decimal", "Currency", "Percent"})
_BOOL_DEFAULT_TYPES = frozenset({"Check", "Boolean"})


def _parse_default_value(fieldtype: str, raw: Any) -> Any:
    """Coerce string metadata defaults (e.g. '5' for Int) safely when creating records."""
    if not isinstance(raw, str):
        return raw
    stripped = raw.strip()
    if stripped == "":
        return None
    if fieldtype in _INT_DEFAULT_TYPES:
        try:
            return int(stripped)
        except ValueError:
            return raw
    if fieldtype in _FLOAT_DEFAULT_TYPES:
        try:
            return float(stripped)
        except ValueError:
            return raw
    if fieldtype in _BOOL_DEFAULT_TYPES:
        low = stripped.lower()
        if low in {"1", "true", "yes", "on"}:
            return True
        if low in {"0", "false", "no", "off"}:
            return False
    return raw


class DocumentService:
    """Persist scalar documents and their child collections atomically."""

    def __init__(
        self,
        conn: psycopg.Connection,
        identity: SiteIdentity,
        meta_service: MetaService | None = None,
        context: DocumentContext | None = None,
        registry: FieldTypeRegistry | None = None,
        policy: AuthorizationPolicy | None = None,
        audit: AuditHook | None = None,
        clock: Any = None,
    ) -> None:
        self.conn = conn
        self.identity = identity
        assert_connection_identity(conn, identity, require_kernel=True)
        self.meta_service = meta_service or MetaService(conn, identity)
        if self.meta_service.identity != identity:
            raise ValueError("DocumentService and MetaService identities do not match")
        if context is not None:
            self._validate_context(context)
        self.registry = registry or self.meta_service.registry
        self.policy = policy or DefaultAuthorizationPolicy()
        self.audit = audit or NoOpAuditHook()
        self.clock = clock or (lambda: datetime.now(UTC))
        self._physical_cache: dict[tuple[str, str], dict[str, str]] = {}

    def new(self, context: DocumentContext, doctype: str) -> Document:
        bundle = self._bundle(context, doctype)
        self._reject_direct_child(bundle)
        self._authorize(context, "create", bundle)
        values = {
            field.fieldname: _parse_default_value(field.fieldtype, thaw(field.default))
            for field in bundle.fields
            if field.creates_column and field.default is not None
            and field.fieldname not in _CONTROLLED_SYSTEM_FIELDS
        }
        return Document(doctype, values, is_new=True)

    def create(
        self, context: DocumentContext, doctype: str, data: Mapping[str, Any]
    ) -> Document:
        bundle = self._bundle(context, doctype)
        self._reject_direct_child(bundle)
        self._authorize(context, "create", bundle)
        mutable_data = dict(data)
        self._run_lifecycle("before_insert", doctype, mutable_data, context)
        self._run_lifecycle("validate", doctype, mutable_data, context)
        self._run_lifecycle("before_save", doctype, mutable_data, context)
        self.audit.record("before_create", context=context, doctype=doctype, data=data)
        with self.conn.transaction():
            values, children = self._prepare(context, bundle, mutable_data, creating=True)
            now = self.clock()
            identifier = str(uuid.uuid4())
            name = values.pop("name", None) or self._next_series_name(bundle, now) or identifier
            system = {
                "id": identifier, "name": name, "owner": context.principal or "system",
                "created_at": now, "created_by": context.principal or "system",
                "modified_at": now, "modified_by": context.principal or "system",
                "revision": 1, "lifecycle_state": "active", "docstatus": 0,
                "is_archived": False,
            }
            values = {**system, **values}
            self._insert(bundle, values)
            self._sync_children(context, bundle, identifier, children)
            result = self._get(context, bundle, identifier, authorize=False)
            self._run_lifecycle("after_insert", doctype, dict(result.data), context)
            self._run_lifecycle("after_save", doctype, dict(result.data), context)
            self.audit.record("after_create", context=context, document=result)
            return result

    def get(self, context: DocumentContext, doctype: str, identity: Any) -> Document:
        bundle = self._bundle(context, doctype)
        self._reject_direct_child(bundle)
        self._authorize(context, "read", bundle)
        doc = self._get(context, bundle, identity, authorize=False)
        self._authorize(context, "read", bundle, document=doc)
        return doc

    def list(
        self,
        context: DocumentContext,
        doctype: str,
        query: Mapping[str, Any] | None = None,
    ) -> DocumentListResult:
        bundle = self._bundle(context, doctype)
        self._reject_direct_child(bundle)
        self._authorize(context, "read", bundle)
        query = dict(query or {})
        allowed_query = {"filters", "sort", "order", "limit", "offset", "include_archived"}
        unknown_query = set(query) - allowed_query
        if unknown_query:
            raise DocumentValidationError(f"unknown list query keys: {sorted(unknown_query)}")
        limit = max(0, min(int(query.get("limit", 20)), 1000))
        offset = max(0, int(query.get("offset", 0)))
        physical = self._physical(bundle)
        clauses: list[Any] = []
        params: list[Any] = []
        filters = query.get("filters") or {}
        if not isinstance(filters, Mapping):
            raise DocumentValidationError("filters must be a mapping")
        readable = set(self.policy.readable_fields(context, bundle))
        for fieldname, value in filters.items():
            field = bundle.field_map.get(fieldname)
            if field is None or fieldname not in readable or field.sensitive or not field.creates_column:
                raise DocumentValidationError(f"invalid filter field: {fieldname!r}")
            column = self._column(bundle, fieldname)
            if column not in physical:
                raise DocumentValidationError(f"unstored filter field: {fieldname!r}")
            col_ident = sql.Identifier(column)
            if value is None:
                clauses.append(sql.SQL("{} IS NULL").format(col_ident))
            elif isinstance(value, (list, tuple)) and len(value) == 2 and isinstance(value[0], str):
                op = value[0].strip().lower()
                operand = value[1]
                if op in {"=", "!=", ">", ">=", "<", "<="}:
                    if operand is None and op in {"=", "!="}:
                        clauses.append(sql.SQL("{} IS NULL" if op == "=" else "{} IS NOT NULL").format(col_ident))
                    else:
                        coerced = self._coerce_validate(field, operand, filters)
                        clauses.append(sql.SQL(f"{{}} {op} %s").format(col_ident))
                        params.append(self._db_value(field, coerced, physical[column]))
                elif op in {"like", "ilike"}:
                    if not isinstance(operand, str) or len(operand) > 200:
                        raise DocumentValidationError(f"invalid {op} operand for {fieldname!r}")
                    clauses.append(sql.SQL("CAST({} AS TEXT) ILIKE %s").format(col_ident))
                    params.append(operand)
                elif op in {"in", "not in"}:
                    if not isinstance(operand, (list, tuple)) or not operand or len(operand) > 200:
                        raise DocumentValidationError(f"invalid {op} operand for {fieldname!r}")
                    coerced_list = [
                        self._db_value(field, self._coerce_validate(field, item, filters), physical[column])
                        for item in operand
                    ]
                    if op == "in":
                        clauses.append(sql.SQL("{} = ANY(%s)").format(col_ident))
                    else:
                        clauses.append(sql.SQL("NOT ({} = ANY(%s))").format(col_ident))
                    params.append(coerced_list)
                elif op == "between":
                    if not isinstance(operand, (list, tuple)) or len(operand) != 2:
                        raise DocumentValidationError(f"between operand for {fieldname!r} requires [low, high]")
                    low = self._db_value(field, self._coerce_validate(field, operand[0], filters), physical[column])
                    high = self._db_value(field, self._coerce_validate(field, operand[1], filters), physical[column])
                    clauses.append(sql.SQL("{} BETWEEN %s AND %s").format(col_ident))
                    params.extend([low, high])
                else:
                    raise DocumentValidationError(f"unsupported filter operator: {op!r}")
            else:
                coerced = self._coerce_validate(field, value, filters)
                clauses.append(sql.SQL("{} = %s").format(col_ident))
                params.append(self._db_value(field, coerced, physical[column]))
        if not query.get("include_archived") and "is_archived" in physical:
            clauses.append(sql.SQL("{} = FALSE").format(sql.Identifier("is_archived")))
        if "owner" in physical and hasattr(self.policy, "owner_filter"):
            required_owner = self.policy.owner_filter(context, "read", bundle)
            if required_owner is not None:
                clauses.append(sql.SQL("{} = %s").format(sql.Identifier("owner")))
                params.append(required_owner)
        if hasattr(self.policy, "user_permission_sql_constraints"):
            for up_field, allowed_vals in self.policy.user_permission_sql_constraints(context, bundle):
                if up_field == "name":
                    if "name" in physical:
                        clauses.append(sql.SQL("{} = ANY(%s)").format(sql.Identifier("name")))
                        params.append(list(allowed_vals))
                else:
                    if up_field in bundle.field_map:
                        up_col = self._column(bundle, up_field)
                        if up_col in physical:
                            clauses.append(
                                sql.SQL("({} IS NULL OR {} = ANY(%s))").format(
                                    sql.Identifier(up_col), sql.Identifier(up_col)
                                )
                            )
                            params.append(list(allowed_vals))
        where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(clauses) if clauses else sql.SQL("")
        table = self._table(bundle)
        total = self.conn.execute(
            sql.SQL("SELECT COUNT(*) AS count FROM {}{}").format(table, where), tuple(params)
        ).fetchone()["count"]
        sort_name = query.get("sort") or bundle.doctype_properties.get("default_sort_field") or "name"
        sort_field = bundle.field_map.get(sort_name)
        if (
            sort_name not in readable
            or (sort_field is not None and sort_field.sensitive)
            or self._column(bundle, sort_name) not in physical
        ):
            raise DocumentValidationError(f"invalid sort field: {sort_name!r}")
        order = str(query.get("order") or bundle.doctype_properties.get("default_sort_order") or "asc").lower()
        if order not in {"asc", "desc"}:
            raise DocumentValidationError("sort order must be 'asc' or 'desc'")
        statement = sql.SQL("SELECT * FROM {}{} ORDER BY {} {} LIMIT %s OFFSET %s").format(
            table, where, sql.Identifier(self._column(bundle, sort_name)), sql.SQL(order.upper())
        )
        rows = self.conn.execute(statement, (*params, limit, offset)).fetchall()
        raw_items = [self._document_from_row(context, bundle, row) for row in rows]
        if context.system or context.principal == "Administrator":
            items = tuple(raw_items)
        else:
            items = tuple(
                doc for doc in raw_items
                if self.policy.authorize(context, "read", bundle, document=doc)
            )
            if len(items) < len(raw_items):
                total = len(items) if offset == 0 and len(rows) < limit else max(0, int(total) - (len(raw_items) - len(items)))
        return DocumentListResult(items, int(total), limit, offset)

    def search_links(
        self,
        context: DocumentContext,
        doctype: str,
        text: str = "",
        limit: int = 20,
    ) -> tuple[dict[str, Any], ...]:
        """Return bounded readable document identities for Link controls."""
        bundle = self._bundle(context, doctype)
        self._authorize(context, "read", bundle)
        if not isinstance(text, str) or len(text) > 100:
            raise DocumentValidationError("link search text must be at most 100 characters")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise DocumentValidationError("link search limit must be between 1 and 50")

        physical = self._physical(bundle)
        readable = set(self.policy.readable_fields(context, bundle))
        configured = bundle.doctype_properties.get("search_fields") or ()
        if isinstance(configured, str):
            configured = [item.strip() for item in configured.split(",") if item.strip()]
        title_field = bundle.doctype_properties.get("title_field")
        candidates = ["name", title_field, *configured]
        candidates.extend(field.fieldname for field in bundle.fields if field.searchable)
        search_fields = []
        for name in candidates:
            field = bundle.field_map.get(name) if isinstance(name, str) else None
            if (
                field is not None and name in readable and not field.sensitive
                and field.creates_column and self._column(bundle, name) in physical
                and name not in search_fields
            ):
                search_fields.append(name)
        if "name" not in search_fields:
            raise DocumentPermissionError(f"{doctype!r} identity is not readable")

        clauses = []
        params: list[Any] = []
        if text:
            escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            clauses.append(sql.SQL("({})").format(sql.SQL(" OR ").join(
                sql.SQL("CAST({} AS TEXT) ILIKE %s ESCAPE E'\\\\'").format(
                    sql.Identifier(self._column(bundle, name))
                ) for name in search_fields
            )))
            params.extend(pattern for _ in search_fields)
        if "is_archived" in physical:
            clauses.append(sql.SQL("{} = FALSE").format(sql.Identifier("is_archived")))
        if "owner" in physical and hasattr(self.policy, "owner_filter"):
            required_owner = self.policy.owner_filter(context, "read", bundle)
            if required_owner is not None:
                clauses.append(sql.SQL("{} = %s").format(sql.Identifier("owner")))
                params.append(required_owner)
        if hasattr(self.policy, "user_permission_sql_constraints"):
            for up_field, allowed_vals in self.policy.user_permission_sql_constraints(context, bundle):
                if up_field == "name":
                    if "name" in physical:
                        clauses.append(sql.SQL("{} = ANY(%s)").format(sql.Identifier("name")))
                        params.append(list(allowed_vals))
                elif up_field in bundle.field_map:
                    up_col = self._column(bundle, up_field)
                    if up_col in physical:
                        clauses.append(
                            sql.SQL("({} IS NULL OR {} = ANY(%s))").format(
                                sql.Identifier(up_col), sql.Identifier(up_col)
                            )
                        )
                        params.append(list(allowed_vals))
        where = sql.SQL(" WHERE ") + sql.SQL(" AND ").join(clauses) if clauses else sql.SQL("")
        name_column = sql.Identifier(self._column(bundle, "name"))
        title = title_field if title_field in search_fields else "name"
        rows = self.conn.execute(
            sql.SQL("SELECT {} AS name, {} AS label FROM {}{} ORDER BY {} ASC LIMIT %s").format(
                name_column, sql.Identifier(self._column(bundle, title)),
                self._table(bundle), where, name_column,
            ),
            (*params, limit),
        ).fetchall()
        if not (context.system or context.principal == "Administrator"):
            full_rows = self.conn.execute(
                sql.SQL("SELECT * FROM {}{} ORDER BY {} ASC LIMIT %s").format(
                    self._table(bundle), where, name_column,
                ),
                (*params, limit),
            ).fetchall()
            allowed_names = {
                r["name"] for r in full_rows
                if self.policy.authorize(context, "read", bundle, document=r)
            }
            rows = [r for r in rows if r["name"] in allowed_names]
        return tuple({"value": row["name"], "label": row["label"] or row["name"]} for row in rows)

    def update(
        self,
        context: DocumentContext,
        doctype: str,
        identity: Any,
        patch: Mapping[str, Any],
        expected_revision: int | None = None,
    ) -> Document:
        bundle = self._bundle(context, doctype)
        self._reject_direct_child(bundle)
        self._authorize(context, "write", bundle)
        mutable_data = dict(patch)
        self._run_lifecycle("before_update", doctype, mutable_data, context)
        self._run_lifecycle("validate", doctype, mutable_data, context)
        self._run_lifecycle("before_save", doctype, mutable_data, context)
        self.audit.record("before_update", context=context, doctype=doctype, identity=identity, patch=patch)
        with self.conn.transaction():
            current = self._get(context, bundle, identity, authorize=False, lock=True)
            self._authorize(context, "write", bundle, document=current)
            if bool(bundle.doctype_properties.get("is_submittable")):
                cur_docstatus = int(current.data.get("docstatus") or 0)
                if cur_docstatus == 2:
                    raise DocumentValidationError(
                        f"Cancelled {doctype} record cannot be edited. Amend it to create a new draft."
                    )
                if cur_docstatus == 1:
                    disallowed = [
                        k for k in mutable_data
                        if not getattr(bundle.field_map.get(k), "allow_on_submit", False)
                    ]
                    if not mutable_data or disallowed:
                        raise DocumentValidationError(
                            f"Submitted {doctype} record cannot be edited except allow_on_submit fields."
                        )
            if expected_revision is not None and current.revision != expected_revision:
                raise DocumentConflictError(
                    f"expected revision {expected_revision}, found {current.revision}"
                )
            merged = current.to_dict()
            merged.update(thaw(mutable_data))
            values, children = self._prepare(
                context, bundle, merged, creating=False, supplied=set(mutable_data),
                previous=current.data,
            )
            children = {name: rows for name, rows in children.items() if name in mutable_data}
            if "name" in mutable_data and mutable_data["name"] != current.name and not bool(
                bundle.doctype_properties.get("business_name_mutable", False)
            ):
                raise DocumentValidationError("document name is immutable")
            values.pop("id", None)
            physical = self._physical(bundle)
            now = self.clock()
            if "modified_at" in physical:
                values["modified_at"] = now
            if "modified_by" in physical:
                values["modified_by"] = context.principal or "system"
            revision = current.revision + 1
            if "revision" in physical:
                values["revision"] = revision
            self._update_row(bundle, current.id or current.name, values, current.revision)
            self._sync_children(context, bundle, current.id, children)
            result = self._get(context, bundle, current.id or current.name, authorize=False)
            self._run_lifecycle("on_update", doctype, dict(result.data), context)
            self._run_lifecycle("after_save", doctype, dict(result.data), context)
            self._run_lifecycle("after_update", doctype, dict(result.data), context)
            self.audit.record("after_update", context=context, document=result)
            return result

    def save(
        self,
        context: DocumentContext,
        document: Document,
        expected_revision: int | None = None,
    ) -> Document:
        if document.is_new or not (document.id or document.name):
            return self.create(context, document.doctype, document.data)
        revision = document.revision if expected_revision is None else expected_revision
        bundle = self._bundle(context, document.doctype)
        writable = set(self.policy.writable_fields(context, bundle))
        patch = {
            name: value for name, value in document.data.items()
            if name in writable and not bundle.field_map[name].sensitive and (
                not bundle.field_map[name].is_system
                or name == "name"
            )
        }
        return self.update(
            context, document.doctype, document.id or document.name,
            patch, expected_revision=revision,
        )

    def archive(self, context: DocumentContext, doctype: str, identity: Any) -> Document:
        bundle = self._bundle(context, doctype)
        self._reject_direct_child(bundle)
        self._authorize(context, "archive", bundle)
        physical = self._physical(bundle)
        if "is_archived" not in physical:
            raise DocumentStorageError(f"DocType {doctype!r} has no archive state column")
        patch = {"is_archived": True}
        if "lifecycle_state" in physical:
            patch["lifecycle_state"] = "archived"
        self.audit.record("before_archive", context=context, doctype=doctype, identity=identity)
        with self.conn.transaction():
            current = self._get(context, bundle, identity, authorize=False, lock=True)
            self._authorize(context, "archive", bundle, document=current)
            if bool(bundle.doctype_properties.get("is_submittable")) and int(current.data.get("docstatus") or 0) == 1:
                raise DocumentValidationError(
                    f"Submitted {doctype} record cannot be archived. Cancel it first."
                )
            values = dict(patch)
            values["modified_at"] = self.clock()
            values["modified_by"] = context.principal or "system"
            if "revision" in physical:
                values["revision"] = current.revision + 1
            self._update_row(bundle, current.id or current.name, values, current.revision)
            result = self._get(context, bundle, current.id or current.name, authorize=False)
            self.audit.record("after_archive", context=context, document=result)
            return result

    def _transition_docstatus(
        self,
        context: DocumentContext,
        doctype: str,
        identity: Any,
        action: str,
    ) -> Document:
        from galaxy.core.lifecycle_actions import plan_lifecycle_transition

        bundle = self._bundle(context, doctype)
        self._reject_direct_child(bundle)
        self._authorize(context, action, bundle)
        physical = self._physical(bundle)
        self.audit.record(f"before_{action}", context=context, doctype=doctype, identity=identity)
        with self.conn.transaction():
            current = self._get(context, bundle, identity, authorize=False, lock=True)
            self._authorize(context, action, bundle, document=current)
            plan = plan_lifecycle_transition(
                action,
                current.data,
                is_submittable=bool(bundle.doctype_properties.get("is_submittable")),
                allow_amend=bool(bundle.doctype_properties.get("allow_amend", True)),
            )
            mutable_data = dict(current.data)
            self._run_lifecycle(f"before_{action}", doctype, mutable_data, context)
            values = {
                k: v for k, v in plan.payload.items()
                if k in physical
            }
            if "modified_at" in physical:
                values["modified_at"] = self.clock()
            if "modified_by" in physical:
                values["modified_by"] = context.principal or "system"
            if "revision" in physical:
                values["revision"] = current.revision + 1
            self._update_row(bundle, current.id or current.name, values, current.revision)
            result = self._get(context, bundle, current.id or current.name, authorize=False)
            self._run_lifecycle(f"after_{action}", doctype, dict(result.data), context)
            self.audit.record(f"after_{action}", context=context, document=result)
            return result

    def submit(self, context: DocumentContext, doctype: str, identity: Any) -> Document:
        """Transition a Draft (docstatus=0) submittable document to Submitted (1)."""
        return self._transition_docstatus(context, doctype, identity, "submit")

    def cancel(self, context: DocumentContext, doctype: str, identity: Any) -> Document:
        """Transition a Submitted (docstatus=1) document to Cancelled (2)."""
        return self._transition_docstatus(context, doctype, identity, "cancel")

    def amend(self, context: DocumentContext, doctype: str, identity: Any) -> dict[str, Any]:
        """Authorize and create a real Draft clone from a Cancelled (docstatus=2) document."""
        from galaxy.core.lifecycle_actions import plan_lifecycle_transition

        bundle = self._bundle(context, doctype)
        self._reject_direct_child(bundle)
        self._authorize(context, "amend", bundle)
        self._authorize(context, "create", bundle)
        current = self._get(context, bundle, identity, authorize=False)
        self._authorize(context, "amend", bundle, document=current)
        plan = plan_lifecycle_transition(
            "amend",
            current.data,
            is_submittable=bool(bundle.doctype_properties.get("is_submittable")),
            allow_amend=bool(bundle.doctype_properties.get("allow_amend", True)),
        )
        # Build clean writable clone payload (dropping immutable system columns)
        _drop_cols = {
            "id", "created_at", "created_by", "modified_at", "modified_by",
            "revision", "docstatus", "lifecycle_state", "is_archived",
        }
        _child_drop_cols = _CONTROLLED_SYSTEM_FIELDS | {"name", "parent", "parentfield", "parenttype"}
        physical = self._physical(bundle)
        writable = set(self.policy.writable_fields(context, bundle))
        seed: dict[str, Any] = {}
        for k, v in current.data.items():
            if k in _drop_cols:
                continue
            if k == "name":
                seed["name"] = f"{current.name}-1"
                continue
            if k in bundle.field_map and bundle.field_map[k].is_child_table:
                if getattr(bundle.field_map[k], "no_copy", False):
                    continue
                seed[k] = [
                    {ck: cv for ck, cv in dict(row).items() if ck not in _child_drop_cols}
                    for row in (v or ())
                ]
                continue
            if k in bundle.field_map and getattr(bundle.field_map[k], "no_copy", False):
                continue
            if k in writable:
                seed[k] = v
        if "amended_from" in physical or "amended_from" in bundle.field_map:
            seed["amended_from"] = current.name
        created = self.create(context, doctype, seed)
        self.audit.record("after_amend", context=context, document=created)
        return {
            "action": "amend",
            "document": created.to_dict(),
            "amended_from": current.name,
            "draft_seed": dict(plan.payload),
            "redirect_url": f"/records/{doctype}/{created.name}",
        }

    def delete(
        self,
        context: DocumentContext,
        doctype: str,
        identity: Any,
        policy: str | None = None,
    ) -> None:
        bundle = self._bundle(context, doctype)
        self._reject_direct_child(bundle)
        self._authorize(context, "delete", bundle)
        if policy in {"archive", "archive_only", "soft"}:
            self.archive(context, doctype, identity)
            return
        if policy not in {None, "delete", "hard", "cascade"}:
            raise DocumentValidationError(f"unsupported deletion policy: {policy!r}")
        self.audit.record("before_delete", context=context, doctype=doctype, identity=identity)
        with self.conn.transaction():
            current = self._get(context, bundle, identity, authorize=False, lock=True)
            self._authorize(context, "delete", bundle, document=current)
            if bool(bundle.doctype_properties.get("is_submittable")) and int(current.data.get("docstatus") or 0) == 1:
                raise DocumentValidationError(
                    f"Submitted {doctype} record cannot be deleted. Cancel it first."
                )
            for field in bundle.fields:
                if not field.is_child_table:
                    continue
                child = self._bundle(context, field.child_doctype or "")
                child_columns = self._physical(child)
                if "parent_id" in child_columns:
                    self.conn.execute(
                        sql.SQL("DELETE FROM {} WHERE {} = %s AND {} = %s").format(
                            self._table(child), sql.Identifier("parent_id"),
                            sql.Identifier("parent_field"),
                        ),
                        (current.id, field.fieldname),
                    )
            identity_column, identity_value = self._identity(bundle, current.id or current.name)
            self.conn.execute(
                sql.SQL("DELETE FROM {} WHERE {} = %s").format(
                    self._table(bundle), sql.Identifier(identity_column)
                ),
                (identity_value,),
            )
            self.audit.record("after_delete", context=context, document=current)

    def _bundle(self, context: DocumentContext, doctype: str) -> CompiledMetaBundle:
        self._validate_context(context)
        try:
            bundle = self.meta_service.get_meta(
                MetaContext(
                    context.site,
                    context.fingerprint,
                    context.tenant,
                    context.principal,
                ),
                doctype,
            )
        except (KeyError, ValueError) as exc:
            raise DocumentValidationError(str(exc)) from exc
        if bundle.storage_mode != "table" or bundle.is_single or not bundle.table_name:
            raise DocumentStorageError(
                f"DocType {doctype!r} storage mode {bundle.storage_mode!r} is unsupported"
            )
        return bundle

    @staticmethod
    def _reject_direct_child(bundle: CompiledMetaBundle) -> None:
        if bundle.is_child:
            raise DocumentValidationError(
                f"child DocType {bundle.doctype!r} is writable only through its parent aggregate"
            )

    def _authorize(self, context, action, bundle, document=None) -> None:
        if not self.policy.authorize(context, action, bundle, document):
            raise DocumentPermissionError(
                f"{context.principal or 'anonymous'} may not {action} {bundle.doctype}"
            )

    def _prepare(
        self,
        context: DocumentContext,
        bundle: CompiledMetaBundle,
        data: Mapping[str, Any],
        *,
        creating: bool,
        supplied: set[str] | None = None,
        child: bool = False,
        previous: Mapping[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, list[Mapping[str, Any]]]]:
        if not isinstance(data, Mapping):
            raise DocumentValidationError("document data must be a mapping")
        supplied = set(data) if supplied is None else set(supplied)
        unknown = set(data) - set(bundle.field_map)
        if unknown:
            raise DocumentValidationError(f"unknown fields: {sorted(unknown)}")
        writable = set(bundle.writable_fields) if child else set(self.policy.writable_fields(context, bundle))
        for name in supplied:
            field = bundle.field_map[name]
            if name in _CONTROLLED_SYSTEM_FIELDS and not (child and name in {"id", "name"}):
                raise DocumentValidationError(f"field {name!r} is system controlled")
            if field.sensitive or field.read_only or field.immutable or name not in writable:
                if child and name in {"id", "name"}:
                    continue
                raise DocumentValidationError(f"field {name!r} is not writable")
            if (
                not creating
                and getattr(field, "set_only_once", False)
                and previous is not None
                and not self._is_empty(previous.get(name))
                and data.get(name) != previous.get(name)
            ):
                raise DocumentValidationError(f"{bundle.doctype}.{name}: can only be set once")
        values: dict[str, Any] = {}
        children: dict[str, list[Mapping[str, Any]]] = {}
        source = dict(data)
        for field in bundle.fields:
            name = field.fieldname
            if field.is_layout:
                continue
            if field.is_child_table:
                raw = source.get(name, [])
                if raw is None:
                    raw = []
                if not isinstance(raw, (list, tuple)) or any(not isinstance(item, Mapping) for item in raw):
                    raise DocumentValidationError(f"field {name!r} requires a list of child mappings")
                if field.required and not raw:
                    raise DocumentValidationError(f"{bundle.doctype}.{name}: is required")
                children[name] = list(raw)
                continue
            if name in source:
                raw = source[name]
            elif creating and field.default is not None:
                raw = _parse_default_value(field.fieldtype, thaw(field.default))
            else:
                raw = None
            if field.is_system and name not in source:
                continue
            if name in _CONTROLLED_SYSTEM_FIELDS:
                continue
            try:
                values[name] = self.registry.coerce(field, raw)
            except (FieldTypeError, TypeError, ValueError) as exc:
                raise DocumentValidationError(f"{bundle.doctype}.{name}: {exc}") from exc
        condition_document = {**source, **values, **children}
        for field in bundle.fields:
            name = field.fieldname
            if (
                name in supplied and field.read_only_when is not None
                and field.read_only_when.evaluate(condition_document)
            ):
                raise DocumentValidationError(
                    f"{bundle.doctype}.{name}: is read-only under the current condition"
                )
            if (
                field.required_when is not None
                and field.required_when.evaluate(condition_document)
                and self._is_empty(condition_document.get(name))
            ):
                raise DocumentValidationError(
                    f"{bundle.doctype}.{name}: is required under the current condition"
                )
        validation_context = {
            **source,
            **values,
            "target_exists": lambda target, name: self._target_exists(
                context, target, name
            ),
        }
        for field in bundle.fields:
            if field.is_layout or field.is_child_table or field.fieldname not in values:
                continue
            value = values[field.fieldname]
            try:
                self.registry.validate(field, value, validation_context)
            except (FieldTypeError, TypeError, ValueError) as exc:
                raise DocumentValidationError(f"{bundle.doctype}.{field.fieldname}: {exc}") from exc
            if isinstance(value, str) and field.length is not None and len(value) > field.length:
                raise DocumentValidationError(
                    f"{bundle.doctype}.{field.fieldname}: exceeds maximum length {field.length}"
                )
            if field.required and isinstance(value, str) and not value.strip():
                raise DocumentValidationError(
                    f"{bundle.doctype}.{field.fieldname}: is required"
                )
            if field.fieldtype == "Link" and value is not None:
                target = field.relation_target or field.options
                if not target or not self._target_exists(context, target, value):
                    raise DocumentValidationError(
                        f"{bundle.doctype}.{field.fieldname}: target {target}.{value} does not exist"
                    )
        return values, children

    @staticmethod
    def _is_empty(value: Any) -> bool:
        return value is None or value == "" or (
            isinstance(value, str) and not value.strip()
        ) or (isinstance(value, (list, tuple, set, frozenset, dict)) and not value)

    def _coerce_validate(self, field, value, context):
        try:
            result = self.registry.coerce(field, value)
            self.registry.validate(field, result, context)
            return result
        except (FieldTypeError, TypeError, ValueError) as exc:
            raise DocumentValidationError(f"field {field.fieldname!r}: {exc}") from exc

    def _target_exists(
        self, context: DocumentContext, doctype: str, name: str
    ) -> bool:
        try:
            bundle = self._bundle(context, doctype)
            physical = self._physical(bundle)
        except (KeyError, ValueError):
            return False
        if bundle.storage_mode != "table" or not bundle.table_name or "name" not in physical:
            return False
        return self.conn.execute(
            sql.SQL("SELECT 1 FROM {} WHERE {} = %s LIMIT 1").format(
                self._table(bundle), sql.Identifier(self._column(bundle, "name"))
            ),
            (name,),
        ).fetchone() is not None

    def _get(self, context, bundle, identity, *, authorize, lock=False) -> Document:
        if authorize:
            self._authorize(context, "read", bundle)
        column, value = self._identity(bundle, identity)
        suffix = sql.SQL(" FOR UPDATE") if lock else sql.SQL("")
        row = self.conn.execute(
            sql.SQL("SELECT * FROM {} WHERE {} = %s{}").format(
                self._table(bundle), sql.Identifier(column), suffix
            ),
            (value,),
        ).fetchone()
        if row is None:
            raise DocumentNotFoundError(f"{bundle.doctype} {identity!r} was not found")
        return self._document_from_row(context, bundle, row)

    def _document_from_row(self, context, bundle, row, *, via_parent: bool = False) -> Document:
        readable = set(bundle.readable_fields) if via_parent else set(self.policy.readable_fields(context, bundle))
        data: dict[str, Any] = {}
        for field in bundle.fields:
            if field.fieldname not in readable or field.is_layout or field.sensitive:
                continue
            if field.is_child_table:
                data[field.fieldname] = self._load_children(context, bundle, field, row.get("id"))
                continue
            column = self._column(bundle, field.fieldname)
            if column not in row:
                continue
            data[field.fieldname] = self._runtime_value(field, row[column])
        return Document(bundle.doctype, data)

    def _load_children(self, context, parent_bundle, field, parent_id):
        child = self._bundle(context, field.child_doctype or "")
        physical = self._physical(child)
        if not {"parent_id", "parent_field"} <= set(physical):
            raise DocumentStorageError(f"child DocType {child.doctype!r} lacks parent envelope")
        order = sql.Identifier("idx") if "idx" in physical else sql.Identifier("name")
        rows = self.conn.execute(
            sql.SQL("SELECT * FROM {} WHERE {} = %s AND {} = %s ORDER BY {}").format(
                self._table(child), sql.Identifier("parent_id"),
                sql.Identifier("parent_field"), order,
            ),
            (parent_id, field.fieldname),
        ).fetchall()
        return tuple(self._document_from_row(context, child, row, via_parent=True).data for row in rows)

    def _sync_children(self, context, parent, parent_id, collections) -> None:
        for parent_field in parent.fields:
            if not parent_field.is_child_table:
                continue
            if parent_field.fieldname not in collections:
                continue
            child = self._bundle(context, parent_field.child_doctype or "")
            physical = self._physical(child)
            required_envelope = {"parent_id", "parent_doctype", "parent_field", "idx"}
            if not required_envelope <= set(physical):
                raise DocumentStorageError(f"child DocType {child.doctype!r} lacks parent envelope")
            rows = self.conn.execute(
                sql.SQL("SELECT * FROM {} WHERE {} = %s AND {} = %s FOR UPDATE").format(
                    self._table(child), sql.Identifier("parent_id"), sql.Identifier("parent_field")
                ),
                (parent_id, parent_field.fieldname),
            ).fetchall()
            by_id = {str(row["id"]): row for row in rows if row.get("id") is not None}
            by_name = {str(row["name"]): row for row in rows if row.get("name") is not None}
            retained: set[str] = set()
            selection_field = None
            if parent_field.fieldtype == "Table MultiSelect":
                candidates = [
                    item for item in child.fields
                    if not item.is_system and item.creates_column and item.fieldtype == "Link"
                ]
                if len(candidates) != 1:
                    raise DocumentValidationError(
                        f"{parent.doctype}.{parent_field.fieldname}: Table MultiSelect child must define one Link field"
                    )
                selection_field = candidates[0].fieldname
            seen_selections: set[Any] = set()
            for idx, payload in enumerate(collections.get(parent_field.fieldname, []), start=1):
                payload = dict(payload)
                existing = None
                if payload.get("id") is not None:
                    existing = by_id.get(str(payload["id"]))
                    if existing is None:
                        raise DocumentValidationError("child id does not belong to this parent collection")
                elif payload.get("name") is not None:
                    existing = by_name.get(str(payload["name"]))
                    if existing is None:
                        raise DocumentValidationError("child name does not belong to this parent collection")
                for controlled in _CONTROLLED_SYSTEM_FIELDS - {"id"}:
                    if controlled not in payload:
                        continue
                    if existing is None or payload[controlled] != existing.get(controlled):
                        raise DocumentValidationError(
                            f"child field {controlled!r} is system controlled"
                        )
                    payload.pop(controlled)
                if selection_field is not None:
                    editable = {
                        name for name in payload
                        if name not in {"id", "name"}
                        and not child.field_map.get(name, child.field_map["id"]).is_system
                    }
                    if editable != {selection_field}:
                        raise DocumentValidationError(
                            f"{parent.doctype}.{parent_field.fieldname}: selection rows may only set {selection_field!r}"
                        )
                    if payload[selection_field] in seen_selections:
                        raise DocumentValidationError("Table MultiSelect selections must be unique")
                    seen_selections.add(payload[selection_field])
                source = self._logical_row(child, existing) if existing else {}
                source.update(payload)
                values, nested = self._prepare(
                    context, child, source, creating=existing is None,
                    supplied=set(payload), child=True,
                )
                if nested:
                    raise DocumentValidationError("nested child tables are not supported")
                child_id = str(existing["id"]) if existing else str(uuid.uuid4())
                child_name = str(existing["name"]) if existing else values.pop("name", None) or child_id
                retained.add(child_id)
                now = self.clock()
                values.update({
                    "id": child_id, "name": child_name, "parent_id": parent_id,
                    "parent_doctype": parent.doctype, "parent_field": parent_field.fieldname,
                    "idx": idx, "owner": context.principal or "system",
                    "modified_at": now, "modified_by": context.principal or "system",
                })
                if existing:
                    if "revision" in physical:
                        values["revision"] = int(existing.get("revision") or 0) + 1
                    self._update_row(child, child_id, values, int(existing.get("revision") or 0))
                else:
                    values.update({"created_at": now, "created_by": context.principal or "system", "revision": 1})
                    self._insert(child, values)
            stale = [row["id"] for row in rows if str(row["id"]) not in retained]
            if stale:
                self.conn.execute(
                    sql.SQL("DELETE FROM {} WHERE {} = ANY(%s)").format(
                        self._table(child), sql.Identifier("id")
                    ),
                    (stale,),
                )

    def _next_series_name(self, bundle: CompiledMetaBundle, now: datetime) -> str | None:
        """Generate sequential business name when DocType defines a series pattern (BUG-055)."""
        props = getattr(bundle, "doctype_properties", None) or {}
        pattern = str(props.get("business_name_pattern") or "").strip()
        if not pattern or "#" not in pattern:
            return None
        resolved = (
            pattern.replace(".YYYY.", f"{now.year:04d}")
            .replace(".YY.", f"{now.year % 100:02d}")
            .replace(".MM.", f"{now.month:02d}")
            .replace("YYYY", f"{now.year:04d}")
            .replace("MM", f"{now.month:02d}")
        )
        prefix_raw = resolved.split("#", 1)[0]
        if prefix_raw.endswith("."):
            prefix_raw = prefix_raw[:-1]
        from galaxy.model.naming import NamingRuleError, format_naming_series

        try:
            format_naming_series(resolved, 1)
        except NamingRuleError:
            return None
        rows = self.conn.execute(
            sql.SQL("SELECT {col} FROM {tbl} WHERE {col} LIKE %s").format(
                col=sql.Identifier("name"),
                tbl=sql.Identifier(bundle.table_name),
            ),
            (f"{prefix_raw}%",),
        ).fetchall()
        max_num = 0
        plen = len(prefix_raw)
        for row in rows:
            val = row["name"] if isinstance(row, dict) else row[0]
            if not isinstance(val, str) or not val.startswith(prefix_raw):
                continue
            tail = val[plen:]
            if tail.isdigit():
                num = int(tail)
                if num > max_num:
                    max_num = num
        return format_naming_series(resolved, max_num + 1)

    def _insert(self, bundle, values) -> None:
        physical = self._physical(bundle)
        stored = [
            (self._column(bundle, name), bundle.field_map.get(name), value)
            for name, value in values.items()
            if self._column(bundle, name) in physical
        ]
        if not stored:
            raise DocumentStorageError(f"DocType {bundle.doctype!r} has no writable columns")
        self.conn.execute(
            sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                self._table(bundle),
                sql.SQL(", ").join(sql.Identifier(name) for name, _, _ in stored),
                sql.SQL(", ").join(sql.Placeholder() for _ in stored),
            ),
            tuple(self._db_value(field, value, physical[name]) for name, field, value in stored),
        )

    def _update_row(self, bundle, identity, values, old_revision) -> None:
        physical = self._physical(bundle)
        stored = [
            (self._column(bundle, name), bundle.field_map.get(name), value)
            for name, value in values.items()
            if name != "id" and self._column(bundle, name) in physical
        ]
        identity_column, identity_value = self._identity(bundle, identity)
        clauses = [sql.SQL("{} = %s").format(sql.Identifier(identity_column))]
        params = [self._db_value(field, value, physical[name]) for name, field, value in stored]
        params.append(identity_value)
        if "revision" in physical:
            clauses.append(sql.SQL("{} = %s").format(sql.Identifier("revision")))
            params.append(old_revision)
        result = self.conn.execute(
            sql.SQL("UPDATE {} SET {} WHERE {}").format(
                self._table(bundle),
                sql.SQL(", ").join(
                    sql.SQL("{} = %s").format(sql.Identifier(name)) for name, _, _ in stored
                ),
                sql.SQL(" AND ").join(clauses),
            ),
            tuple(params),
        )
        if result.rowcount != 1:
            raise DocumentConflictError("document changed during update")

    def _logical_row(self, bundle, row) -> dict[str, Any]:
        if row is None:
            return {}
        return {
            field.fieldname: self._runtime_value(field, row[self._column(bundle, field.fieldname)])
            for field in bundle.fields
            if not field.is_layout and not field.is_child_table
            and self._column(bundle, field.fieldname) in row
        }

    @staticmethod
    def _runtime_value(field: CompiledField, value: Any) -> Any:
        if value is None:
            return None
        if field.fieldtype in {"JSON", "Multi Select"} and isinstance(value, str):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                return value
        if field.fieldtype == "Multi Select":
            return tuple(value)
        return value

    @staticmethod
    def _db_value(field: CompiledField | None, value: Any, physical_type: str) -> Any:
        value = thaw(value)
        if field is None or value is None:
            return value
        if field.fieldtype == "Multi Select":
            return json.dumps(value, separators=(",", ":"))
        if field.fieldtype == "JSON":
            return json.dumps(value, separators=(",", ":")) if physical_type in {"text", "character varying"} else Jsonb(value)
        return value

    def _identity(self, bundle, identity) -> tuple[str, Any]:
        if isinstance(identity, Mapping) or identity is None:
            raise DocumentValidationError("identity must be one id or name value")
        physical = self._physical(bundle)
        try:
            uuid.UUID(str(identity))
            candidate = self._column(bundle, "id")
        except (ValueError, AttributeError, TypeError):
            candidate = self._column(bundle, "name")
        if candidate not in physical:
            raise DocumentStorageError(f"DocType {bundle.doctype!r} lacks an identity column")
        return candidate, identity

    def _table(self, bundle) -> sql.Identifier:
        name = bundle.table_name
        if not isinstance(name, str) or not name or len(name.encode()) > 63 or "\x00" in name or "." in name:
            raise DocumentStorageError(f"invalid compiled table name for {bundle.doctype!r}")
        return sql.Identifier(name)

    def _column(self, bundle, fieldname: str) -> str:
        if bundle.doctype == "DocField":
            return _DOCFIELD_ALIASES.get(fieldname, fieldname)
        return fieldname

    def _physical(self, bundle) -> dict[str, str]:
        table = bundle.table_name
        key = (self.identity.fingerprint, table)
        cached = self._physical_cache.get(key)
        if cached is not None:
            return cached
        self._table(bundle)
        rows = self.conn.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = %s",
            (table,),
        ).fetchall()
        if not rows:
            raise DocumentStorageError(f"compiled table {table!r} does not exist")
        result = {row["column_name"]: row["data_type"] for row in rows}
        self._physical_cache[key] = result
        return result

    def _validate_context(self, context: DocumentContext) -> None:
        if (
            context.site != self.identity.site_key
            or context.fingerprint != self.identity.fingerprint
        ):
            raise DocumentValidationError(
                "document context identity does not match DocumentService identity"
            )

    def _run_lifecycle(
        self, event: str, doctype: str, doc: dict[str, Any],
        context: DocumentContext,
    ) -> None:
        """Run registered lifecycle hooks for an event."""
        ctx = {
            "principal": context.principal,
            "request_id": context.request_id,
            "system": context.system,
        }
        _lifecycle.run(event, doctype, doc, ctx)
