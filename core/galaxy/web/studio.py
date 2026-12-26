"""Universal DocType Builder and durable draft endpoints."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from starlette.requests import Request
from starlette.responses import JSONResponse

from galaxy.database import connect_site
from galaxy.db import default_registry
from galaxy.document import DocumentNotFoundError, DocumentPermissionError
from galaxy.migration import MigrationService
from galaxy.model.compiler import CHILD_SYSTEM_FIELD_DEFS, COMMON_SYSTEM_FIELD_DEFS
from galaxy.model.meta_authoring_service import (
    MetadataActivationError,
    MetadataAuthoringError,
    MetadataAuthoringService,
    MetadataDraftConflictError,
)
from galaxy.model.meta_service import MetaService
from galaxy.web.auth import get_session_user
from galaxy.web.console import _guard_admin
from galaxy.web.deskdata import DeskData
from galaxy.web.resource_api import (
    _body,
    _csrf_token,
    _error,
    _guard,
    _request_id,
    _success,
)
from galaxy.web.templating import render


def doctype_layout_preview_page(request: Request):
    """Standalone static design reference of Frappe's DocType form layout."""
    conn = connect_site(request.app.state.cfg)
    try:
        data = DeskData(
            conn,
            identity=request.app.state.cfg.identity,
            principal=get_session_user(request) or "",
        )
        data.doctype_bundle("DocType")  # auth + metadata sanity check
    except (KeyError, DocumentNotFoundError, DocumentPermissionError):
        return render(
            "desk/not_found.html",
            {"message": "DocType metadata not available"},
            status_code=404,
        )
    finally:
        conn.close()
    html = Path(__file__).resolve().parent.parent / "web" / "templates" / "studio" / "doctype_layout_preview.html"
    from starlette.responses import HTMLResponse
    return HTMLResponse(html.read_text(encoding="utf-8"))

# Frappe-style authoring grouping (reference 12-UI:88). Presentation-only:
# it maps the canonical DocType schema fields onto Frappe's real 10-tab layout
# (Form, Permissions, Naming, Settings, Fields, Actions, Links, States, Web View,
# Connections).  Tabs with no Galaxy equivalent field show useful read-only
# content (e.g. Form = compiled layout preview, Connections = link summary).
BUILDER_TABS: list[dict] = [
    {
        "key": "form",
        "label": "Form",
        "preview": True,
        "sections": [],
    },
    {
        "key": "permissions",
        "label": "Permissions",
        "sections": [
            {
                "key": "api",
                "label": "API Exposure",
                "fields": [
                    "api_exposure", "portal_exposure",
                    "allow_guest_read", "allow_guest_create",
                ],
            },
        ],
        "grids": ["permissions"],
    },
    {
        "key": "naming",
        "label": "Naming",
        "sections": [
            {
                "key": "naming",
                "label": "Naming",
                "fields": [
                    "identity_strategy", "business_name_strategy",
                    "business_name_pattern", "business_name_mutable",
                    "title_field", "image_field",
                ],
            },
        ],
    },
    {
        "key": "settings",
        "label": "Settings",
        "sections": [
            {
                "key": "identity",
                "label": "Identity",
                "fields": [
                    "name", "label", "application", "module", "namespace",
                    "kind", "semantic_type", "title_field",
                ],
            },
            {
                "key": "appearance",
                "label": "Appearance",
                "fields": ["icon", "color_token"],
            },
            {
                "key": "behavior",
                "label": "Behavior",
                "fields": [
                    "quick_entry", "allow_import", "allow_export",
                    "track_changes", "audit_mode", "revision_mode",
                ],
            },
            {
                "key": "sorting",
                "label": "Sorting & Views",
                "fields": [
                    "default_sort_field", "default_sort_order",
                    "search_fields", "default_view",
                ],
            },
        ],
    },
    {
        "key": "fields",
        "label": "Fields",
        "cards": "fields",
    },
    {
        "key": "actions",
        "label": "Actions",
        "grids": ["actions"],
    },
    {
        "key": "links",
        "label": "Links",
        "grids": ["links"],
    },
    {
        "key": "states",
        "label": "States",
        "grids": ["states"],
    },
    {
        "key": "web_view",
        "label": "Views",
        "sections": [],
        "grids": ["views"],
    },
    {
        "key": "connections",
        "label": "Storage & Schema",
        "sections": [
            {
                "key": "storage",
                "label": "Storage",
                "fields": [
                    "storage_mode", "table_name", "storage_connector",
                    "is_child", "is_single", "is_tree",
                ],
            },
            {
                "key": "versions",
                "label": "Versions",
                "fields": ["schema_version", "metadata_version"],
            },
            {
                "key": "lifecycle",
                "label": "Lifecycle",
                "fields": [
                    "lifecycle_mode", "is_submittable", "allow_amend",
                    "posting_policy", "cancellation_policy",
                    "deletion_policy", "retention_policy",
                ],
            },
        ],
        "grids": ["indexes", "constraints"],
    },
]

BUILDER_GRID_FIELDS = {
    fieldname for tab in BUILDER_TABS for fieldname in tab.get("grids", ())
}


def _builder_data(request: Request, definition: str) -> dict:
    conn = connect_site(request.app.state.cfg)
    try:
        data = DeskData(
            conn,
            identity=request.app.state.cfg.identity,
            principal=get_session_user(request) or "",
        )
        schema_bundle = data.doctype_bundle("DocType")
        definition_doc = data.record(schema_bundle, definition)
        child_bundles = data.child_bundles(schema_bundle)
        schema = deepcopy(data.bundle_dict(schema_bundle))
        children = {
            fieldname: deepcopy(data.bundle_dict(child))
            for fieldname, child in child_bundles.items()
        }

        # A disabled fieldset is the authority boundary in this first slice.
        # Clear presentation locks so immutable properties still use their
        # normal input widgets and can be inspected consistently.
        for field in schema["fields"] + schema["standard_fields"]:
            field["read_only"] = False
            field["immutable"] = False
        for child in children.values():
            for field in child["fields"] + child["standard_fields"]:
                field["read_only"] = False
                field["immutable"] = False

        version = conn.execute(
            'SELECT source_app, source_app_version, metadata_version, '
            'metadata_hash FROM "__Metadata Version" WHERE doctype = %s',
            (definition,),
        ).fetchone()
        source_app = version["source_app"] if version else None
        authority = {
            "mode": "draft",
            "source_owned": bool(source_app),
            "source_app": source_app,
            "can_save_draft": True,
            "can_preview": True,
            "can_apply": not bool(source_app),
            "reason": (
                "Draft and preview are available. Source-owned metadata can only "
                "be activated through an approved application upgrade."
                if source_app else
                "Site-owned DocType: additive Class A column changes can be previewed and activated directly, or safely deleted with confirmation."
            ),
        }
        return {
            "schema": schema,
            "definition": data.jsonable(definition_doc),
            "child_bundles": children,
            "authority": authority,
            "version": data.jsonable(dict(version)) if version else {},
        }
    finally:
        conn.close()


def _new_builder_data(request: Request) -> dict:
    conn = connect_site(request.app.state.cfg)
    try:
        data = DeskData(
            conn,
            identity=request.app.state.cfg.identity,
            principal=get_session_user(request) or "",
        )
        schema_bundle = data.doctype_bundle("DocType")
        child_bundles = data.child_bundles(schema_bundle)
        schema = deepcopy(data.bundle_dict(schema_bundle))
        children = {
            fieldname: deepcopy(data.bundle_dict(child))
            for fieldname, child in child_bundles.items()
        }
        for field in schema["fields"] + schema["standard_fields"]:
            field["read_only"] = False
            field["immutable"] = False
        for child in children.values():
            for field in child["fields"] + child["standard_fields"]:
                field["read_only"] = False
                field["immutable"] = False
        definition = {
            "name": "",
            "label": "",
            "application": "Galaxy Core",
            "module": "Core",
            "kind": "master",
            "storage_mode": "table",
            "table_name": "",
            "schema_version": 1,
            "metadata_version": 1,
            "identity_strategy": "uuid",
            "business_name_strategy": "manual",
            "default_sort_order": "asc",
            "lifecycle_mode": "simple",
            "deletion_policy": "restrict",
            "api_exposure": "private",
            "portal_exposure": "private",
            "fields": [],
            **{collection: [] for collection in (
                "permissions", "actions", "links", "states", "views",
                "indexes", "constraints",
            )},
        }
        authority = {
            "mode": "draft",
            "source_owned": False,
            "source_app": None,
            "can_save_draft": True,
            "can_preview": True,
            "can_apply": True,
            "reason": (
                "Create a site-owned definition as an immutable draft. "
                "Activation is available only for a current additive Class A preview."
            ),
        }
        return {
            "schema": schema,
            "definition": definition,
            "child_bundles": children,
            "authority": authority,
            "version": {"metadata_hash": ""},
            "is_new_definition": True,
            "draft_id": "",
            "system_fields": list(COMMON_SYSTEM_FIELD_DEFS.values()),
        }
    finally:
        conn.close()


def doctype_builder_page(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    definition = request.path_params["definition"]
    try:
        context = _builder_data(request, definition)
    except (KeyError, DocumentNotFoundError, DocumentPermissionError):
        return render(
            "desk/not_found.html",
            {"message": f"DocType definition {definition!r} not found"},
            status_code=404,
        )
    return render("studio/doctype_builder.html", {
        "user": get_session_user(request),
        "csrf_token": _csrf_token(request),
        "builder_tabs": BUILDER_TABS,
        "builder_asset_version": (
            Path(__file__).resolve().parent.parent
            / "static" / "doctype-builder.js"
        ).stat().st_mtime_ns,
        **context,
    })


def new_doctype_builder_page(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    conn = connect_site(request.app.state.cfg)
    try:
        applications = [dict(row) for row in conn.execute(
            'SELECT name, label FROM "__Application" WHERE enabled = TRUE ORDER BY label'
        ).fetchall()]
        modules = [dict(row) for row in conn.execute(
            'SELECT name, label, application FROM "__Module Def" '
            'WHERE enabled = TRUE ORDER BY label'
        ).fetchall()]
    finally:
        conn.close()
    return render("studio/doctype_quick_entry.html", {
        "user": get_session_user(request),
        "csrf_token": _csrf_token(request),
        "applications": applications,
        "modules": modules,
    })


def doctype_draft_builder_page(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    conn, service = _authoring_service(request)
    try:
        draft = service.get_draft(request.path_params["draft_id"])
    except MetadataAuthoringError:
        return render(
            "desk/not_found.html", {"message": "DocType draft not found"},
            status_code=404,
        )
    finally:
        conn.close()
    if not draft["base_metadata_hash"].startswith("absent:"):
        return render(
            "desk/not_found.html", {"message": "New DocType draft not found"},
            status_code=404,
        )
    context = _new_builder_data(request)
    context.update({
        "definition": draft["definition"],
        "draft_id": draft["id"],
        "system_fields": list(COMMON_SYSTEM_FIELD_DEFS.values()) + (
            list(CHILD_SYSTEM_FIELD_DEFS.values())
            if draft["definition"].get("is_child") else []
        ),
    })
    return render("studio/doctype_builder.html", {
        "user": get_session_user(request),
        "csrf_token": _csrf_token(request),
        "builder_tabs": BUILDER_TABS,
        "builder_asset_version": (
            Path(__file__).resolve().parent.parent
            / "static" / "doctype-builder.js"
        ).stat().st_mtime_ns,
        **context,
    })


def doctype_builder_json(request: Request):
    denied = _guard_admin(request, redirect=False)
    if denied:
        return denied
    definition = request.path_params["definition"]
    try:
        return JSONResponse({"success": True, "data": _builder_data(
            request, definition
        )})
    except (KeyError, DocumentNotFoundError, DocumentPermissionError):
        return JSONResponse({"success": False, "error": {
            "code": "NOT_FOUND",
            "message": f"DocType definition {definition!r} not found",
        }}, status_code=404)


def _authoring_service(request: Request):
    conn = connect_site(request.app.state.cfg)
    meta = MetaService(conn, request.app.state.cfg.identity)
    migration = MigrationService(
        meta,
        default_registry().create_engine(request.app.state.cfg),
        request.app.state.cfg.identity,
    )
    return conn, MetadataAuthoringService(
        conn, request.app.state.cfg.identity, migration
    )


async def save_doctype_draft(request: Request):
    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
        definition = body.get("definition")
        expected = body.get("expected_metadata_hash")
        if not isinstance(definition, dict) or not isinstance(expected, str):
            raise MetadataAuthoringError(
                "definition and expected_metadata_hash are required"
            )
        conn, service = _authoring_service(request)
        try:
            draft = service.save_draft(
                request.path_params["definition"], definition,
                expected_metadata_hash=expected, principal=principal,
                request_id=_request_id(request),
            )
            return _success(request, draft, status_code=201)
        finally:
            conn.close()
    except MetadataDraftConflictError as exc:
        return _error(request, 409, "METADATA_CONFLICT", str(exc))
    except (MetadataAuthoringError, ValueError) as exc:
        return _error(request, 400, "INVALID_METADATA", str(exc))


async def save_new_doctype_draft(request: Request):
    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
        definition = body.get("definition")
        if not isinstance(definition, dict):
            raise MetadataAuthoringError("definition is required")
        conn, service = _authoring_service(request)
        try:
            draft = service.save_new_draft(
                definition,
                principal=principal,
                request_id=_request_id(request),
            )
            return _success(request, draft, status_code=201)
        finally:
            conn.close()
    except MetadataDraftConflictError as exc:
        return _error(request, 409, "METADATA_CONFLICT", str(exc))
    except (MetadataAuthoringError, ValueError) as exc:
        return _error(request, 400, "INVALID_METADATA", str(exc))


def list_doctype_drafts(request: Request):
    denied = _guard_admin(request, redirect=False)
    if denied:
        return denied
    conn, service = _authoring_service(request)
    try:
        return _success(request, service.list_drafts())
    finally:
        conn.close()


async def delete_doctype_draft(request: Request):
    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        conn, service = _authoring_service(request)
        try:
            draft = service.reject_draft(
                request.path_params["draft_id"], principal=principal,
                request_id=_request_id(request),
            )
            return _success(request, draft)
        finally:
            conn.close()
    except (MetadataAuthoringError, ValueError) as exc:
        return _error(request, 400, "DRAFT_DELETE_BLOCKED", str(exc))


async def preview_doctype_draft(request: Request):
    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
        draft_id = body.get("draft_id")
        if not isinstance(draft_id, str):
            raise MetadataAuthoringError("draft_id is required")
        conn, service = _authoring_service(request)
        try:
            preview = service.preview(
                draft_id, principal=principal,
                request_id=_request_id(request),
            )
            return _success(request, preview)
        finally:
            conn.close()
    except MetadataDraftConflictError as exc:
        return _error(request, 409, "METADATA_CONFLICT", str(exc))
    except (MetadataAuthoringError, ValueError) as exc:
        return _error(request, 400, "INVALID_METADATA", str(exc))


async def activate_doctype_draft(request: Request):
    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
        draft_id = body.get("draft_id")
        plan_hash = body.get("plan_hash")
        if not isinstance(draft_id, str) or not isinstance(plan_hash, str):
            raise MetadataAuthoringError("draft_id and plan_hash are required")
        conn, service = _authoring_service(request)
        try:
            result = service.activate_existing(
                draft_id,
                expected_plan_hash=plan_hash,
                principal=principal,
                request_id=_request_id(request),
            )
            return _success(request, result)
        finally:
            conn.close()
    except MetadataDraftConflictError as exc:
        return _error(request, 409, "METADATA_CONFLICT", str(exc))
    except (MetadataActivationError, MetadataAuthoringError, ValueError) as exc:
        return _error(request, 400, "ACTIVATION_BLOCKED", str(exc))


async def delete_site_doctype(request: Request):
    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
        confirm_name = str(body.get("confirm_name") or "")
        conn, service = _authoring_service(request)
        try:
            result = service.delete_site_doctype(
                request.path_params["definition"],
                confirm_name=confirm_name,
                principal=principal,
                request_id=_request_id(request),
            )
            return _success(request, result)
        finally:
            conn.close()
    except (MetadataAuthoringError, ValueError) as exc:
        return _error(request, 400, "DELETE_BLOCKED", str(exc))


# === Permission Matrix (Studio Access Governance) ============================

PERM_BOOL_FLAGS = (
    "read", "write", "create", "delete",
    "submit", "cancel", "amend",
    "export", "import", "share", "print", "if_owner",
)


def _fetch_permission_matrix(conn) -> dict:
    doctypes = [
        row["name"] for row in conn.execute(
            'SELECT name FROM "__DocType" ORDER BY name'
        ).fetchall()
    ]
    cols = ", ".join(
        f'"{c}"' if c in ("read", "write", "create", "delete", "import") else c
        for c in PERM_BOOL_FLAGS
    )
    rows = conn.execute(
        f'SELECT id::text AS id, parent_doctype, role, permission_level, '
        f'{cols}, condition '
        f'FROM "__DocPerm" ORDER BY parent_doctype, role, permission_level, idx'
    ).fetchall()
    rules = [dict(r) for r in rows]
    roles = sorted({r["role"] for r in rules})
    return {"doctypes": doctypes, "roles": roles, "rules": rules}


def permission_matrix_page(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    js_path = (
        Path(__file__).resolve().parent.parent / "static" / "permission-matrix.js"
    )
    return render("studio/permission_matrix.html", {
        "user": get_session_user(request),
        "csrf_token": _csrf_token(request),
        "asset_version": js_path.stat().st_mtime_ns if js_path.exists() else 1,
    })


def permission_matrix_json(request: Request):
    denied = _guard_admin(request, redirect=False)
    if denied:
        return denied
    conn = connect_site(request.app.state.cfg)
    try:
        return _success(request, _fetch_permission_matrix(conn))
    finally:
        conn.close()


async def mutate_permission_matrix(request: Request):
    import uuid

    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
    except ValueError as exc:
        return _error(request, 400, "INVALID_REQUEST", str(exc))

    action = body.get("action")
    conn = connect_site(request.app.state.cfg)
    try:
        cols_sel = ", ".join(
            f'"{c}"' if c in ("read", "write", "create", "delete", "import") else c
            for c in PERM_BOOL_FLAGS
        )
        if action == "create":
            doctype = str(body.get("doctype") or "").strip()
            role = str(body.get("role") or "").strip()
            level = str(body.get("permission_level") or "read").strip() or "read"
            if not doctype or not role:
                return _error(request, 400, "INVALID_INPUT", "doctype and role are required.")
            dt_row = conn.execute(
                'SELECT id FROM "__DocType" WHERE name = %s', (doctype,)
            ).fetchone()
            if not dt_row:
                return _error(request, 404, "NOT_FOUND", f"DocType {doctype!r} not found.")
            existing = conn.execute(
                'SELECT id::text AS id FROM "__DocPerm" '
                'WHERE parent_doctype = %s AND role = %s AND permission_level = %s',
                (doctype, role, level),
            ).fetchone()
            if existing:
                return _error(request, 409, "CONFLICT", "Rule already exists for this DocType, role, and level.")
            rule_id = str(uuid.uuid4())
            rule_name = f"perm-{rule_id[:12]}"
            conn.execute(
                'INSERT INTO "__DocPerm" '
                '(id, name, parent_id, parent_doctype, parent_field, idx, role, permission_level, "read", owner) '
                'VALUES (%s, %s, %s, %s, %s, '
                '(SELECT COALESCE(MAX(idx), -1) + 1 FROM "__DocPerm" WHERE parent_doctype = %s), '
                '%s, %s, TRUE, %s)',
                (rule_id, rule_name, dt_row["id"], doctype, "permissions", doctype, role, level, principal),
            )
            conn.commit()
            row = conn.execute(
                f'SELECT id::text AS id, parent_doctype, role, permission_level, {cols_sel}, condition '
                f'FROM "__DocPerm" WHERE id = %s',
                (rule_id,),
            ).fetchone()
            return _success(request, dict(row), status_code=201)

        if action == "update":
            rule_id = str(body.get("id") or "").strip()
            flags = body.get("flags")
            if not rule_id or not isinstance(flags, dict) or not flags:
                return _error(request, 400, "INVALID_INPUT", "id and flags are required.")
            updates = []
            params = []
            for key, val in flags.items():
                if key not in PERM_BOOL_FLAGS:
                    return _error(request, 400, "INVALID_FLAG", f"Unknown flag: {key!r}")
                col = f'"{key}"' if key in ("read", "write", "create", "delete", "import") else key
                updates.append(f"{col} = %s")
                params.append(bool(val))
            updates.append("modified_at = now()")
            params.append(rule_id)
            cur = conn.execute(
                f'UPDATE "__DocPerm" SET {", ".join(updates)} WHERE id = %s RETURNING id',
                tuple(params),
            ).fetchone()
            if not cur:
                return _error(request, 404, "NOT_FOUND", "Permission rule not found.")
            conn.commit()
            row = conn.execute(
                f'SELECT id::text AS id, parent_doctype, role, permission_level, {cols_sel}, condition '
                f'FROM "__DocPerm" WHERE id = %s',
                (rule_id,),
            ).fetchone()
            return _success(request, dict(row))

        if action == "delete":
            rule_id = str(body.get("id") or "").strip()
            if not rule_id:
                return _error(request, 400, "INVALID_INPUT", "id is required.")
            cur = conn.execute(
                'DELETE FROM "__DocPerm" WHERE id = %s RETURNING id', (rule_id,)
            ).fetchone()
            if not cur:
                return _error(request, 404, "NOT_FOUND", "Permission rule not found.")
            conn.commit()
            return _success(request, {"deleted": rule_id})

        return _error(request, 400, "INVALID_ACTION", f"Unsupported action: {action!r}")
    finally:
        conn.close()




async def mutate_ops_console(request: Request):
    from galaxy.core.runtime_services import (
        AuditService,
        EventOutboxService,
        JobQueueService,
        SessionService,
    )

    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
    except ValueError as exc:
        return _error(request, 400, "INVALID_REQUEST", str(exc))

    action = body.get("action")
    conn = connect_site(request.app.state.cfg)
    site_key = request.app.state.cfg.identity.site_key
    try:
        if action == "verify_chain":
            return _success(request, AuditService(conn, site_key=site_key).verify_chain())

        if action == "revoke_session":
            sid = str(body.get("id") or "").strip()
            ok = SessionService(conn).revoke(sid)
            if not ok:
                return _error(request, 404, "NOT_FOUND", "Active session not found.")
            AuditService(conn, site_key=site_key).append(
                actor=principal, action="session.revoke", docname=sid,
            )
            return _success(request, {"revoked": sid})

        if action == "append_audit":
            entry = AuditService(conn, site_key=site_key).append(
                actor=principal,
                action=str(body.get("audit_action") or "manual.note"),
                doctype=body.get("doctype"),
                docname=body.get("docname"),
                payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
            )
            return _success(request, entry, status_code=201)

        if action == "publish_event":
            ev = EventOutboxService(conn).publish(
                event_type=str(body.get("event_type") or "system.ping"),
                actor=principal,
                aggregate_doctype=body.get("aggregate_doctype"),
                aggregate_id=body.get("aggregate_id"),
                payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
                commit=True,
            )
            return _success(request, ev, status_code=201)

        if action == "enqueue_job":
            job = JobQueueService(conn).enqueue(
                job_type=str(body.get("job_type") or "system.noop"),
                actor=principal,
                payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
                idempotency_key=body.get("idempotency_key"),
            )
            return _success(request, job, status_code=201)

        return _error(request, 400, "INVALID_ACTION", f"Unsupported action: {action!r}")
    finally:
        conn.close()



# === Visual Workflow Designer (__DocState) ===================================

WORKFLOW_COLORS = frozenset({"slate", "indigo", "amber", "emerald", "rose", "cyan"})


def workflow_designer_page(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    js_path = (
        Path(__file__).resolve().parent.parent / "static" / "workflow-designer.js"
    )
    return render("studio/workflow_designer.html", {
        "user": get_session_user(request),
        "csrf_token": _csrf_token(request),
        "asset_version": js_path.stat().st_mtime_ns if js_path.exists() else 1,
    })


def workflow_designer_json(request: Request):
    denied = _guard_admin(request, redirect=False)
    if denied:
        return denied
    conn = connect_site(request.app.state.cfg)
    try:
        doctypes = [
            row["name"] for row in conn.execute(
                'SELECT name FROM "__DocType" ORDER BY name'
            ).fetchall()
        ]
        rows = conn.execute(
            'SELECT id::text AS id, parent_doctype, state, label, '
            'target_docstatus, color, is_initial, is_terminal, idx '
            'FROM "__DocState" ORDER BY parent_doctype, idx, state'
        ).fetchall()
        return _success(request, {"doctypes": doctypes, "states": [dict(r) for r in rows]})
    finally:
        conn.close()


async def mutate_workflow_designer(request: Request):
    import uuid

    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
    except ValueError as exc:
        return _error(request, 400, "INVALID_REQUEST", str(exc))

    action = body.get("action")
    conn = connect_site(request.app.state.cfg)
    try:
        if action == "create":
            doctype = str(body.get("doctype") or "").strip()
            state = str(body.get("state") or "").strip()
            label = str(body.get("label") or state).strip()
            color = str(body.get("color") or "slate").strip()
            if color not in WORKFLOW_COLORS:
                color = "slate"
            target_ds = int(body.get("target_docstatus") or 0)
            if target_ds not in (0, 1, 2):
                return _error(request, 400, "INVALID_INPUT", "target_docstatus must be 0, 1, or 2.")
            if not doctype or not state:
                return _error(request, 400, "INVALID_INPUT", "doctype and state are required.")
            dt_row = conn.execute(
                'SELECT id FROM "__DocType" WHERE name = %s', (doctype,)
            ).fetchone()
            if not dt_row:
                return _error(request, 404, "NOT_FOUND", f"DocType {doctype!r} not found.")
            state_id = str(uuid.uuid4())
            state_name = f"wf-{state_id[:12]}"
            conn.execute(
                'INSERT INTO "__DocState" '
                '(id, name, parent_id, parent_doctype, parent_field, idx, '
                'state, label, target_docstatus, color, is_initial, is_terminal, owner) '
                'VALUES (%s, %s, %s, %s, %s, '
                '(SELECT COALESCE(MAX(idx), -1) + 1 FROM "__DocState" WHERE parent_doctype = %s), '
                '%s, %s, %s, %s, %s, %s, %s)',
                (
                    state_id, state_name, dt_row["id"], doctype, "states", doctype,
                    state, label, target_ds, color,
                    bool(body.get("is_initial")), bool(body.get("is_terminal")),
                    principal,
                ),
            )
            conn.commit()
            row = conn.execute(
                'SELECT id::text AS id, parent_doctype, state, label, '
                'target_docstatus, color, is_initial, is_terminal, idx '
                'FROM "__DocState" WHERE id = %s',
                (state_id,),
            ).fetchone()
            return _success(request, dict(row), status_code=201)

        if action == "update":
            state_id = str(body.get("id") or "").strip()
            state = str(body.get("state") or "").strip()
            label = str(body.get("label") or state).strip()
            color = str(body.get("color") or "slate").strip()
            if color not in WORKFLOW_COLORS:
                color = "slate"
            target_ds = int(body.get("target_docstatus") or 0)
            if target_ds not in (0, 1, 2):
                return _error(request, 400, "INVALID_INPUT", "target_docstatus must be 0, 1, or 2.")
            if not state_id or not state:
                return _error(request, 400, "INVALID_INPUT", "id and state are required.")
            cur = conn.execute(
                'UPDATE "__DocState" SET state = %s, label = %s, color = %s, '
                'target_docstatus = %s, is_initial = %s, is_terminal = %s, modified_at = now() '
                'WHERE id = %s RETURNING id',
                (
                    state, label, color, target_ds,
                    bool(body.get("is_initial")), bool(body.get("is_terminal")),
                    state_id,
                ),
            ).fetchone()
            if not cur:
                return _error(request, 404, "NOT_FOUND", "Workflow state not found.")
            conn.commit()
            row = conn.execute(
                'SELECT id::text AS id, parent_doctype, state, label, '
                'target_docstatus, color, is_initial, is_terminal, idx '
                'FROM "__DocState" WHERE id = %s',
                (state_id,),
            ).fetchone()
            return _success(request, dict(row))

        if action == "delete":
            state_id = str(body.get("id") or "").strip()
            if not state_id:
                return _error(request, 400, "INVALID_INPUT", "id is required.")
            cur = conn.execute(
                'DELETE FROM "__DocState" WHERE id = %s RETURNING id', (state_id,)
            ).fetchone()
            if not cur:
                return _error(request, 404, "NOT_FOUND", "Workflow state not found.")
            conn.commit()
            return _success(request, {"deleted": state_id})

        return _error(request, 400, "INVALID_ACTION", f"Unsupported action: {action!r}")
    finally:
        conn.close()




async def mutate_ops_console(request: Request):
    from galaxy.core.runtime_services import (
        AuditService,
        EventOutboxService,
        JobQueueService,
        SessionService,
    )

    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
    except ValueError as exc:
        return _error(request, 400, "INVALID_REQUEST", str(exc))

    action = body.get("action")
    conn = connect_site(request.app.state.cfg)
    site_key = request.app.state.cfg.identity.site_key
    try:
        if action == "verify_chain":
            return _success(request, AuditService(conn, site_key=site_key).verify_chain())

        if action == "revoke_session":
            sid = str(body.get("id") or "").strip()
            ok = SessionService(conn).revoke(sid)
            if not ok:
                return _error(request, 404, "NOT_FOUND", "Active session not found.")
            AuditService(conn, site_key=site_key).append(
                actor=principal, action="session.revoke", docname=sid,
            )
            return _success(request, {"revoked": sid})

        if action == "append_audit":
            entry = AuditService(conn, site_key=site_key).append(
                actor=principal,
                action=str(body.get("audit_action") or "manual.note"),
                doctype=body.get("doctype"),
                docname=body.get("docname"),
                payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
            )
            return _success(request, entry, status_code=201)

        if action == "publish_event":
            ev = EventOutboxService(conn).publish(
                event_type=str(body.get("event_type") or "system.ping"),
                actor=principal,
                aggregate_doctype=body.get("aggregate_doctype"),
                aggregate_id=body.get("aggregate_id"),
                payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
                commit=True,
            )
            return _success(request, ev, status_code=201)

        if action == "enqueue_job":
            job = JobQueueService(conn).enqueue(
                job_type=str(body.get("job_type") or "system.noop"),
                actor=principal,
                payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
                idempotency_key=body.get("idempotency_key"),
            )
            return _success(request, job, status_code=201)

        return _error(request, 400, "INVALID_ACTION", f"Unsupported action: {action!r}")
    finally:
        conn.close()



# === Core Access Console: Users, Roles & User Permissions (Kernel v10) =======

def user_permissions_page(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    js_path = (
        Path(__file__).resolve().parent.parent / "static" / "user-permissions.js"
    )
    return render("studio/user_permissions.html", {
        "user": get_session_user(request),
        "csrf_token": _csrf_token(request),
        "asset_version": js_path.stat().st_mtime_ns if js_path.exists() else 1,
    })


def user_permissions_json(request: Request):
    denied = _guard_admin(request, redirect=False)
    if denied:
        return denied
    conn = connect_site(request.app.state.cfg)
    try:
        users = [
            dict(r) for r in conn.execute(
                'SELECT name, full_name, email, enabled, is_administrator '
                'FROM "__User" ORDER BY name'
            ).fetchall()
        ]
        roles = [
            dict(r) for r in conn.execute(
                'SELECT name, description, is_builtin, desk_access, enabled '
                'FROM "__Role" ORDER BY is_builtin DESC, name'
            ).fetchall()
        ]
        user_roles = [
            dict(r) for r in conn.execute(
                'SELECT user_name, role_name FROM "__User Role" ORDER BY user_name, role_name'
            ).fetchall()
        ]
        user_perms = [
            dict(r) for r in conn.execute(
                'SELECT id::text AS id, user_name, allow_doctype, for_value, '
                'applicable_for, apply_to_all_doctypes, is_default, enabled '
                'FROM "__User Permission" ORDER BY user_name, allow_doctype, for_value'
            ).fetchall()
        ]
        doctypes = [
            r["name"] for r in conn.execute(
                'SELECT name FROM "__DocType" ORDER BY name'
            ).fetchall()
        ]
        return _success(request, {
            "users": users,
            "roles": roles,
            "user_roles": user_roles,
            "user_permissions": user_perms,
            "doctypes": doctypes,
        })
    finally:
        conn.close()


async def mutate_user_permissions(request: Request):
    import uuid
    import bcrypt

    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
    except ValueError as exc:
        return _error(request, 400, "INVALID_REQUEST", str(exc))

    action = body.get("action")
    conn = connect_site(request.app.state.cfg)
    try:
        if action == "create_user":
            name = str(body.get("name") or "").strip()
            password = str(body.get("password") or "")
            if not name or len(password) < 8:
                return _error(request, 400, "INVALID_INPUT", "Username and password (min 8 chars) are required.")
            pw_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            uid = str(uuid.uuid4())
            conn.execute(
                'INSERT INTO "__User" (id, name, full_name, email, password_hash, enabled) '
                'VALUES (%s, %s, %s, %s, %s, TRUE)',
                (uid, name, body.get("full_name") or name, body.get("email") or None, pw_hash),
            )
            conn.commit()
            return _success(request, {"name": name}, status_code=201)

        if action == "toggle_user":
            name = str(body.get("name") or "").strip()
            if name == "Administrator":
                return _error(request, 400, "PROTECTED", "Administrator cannot be disabled.")
            conn.execute(
                'UPDATE "__User" SET enabled = %s, modified_at = now() WHERE name = %s',
                (bool(body.get("enabled")), name),
            )
            conn.commit()
            return _success(request, {"name": name, "enabled": bool(body.get("enabled"))})

        if action == "create_role":
            name = str(body.get("name") or "").strip()
            if not name:
                return _error(request, 400, "INVALID_INPUT", "Role name is required.")
            conn.execute(
                'INSERT INTO "__Role" (id, name, description, is_builtin, desk_access) '
                'VALUES (%s, %s, %s, FALSE, %s)',
                (str(uuid.uuid4()), name, body.get("description") or None, bool(body.get("desk_access", True))),
            )
            conn.commit()
            return _success(request, {"name": name}, status_code=201)

        if action == "delete_role":
            name = str(body.get("name") or "").strip()
            row = conn.execute(
                'SELECT is_builtin FROM "__Role" WHERE name = %s', (name,)
            ).fetchone()
            if not row:
                return _error(request, 404, "NOT_FOUND", "Role not found.")
            if row["is_builtin"]:
                return _error(request, 400, "PROTECTED", "Built-in roles cannot be deleted.")
            conn.execute('DELETE FROM "__Role" WHERE name = %s', (name,))
            conn.commit()
            return _success(request, {"deleted": name})

        if action == "assign_role":
            user_name = str(body.get("user_name") or "").strip()
            role_name = str(body.get("role_name") or "").strip()
            if not user_name or not role_name:
                return _error(request, 400, "INVALID_INPUT", "user_name and role_name are required.")
            conn.execute(
                'INSERT INTO "__User Role" (id, user_name, role_name) VALUES (%s, %s, %s) '
                'ON CONFLICT (user_name, role_name) DO NOTHING',
                (str(uuid.uuid4()), user_name, role_name),
            )
            conn.commit()
            return _success(request, {"user_name": user_name, "role_name": role_name}, status_code=201)

        if action == "unassign_role":
            user_name = str(body.get("user_name") or "").strip()
            role_name = str(body.get("role_name") or "").strip()
            conn.execute(
                'DELETE FROM "__User Role" WHERE user_name = %s AND role_name = %s',
                (user_name, role_name),
            )
            conn.commit()
            return _success(request, {"user_name": user_name, "role_name": role_name})

        if action == "create_user_permission":
            user_name = str(body.get("user_name") or "").strip()
            allow_dt = str(body.get("allow_doctype") or "").strip()
            for_val = str(body.get("for_value") or "").strip()
            app_for = (body.get("applicable_for") or None)
            apply_all = bool(body.get("apply_to_all_doctypes", not app_for))
            if not user_name or not allow_dt or not for_val:
                return _error(request, 400, "INVALID_INPUT", "user_name, allow_doctype, and for_value are required.")
            pid = str(uuid.uuid4())
            conn.execute(
                'INSERT INTO "__User Permission" '
                '(id, user_name, allow_doctype, for_value, applicable_for, apply_to_all_doctypes, is_default) '
                'VALUES (%s, %s, %s, %s, %s, %s, %s)',
                (pid, user_name, allow_dt, for_val, app_for, apply_all, bool(body.get("is_default"))),
            )
            conn.commit()
            return _success(request, {"id": pid, "user_name": user_name, "allow_doctype": allow_dt, "for_value": for_val}, status_code=201)

        if action == "delete_user_permission":
            pid = str(body.get("id") or "").strip()
            conn.execute('DELETE FROM "__User Permission" WHERE id = %s', (pid,))
            conn.commit()
            return _success(request, {"deleted": pid})

        return _error(request, 400, "INVALID_ACTION", f"Unsupported action: {action!r}")
    finally:
        conn.close()



# === Kernel v11 Ops Console: Sessions, Audit Chain, Outbox, Jobs =============

def ops_console_page(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    js_path = (
        Path(__file__).resolve().parent.parent / "static" / "ops-console.js"
    )
    return render("studio/ops_console.html", {
        "user": get_session_user(request),
        "csrf_token": _csrf_token(request),
        "asset_version": js_path.stat().st_mtime_ns if js_path.exists() else 1,
    })


def ops_console_json(request: Request):
    from galaxy.core.runtime_services import (
        AuditService,
        EventOutboxService,
        JobQueueService,
        SessionService,
    )

    denied = _guard_admin(request, redirect=False)
    if denied:
        return denied
    conn = connect_site(request.app.state.cfg)
    site_key = request.app.state.cfg.identity.site_key
    try:
        return _success(request, {
            "sessions": SessionService(conn).list_active(),
            "audit": AuditService(conn, site_key=site_key).list_recent(),
            "events": EventOutboxService(conn).list_recent(),
            "jobs": JobQueueService(conn).list_recent(),
        })
    finally:
        conn.close()


async def mutate_ops_console(request: Request):
    from galaxy.core.runtime_services import (
        AuditService,
        EventOutboxService,
        JobQueueService,
        SessionService,
    )

    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
    except ValueError as exc:
        return _error(request, 400, "INVALID_REQUEST", str(exc))

    action = body.get("action")
    conn = connect_site(request.app.state.cfg)
    site_key = request.app.state.cfg.identity.site_key
    try:
        if action == "verify_chain":
            return _success(request, AuditService(conn, site_key=site_key).verify_chain())

        if action == "revoke_session":
            sid = str(body.get("id") or "").strip()
            ok = SessionService(conn).revoke(sid)
            if not ok:
                return _error(request, 404, "NOT_FOUND", "Active session not found.")
            AuditService(conn, site_key=site_key).append(
                actor=principal, action="session.revoke", docname=sid,
            )
            return _success(request, {"revoked": sid})

        if action == "append_audit":
            entry = AuditService(conn, site_key=site_key).append(
                actor=principal,
                action=str(body.get("audit_action") or "manual.note"),
                doctype=body.get("doctype"),
                docname=body.get("docname"),
                payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
            )
            return _success(request, entry, status_code=201)

        if action == "publish_event":
            ev = EventOutboxService(conn).publish(
                event_type=str(body.get("event_type") or "system.ping"),
                actor=principal,
                aggregate_doctype=body.get("aggregate_doctype"),
                aggregate_id=body.get("aggregate_id"),
                payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
                commit=True,
            )
            return _success(request, ev, status_code=201)

        if action == "enqueue_job":
            job = JobQueueService(conn).enqueue(
                job_type=str(body.get("job_type") or "system.noop"),
                actor=principal,
                payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
                idempotency_key=body.get("idempotency_key"),
            )
            return _success(request, job, status_code=201)

        return _error(request, 400, "INVALID_ACTION", f"Unsupported action: {action!r}")
    finally:
        conn.close()


# === Kernel v13: Print Format Builder ========================================

def print_format_builder_page(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    js_path = Path(__file__).resolve().parent.parent / "static" / "print-format-builder.js"
    return render("studio/print_format_builder.html", {
        "user": get_session_user(request),
        "csrf_token": _csrf_token(request),
        "asset_version": js_path.stat().st_mtime_ns if js_path.exists() else 1,
    })


def print_formats_json(request: Request):
    denied = _guard_admin(request, redirect=False)
    if denied:
        return denied
    conn = connect_site(request.app.state.cfg)
    try:
        doctypes = [r["name"] for r in conn.execute('SELECT name FROM "__DocType" ORDER BY name').fetchall()]
        formats = [
            dict(r) for r in conn.execute(
                'SELECT id::text AS id, name, doctype, page_size, orientation, is_default, '
                'header_html, footer_html, layout_json, custom_css '
                'FROM "__Print Format" ORDER BY doctype, name'
            ).fetchall()
        ]
        return _success(request, {"doctypes": doctypes, "formats": formats})
    finally:
        conn.close()


async def mutate_print_formats(request: Request):
    import uuid
    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
    except ValueError as exc:
        return _error(request, 400, "INVALID_REQUEST", str(exc))
    action = body.get("action")
    conn = connect_site(request.app.state.cfg)
    try:
        if action == "create":
            name = str(body.get("name") or "").strip()
            doctype = str(body.get("doctype") or "").strip()
            if not name or not doctype:
                return _error(request, 400, "INVALID_INPUT", "name and doctype are required.")
            fid = str(uuid.uuid4())
            conn.execute(
                'INSERT INTO "__Print Format" '
                '(id, name, doctype, page_size, orientation, is_default, header_html, footer_html, layout_json, owner) '
                'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
                (
                    fid, name, doctype,
                    str(body.get("page_size") or "A4"),
                    str(body.get("orientation") or "portrait"),
                    bool(body.get("is_default")),
                    str(body.get("header_html") or ""),
                    str(body.get("footer_html") or ""),
                    str(body.get("layout_json") or "[]"),
                    principal,
                ),
            )
            conn.commit()
            row = conn.execute(
                'SELECT id::text AS id, name, doctype, page_size, orientation, is_default, '
                'header_html, footer_html, layout_json FROM "__Print Format" WHERE id = %s', (fid,)
            ).fetchone()
            return _success(request, dict(row), status_code=201)

        if action == "update":
            fid = str(body.get("id") or "").strip()
            if not fid:
                return _error(request, 400, "INVALID_INPUT", "id is required.")
            conn.execute(
                'UPDATE "__Print Format" SET name=%s, doctype=%s, page_size=%s, orientation=%s, '
                'is_default=%s, header_html=%s, footer_html=%s, layout_json=%s, modified_at=now() '
                'WHERE id=%s',
                (
                    str(body.get("name") or "").strip(),
                    str(body.get("doctype") or "").strip(),
                    str(body.get("page_size") or "A4"),
                    str(body.get("orientation") or "portrait"),
                    bool(body.get("is_default")),
                    str(body.get("header_html") or ""),
                    str(body.get("footer_html") or ""),
                    str(body.get("layout_json") or "[]"),
                    fid,
                ),
            )
            conn.commit()
            row = conn.execute(
                'SELECT id::text AS id, name, doctype, page_size, orientation, is_default, '
                'header_html, footer_html, layout_json FROM "__Print Format" WHERE id = %s', (fid,)
            ).fetchone()
            if not row:
                return _error(request, 404, "NOT_FOUND", "Print format not found.")
            return _success(request, dict(row))

        if action == "delete":
            fid = str(body.get("id") or "").strip()
            conn.execute('DELETE FROM "__Print Format" WHERE id = %s', (fid,))
            conn.commit()
            return _success(request, {"deleted": fid})

        return _error(request, 400, "INVALID_ACTION", f"Unsupported action: {action!r}")
    finally:
        conn.close()


# === Kernel v13: Apps & Parts Registry (D-12 / D-16) =========================

PART_KINDS = frozenset({"kernel_part", "app", "doctype_pack", "widget", "storage_adapter", "connector", "skill"})


def parts_registry_page(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    js_path = Path(__file__).resolve().parent.parent / "static" / "parts-registry.js"
    return render("studio/parts_registry.html", {
        "user": get_session_user(request),
        "csrf_token": _csrf_token(request),
        "asset_version": js_path.stat().st_mtime_ns if js_path.exists() else 1,
    })


def parts_registry_json(request: Request):
    denied = _guard_admin(request, redirect=False)
    if denied:
        return denied
    conn = connect_site(request.app.state.cfg)
    try:
        rows = conn.execute(
            'SELECT part_id, kind, title, version, license, status, test_pass_rate, enabled, created_at '
            'FROM "__Part Registry" ORDER BY kind, part_id'
        ).fetchall()
        return _success(request, {"parts": [dict(r) for r in rows]})
    finally:
        conn.close()


async def mutate_parts_registry(request: Request):
    import uuid
    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
    except ValueError as exc:
        return _error(request, 400, "INVALID_REQUEST", str(exc))
    action = body.get("action")
    conn = connect_site(request.app.state.cfg)
    try:
        if action == "register":
            part_id = str(body.get("part_id") or "").strip()
            kind = str(body.get("kind") or "app").strip()
            title = str(body.get("title") or part_id).strip()
            if not part_id or kind not in PART_KINDS:
                return _error(request, 400, "INVALID_INPUT", "Valid part_id and kind are required.")
            pass_rate = max(0, min(100, int(body.get("test_pass_rate") or 0)))
            status = "tested" if pass_rate == 100 else "draft"
            conn.execute(
                'INSERT INTO "__Part Registry" (id, part_id, kind, title, version, license, status, test_pass_rate) '
                'VALUES (%s, %s, %s, %s, %s, %s, %s, %s)',
                (str(uuid.uuid4()), part_id, kind, title, str(body.get("version") or "0.1.0"),
                 str(body.get("license") or "Proprietary"), status, pass_rate),
            )
            conn.commit()
            return _success(request, {"part_id": part_id, "status": status, "test_pass_rate": pass_rate}, status_code=201)

        if action == "certify":
            part_id = str(body.get("part_id") or "").strip()
            row = conn.execute(
                'SELECT test_pass_rate, status FROM "__Part Registry" WHERE part_id = %s', (part_id,)
            ).fetchone()
            if not row:
                return _error(request, 404, "NOT_FOUND", "Part not found.")
            if int(row["test_pass_rate"]) < 100:
                return _error(request, 400, "CERTIFICATION_BLOCKED", "D-16 rule: 100% test pass rate is required to certify a part.")
            conn.execute(
                'UPDATE "__Part Registry" SET status = \'certified\', modified_at = now() WHERE part_id = %s',
                (part_id,),
            )
            conn.commit()
            return _success(request, {"part_id": part_id, "status": "certified"})

        if action == "toggle":
            part_id = str(body.get("part_id") or "").strip()
            enabled = bool(body.get("enabled"))
            conn.execute(
                'UPDATE "__Part Registry" SET enabled = %s, modified_at = now() WHERE part_id = %s',
                (enabled, part_id),
            )
            conn.commit()
            return _success(request, {"part_id": part_id, "enabled": enabled})

        if action == "retire":
            part_id = str(body.get("part_id") or "").strip()
            conn.execute(
                'UPDATE "__Part Registry" SET status = \'retired\', enabled = FALSE, modified_at = now() WHERE part_id = %s',
                (part_id,),
            )
            conn.commit()
            return _success(request, {"part_id": part_id, "status": "retired"})

        return _error(request, 400, "INVALID_ACTION", f"Unsupported action: {action!r}")
    finally:
        conn.close()


# --- Apps & Modules Console (/studio/apps) ---------------------------------


def apps_modules_page(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    conn = connect_site(request.app.state.cfg)
    try:
        apps = [dict(r) for r in conn.execute(
            'SELECT name, app_name, label, version, publisher, is_core, enabled '
            'FROM "__Application" ORDER BY is_core DESC, label'
        ).fetchall()]
        modules = [dict(r) for r in conn.execute(
            'SELECT name, module_name, label, application, is_core, enabled '
            'FROM "__Module Def" ORDER BY application, sequence, label'
        ).fetchall()]
    finally:
        conn.close()
    return render("studio/apps_modules.html", {
        "user": get_session_user(request),
        "site": request.app.state.cfg.identity.site_key,
        "csrf_token": _csrf_token(request),
        "apps": apps,
        "modules": modules,
    })


def apps_modules_json(request: Request):
    denied = _guard_admin(request)
    if denied:
        return denied
    conn = connect_site(request.app.state.cfg)
    try:
        apps = [dict(r) for r in conn.execute(
            'SELECT name, app_name, label, version, publisher, is_core, enabled '
            'FROM "__Application" ORDER BY is_core DESC, label'
        ).fetchall()]
        modules = [dict(r) for r in conn.execute(
            'SELECT name, module_name, label, application, is_core, enabled '
            'FROM "__Module Def" ORDER BY application, sequence, label'
        ).fetchall()]
        return _success(request, {"applications": apps, "modules": modules})
    finally:
        conn.close()


async def mutate_apps_modules(request: Request):
    import re
    import uuid
    from galaxy.core.runtime_services import AuditService

    principal = _guard(request, mutate=True)
    if not isinstance(principal, str):
        return principal
    if principal != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator is required.")
    try:
        body = await _body(request)
    except ValueError as exc:
        return _error(request, 400, "INVALID_REQUEST", str(exc))
    action = body.get("action")
    site_key = request.app.state.cfg.identity.site_key
    conn = connect_site(request.app.state.cfg)
    try:
        if action == "create_app":
            label = str(body.get("label") or "").strip()
            raw_slug = str(body.get("app_name") or label).strip().lower()
            app_name = re.sub(r"[^a-z0-9]+", "_", raw_slug).strip("_")
            name = str(body.get("name") or label).strip()
            version = str(body.get("version") or "0.1.0").strip()
            publisher = str(body.get("publisher") or "").strip() or None
            description = str(body.get("description") or "").strip() or None
            if not name or not app_name:
                return _error(request, 400, "INVALID_INPUT", "App label/name is required.")
            existing = conn.execute(
                'SELECT 1 FROM "__Application" WHERE name = %s OR app_name = %s',
                (name, app_name),
            ).fetchone()
            if existing:
                return _error(request, 409, "CONFLICT", f"Application '{name}' already exists.")
            conn.execute(
                'INSERT INTO "__Application" '
                '(id, name, app_name, label, version, publisher, description, '
                'source_type, is_core, enabled, installed, installed_version, owner) '
                'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, FALSE, TRUE, TRUE, %s, %s)',
                (str(uuid.uuid4()), name, app_name, label or name, version,
                 publisher, description, "site", version, principal),
            )
            default_mod = label or name
            conn.execute(
                'INSERT INTO "__Module Def" '
                '(id, name, module_name, label, application, is_core, hidden, enabled, owner) '
                'VALUES (%s, %s, %s, %s, %s, FALSE, FALSE, TRUE, %s) '
                'ON CONFLICT (name, application) DO NOTHING',
                (str(uuid.uuid4()), default_mod, default_mod, default_mod, name, principal),
            )
            AuditService(conn, site_key=site_key).append(
                actor=principal, action="studio.app_create", doctype="__Application",
                docname=name, payload={"app_name": app_name, "version": version}, commit=False,
            )
            conn.commit()
            return _success(request, {"name": name, "app_name": app_name, "default_module": default_mod}, status_code=201)

        if action == "create_module":
            module_name = str(body.get("module_name") or "").strip()
            application = str(body.get("application") or "").strip()
            label = str(body.get("label") or module_name).strip()
            description = str(body.get("description") or "").strip() or None
            if not module_name or not application:
                return _error(request, 400, "INVALID_INPUT", "Module name and application are required.")
            app_row = conn.execute(
                'SELECT name FROM "__Application" WHERE name = %s AND enabled = TRUE',
                (application,),
            ).fetchone()
            if not app_row:
                return _error(request, 404, "NOT_FOUND", f"Application '{application}' not found.")
            existing = conn.execute(
                'SELECT 1 FROM "__Module Def" WHERE name = %s AND application = %s',
                (module_name, application),
            ).fetchone()
            if existing:
                return _error(request, 409, "CONFLICT", f"Module '{module_name}' already exists in '{application}'.")
            conn.execute(
                'INSERT INTO "__Module Def" '
                '(id, name, module_name, label, application, description, is_core, hidden, enabled, owner) '
                'VALUES (%s, %s, %s, %s, %s, %s, FALSE, FALSE, TRUE, %s)',
                (str(uuid.uuid4()), module_name, module_name, label, application, description, principal),
            )
            AuditService(conn, site_key=site_key).append(
                actor=principal, action="studio.module_create", doctype="__Module Def",
                docname=module_name, payload={"application": application}, commit=False,
            )
            conn.commit()
            return _success(request, {"name": module_name, "application": application}, status_code=201)

        return _error(request, 400, "INVALID_ACTION", f"Unsupported action: {action!r}")
    finally:
        conn.close()
