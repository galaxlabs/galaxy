"""Authorization boundary for document operations."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol

from galaxy.document.models import DocumentContext
from galaxy.model.compiler import CompiledMetaBundle


class AuthorizationPolicy(Protocol):
    def authorize(
        self,
        context: DocumentContext,
        action: str,
        bundle: CompiledMetaBundle,
        document: Any = None,
    ) -> bool: ...

    def readable_fields(
        self, context: DocumentContext, bundle: CompiledMetaBundle
    ) -> tuple[str, ...]: ...

    def writable_fields(
        self, context: DocumentContext, bundle: CompiledMetaBundle
    ) -> tuple[str, ...]: ...


class DefaultAuthorizationPolicy:
    """Deny by default; system and Administrator contexts are trusted."""

    @staticmethod
    def _trusted(context: DocumentContext) -> bool:
        return context.system or context.principal == "Administrator"

    def authorize(self, context, action, bundle, document=None) -> bool:
        del action, bundle, document
        return self._trusted(context)

    def readable_fields(self, context, bundle) -> tuple[str, ...]:
        return bundle.readable_fields if self._trusted(context) else ()

    def writable_fields(self, context, bundle) -> tuple[str, ...]:
        return bundle.writable_fields if self._trusted(context) else ()


_ACTION_TO_PERM_COL = {
    "read": '"read"',
    "list": '"read"',
    "get": '"read"',
    "write": '"write"',
    "update": '"write"',
    "edit": '"write"',
    "create": '"create"',
    "insert": '"create"',
    "delete": '"delete"',
    "remove": '"delete"',
    "submit": "submit",
    "cancel": "cancel",
    "amend": "amend",
    "export": "export",
    "import": '"import"',
    "share": "share",
    "print": "print",
}


class RoleBasedAuthorizationPolicy:
    """RBAC + if_owner + Frappe-style User Permission scoping policy.

    Evaluates:
      1. System / Administrator -> allow.
      2. Roles from ``__User Role`` (+ ``All`` for authenticated users, ``Guest`` otherwise).
      3. ``__DocPerm`` rule for ``(doctype, roles, action)`` (default-deny).
      4. ``if_owner`` restriction when document is supplied.
      5. ``__User Permission`` row-level scoping (e.g. Company / Branch / Region / Client):
         - When a document IS the ``allow_doctype`` itself, its ``name``/``id`` must be in allowed values.
         - When a document has a Link field pointing to ``allow_doctype``, that field's value must be in allowed values.
    """

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    @staticmethod
    def _trusted(context: DocumentContext) -> bool:
        return context.system or context.principal == "Administrator"

    def user_roles(self, principal: str) -> tuple[str, ...]:
        if not principal or principal == "Guest":
            return ("Guest",)
        rows = self._conn.execute(
            'SELECT role_name FROM "__User Role" WHERE user_name = %s',
            (principal,),
        ).fetchall()
        roles = {r["role_name"] if isinstance(r, dict) else r[0] for r in rows}
        roles.add("All")
        return tuple(sorted(roles))

    def user_permissions(self, principal: str, doctype: str) -> dict[str, set[str]]:
        """Return ``{allow_doctype: {for_value, ...}}`` applicable to ``doctype``."""
        if not principal or principal == "Guest":
            return {}
        rows = self._conn.execute(
            'SELECT allow_doctype, for_value, applicable_for, apply_to_all_doctypes '
            'FROM "__User Permission" '
            'WHERE user_name = %s AND enabled = TRUE',
            (principal,),
        ).fetchall()
        scoped: dict[str, set[str]] = {}
        for row in rows:
            allow_dt = row["allow_doctype"] if isinstance(row, dict) else row[0]
            for_val = row["for_value"] if isinstance(row, dict) else row[1]
            app_for = row["applicable_for"] if isinstance(row, dict) else row[2]
            apply_all = row["apply_to_all_doctypes"] if isinstance(row, dict) else row[3]
            if apply_all or (app_for and app_for == doctype):
                scoped.setdefault(allow_dt, set()).add(str(for_val))
        return scoped

    @staticmethod
    def _doc_value(document: Any, key: str) -> Any:
        if document is None:
            return None
        if isinstance(document, Mapping):
            return document.get(key)
        val = getattr(document, key, None)
        if val is None:
            data = getattr(document, "data", None)
            if isinstance(data, Mapping):
                val = data.get(key)
        return val

    def user_permission_sql_constraints(
        self, context: DocumentContext, bundle: CompiledMetaBundle
    ) -> list[tuple[str, tuple[str, ...]]]:
        """Return SQL-pushable ``(fieldname, allowed_values)`` constraints for ``list()``."""
        if self._trusted(context):
            return []
        scoped = self.user_permissions(context.principal, bundle.doctype)
        if not scoped:
            return []
        constraints: list[tuple[str, tuple[str, ...]]] = []
        if bundle.doctype in scoped:
            allowed = tuple(sorted(scoped[bundle.doctype]))
            constraints.append(("name", allowed))
        for field in bundle.fields:
            if getattr(field, "fieldtype", None) not in ("Link",):
                continue
            target = getattr(field, "relation_target", None) or getattr(field, "options", None)
            if target and target in scoped:
                allowed = tuple(sorted(scoped[target]))
                constraints.append((field.fieldname, allowed))
        return constraints

    def _passes_user_permissions(
        self, principal: str, bundle: CompiledMetaBundle, document: Any
    ) -> bool:
        if document is None:
            return True
        scoped = self.user_permissions(principal, bundle.doctype)
        if not scoped:
            return True

        # 1. Direct restriction on the DocType itself (e.g. allow=Company on Company)
        if bundle.doctype in scoped:
            allowed = scoped[bundle.doctype]
            doc_name = self._doc_value(document, "name") or self._doc_value(document, "id")
            if doc_name is None or str(doc_name) not in allowed:
                return False

        # 2. Link-field restrictions (e.g. allow=Branch on Invoice.branch)
        for field in bundle.fields:
            if getattr(field, "fieldtype", None) not in ("Link",):
                continue
            target = getattr(field, "relation_target", None) or getattr(field, "options", None)
            if target and target in scoped:
                val = self._doc_value(document, field.fieldname)
                if val is not None and str(val) not in scoped[target]:
                    return False
        return True

    def authorize(
        self,
        context: DocumentContext,
        action: str,
        bundle: CompiledMetaBundle,
        document: Any = None,
    ) -> bool:
        if self._trusted(context):
            return True
        col = _ACTION_TO_PERM_COL.get(action.lower())
        if not col:
            return False
        roles = self.user_roles(context.principal)
        if not roles:
            return False
        placeholders = ", ".join("%s" for _ in roles)
        rows = self._conn.execute(
            f'SELECT {col} AS allowed, if_owner '
            f'FROM "__DocPerm" '
            f'WHERE parent_doctype = %s AND role IN ({placeholders}) AND {col} = TRUE',
            (bundle.doctype, *roles),
        ).fetchall()
        if not rows:
            return False

        # At least one matching role rule must satisfy if_owner
        owner_ok = False
        for row in rows:
            if_owner = row["if_owner"] if isinstance(row, dict) else row[1]
            if not if_owner:
                owner_ok = True
                break
            doc_owner = self._doc_value(document, "owner")
            if document is None or doc_owner == context.principal:
                owner_ok = True
                break
        if not owner_ok:
            return False

        return self._passes_user_permissions(context.principal, bundle, document)

    def owner_filter(
        self,
        context: DocumentContext,
        action: str,
        bundle: CompiledMetaBundle,
    ) -> str | None:
        """Return principal if all matching role rules require ``if_owner=True``."""
        if self._trusted(context):
            return None
        col = _ACTION_TO_PERM_COL.get(action.lower())
        if not col:
            return None
        roles = self.user_roles(context.principal)
        if not roles:
            return None
        placeholders = ", ".join("%s" for _ in roles)
        rows = self._conn.execute(
            f'SELECT if_owner FROM "__DocPerm" '
            f'WHERE parent_doctype = %s AND role IN ({placeholders}) AND {col} = TRUE',
            (bundle.doctype, *roles),
        ).fetchall()
        if not rows:
            return None
        if all(bool(r["if_owner"] if isinstance(r, dict) else r[0]) for r in rows):
            return context.principal
        return None

    def _allowed_perm_levels(
        self,
        context: DocumentContext,
        action: str,
        bundle: CompiledMetaBundle,
    ) -> set[str]:
        """Return lowercase ``__DocPerm.permission_level`` values granted to user."""
        col = _ACTION_TO_PERM_COL.get(action.lower())
        if not col:
            return set()
        roles = self.user_roles(context.principal)
        if not roles:
            return set()
        placeholders = ", ".join("%s" for _ in roles)
        rows = self._conn.execute(
            f'SELECT permission_level FROM "__DocPerm" '
            f'WHERE parent_doctype = %s AND role IN ({placeholders}) AND {col} = TRUE',
            (bundle.doctype, *roles),
        ).fetchall()
        levels: set[str] = set()
        for row in rows:
            raw = row["permission_level"] if isinstance(row, dict) else row[0]
            if raw is not None:
                levels.add(str(raw).strip().lower())
        return levels

    def _filter_fields_by_perm_level(
        self,
        context: DocumentContext,
        action: str,
        bundle: CompiledMetaBundle,
        fieldnames: tuple[str, ...],
    ) -> tuple[str, ...]:
        """Exclude fields with restricted ``permission_level`` unless explicitly granted."""
        allowed = self._allowed_perm_levels(context, action, bundle)
        base_levels = {"", "0", "read"}
        result: list[str] = []
        for name in fieldnames:
            field = bundle.field_map.get(name)
            level = str(getattr(field, "permission_level", "") or "").strip().lower() if field else ""
            if level in base_levels or level in allowed:
                result.append(name)
        return tuple(result)

    def readable_fields(self, context: DocumentContext, bundle: CompiledMetaBundle) -> tuple[str, ...]:
        if self._trusted(context):
            return bundle.readable_fields
        if not self.authorize(context, "read", bundle):
            return ()
        return self._filter_fields_by_perm_level(context, "read", bundle, bundle.readable_fields)

    def writable_fields(self, context: DocumentContext, bundle: CompiledMetaBundle) -> tuple[str, ...]:
        if self._trusted(context):
            return bundle.writable_fields
        if not self.authorize(context, "write", bundle):
            return ()
        return self._filter_fields_by_perm_level(context, "write", bundle, bundle.writable_fields)
