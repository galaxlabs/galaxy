"""Metadata-driven Galaxy Desk pages."""

from __future__ import annotations

from pathlib import Path

from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse

from galaxy.database import connect_site
from galaxy.document import (
    DocumentNotFoundError,
    DocumentPermissionError,
    DocumentStorageError,
)
from galaxy.web.auth import get_session_user
from galaxy.web.deskdata import DeskData
from galaxy.web.resource_api import _csrf_token
from galaxy.web.templating import render


def _guard(request: Request):
    if get_session_user(request) is None:
        return RedirectResponse("/login", status_code=303)
    return None


def _data(request: Request, conn) -> DeskData:
    return DeskData(
        conn, identity=request.app.state.cfg.identity,
        principal=get_session_user(request) or "",
    )


def _not_found(message: str):
    return render("desk/not_found.html", {"message": message}, status_code=404)


def dashboard(request: Request):
    redir = _guard(request)
    if redir:
        return redir
    conn = connect_site(request.app.state.cfg)
    try:
        data = _data(request, conn)
        bundles = data.desk_doctype_bundles()
        stats = {
            "applications": data.count("Application"),
            "modules": data.count("Module Def"),
            "doctypes": data.count("DocType"),
            "fields": data.count("DocField"),
            "migrations": data.count("Migration Record"),
            "users": data.count("User"),
        }
        from galaxy.core.workspace import (
            NumberCard,
            WorkspaceDefinition,
            WorkspaceShortcut,
            filter_workspace_for_roles,
        )
        default_ws = WorkspaceDefinition(
            name="home",
            module="Core",
            title="Home",
            cards=(
                NumberCard("applications", "Applications", "Application", color_token="indigo"),
                NumberCard("modules", "Modules", "Module Def", color_token="blue"),
                NumberCard("doctypes", "DocTypes", "DocType", color_token="cyan"),
                NumberCard("fields", "Fields", "DocField", color_token="emerald"),
                NumberCard("migrations", "Migrations", "Migration Record", color_token="amber"),
                NumberCard("users", "Users", "User", color_token="violet"),
            ),
            shortcuts=(
                WorkspaceShortcut("Browse DocTypes", "/records"),
                WorkspaceShortcut("DocType definitions", "/records/DocType"),
                WorkspaceShortcut("Query Reports", "/studio/reports", ("System Manager", "Administrator")),
                WorkspaceShortcut("Operations Console", "/console", ("System Manager", "Administrator")),
            ),
        )
        user_roles = data.context.roles if hasattr(data, "context") and hasattr(data.context, "roles") else ()
        workspace = filter_workspace_for_roles(default_ws, user_roles)
        return render("desk/dashboard.html", {
            "user": get_session_user(request), "stats": stats,
            "applications": data.applications(),
            "doctypes": [data.bundle_dict(bundle) for bundle in bundles],
            "workspace": workspace,
        })
    finally:
        conn.close()


def records_list(request: Request):
    redir = _guard(request)
    if redir:
        return redir
    conn = connect_site(request.app.state.cfg)
    try:
        data = _data(request, conn)
        doctype = request.path_params.get("doctype")
        if not doctype:
            drafts = []
            if get_session_user(request) == "Administrator":
                drafts = [dict(row) for row in conn.execute(
                    'SELECT id::text, doctype, revision, status, modified_by, '
                    'modified_at FROM "__Metadata Draft" '
                    'WHERE base_metadata_hash = %s AND status NOT IN '
                    "('activated', 'rejected', 'superseded') "
                    'ORDER BY modified_at DESC LIMIT 200',
                    (f"absent:{request.app.state.cfg.identity.fingerprint}",),
                ).fetchall()]
            return render("desk/doctypes.html", {
                "user": get_session_user(request),
                "csrf_token": _csrf_token(request),
                "drafts": drafts,
                "doctypes": [
                    data.bundle_dict(bundle)
                    for bundle in data.desk_doctype_bundles()
                ],
            })
        try:
            raw_page = int(request.query_params.get("page") or 1)
        except (TypeError, ValueError):
            raw_page = 1
        req_page = max(1, raw_page)
        try:
            raw_limit = int(request.query_params.get("limit") or 50)
        except (TypeError, ValueError):
            raw_limit = 50
        req_limit = max(1, min(raw_limit, 500))
        req_offset = (req_page - 1) * req_limit
        try:
            bundle = data.doctype_bundle(doctype)
            if not data.can(bundle, "read"):
                raise DocumentPermissionError("DocType is not available in Desk")
            records, total_count = data.list_page(bundle, limit=req_limit, offset=req_offset)
        except (KeyError, DocumentNotFoundError, DocumentStorageError):
            return _not_found(f"DocType {doctype!r} not found")
        except DocumentPermissionError:
            return render(
                "desk/not_found.html", {"message": "You cannot view this DocType."},
                status_code=403,
            )
        visible = [
            field.to_dict() for field in bundle.fields
            if field.in_list_view and not field.hidden and not field.is_layout
            and not field.is_child_table and not field.sensitive
        ]
        title_name = bundle.doctype_properties.get("title_field")
        identity = bundle.field_map.get(title_name) if title_name else None
        if identity is None or identity.hidden or identity.sensitive or identity.is_layout:
            identity = bundle.field_map.get("name")
        fields = [identity.to_dict()] if identity else []
        fields.extend(field for field in visible if field["fieldname"] not in {
            item["fieldname"] for item in fields
        })
        link_labels: dict[str, dict[str, str]] = {}
        for f in fields:
            if f.get("fieldtype") != "Link":
                continue
            target_dt = f.get("relation_target") or f.get("options")
            if not target_dt:
                continue
            raw_vals = list({
                str(r.get(f["fieldname"])) for r in records
                if r.get(f["fieldname"]) is not None and str(r.get(f["fieldname"])) != ""
            })
            if not raw_vals:
                continue
            try:
                t_bundle = data.doctype_bundle(target_dt)
                t_title = t_bundle.doctype_properties.get("title_field")
                label_col = t_title if (t_title and t_title in t_bundle.field_map) else "name"
                t_docs = data.documents.list(
                    data.context, target_dt,
                    {"limit": min(len(raw_vals) + 20, 500), "sort": "name"},
                ).items
                mapping: dict[str, str] = {}
                for td in t_docs:
                    lbl = str(td.data.get(label_col) or td.name or td.id)
                    if td.name:
                        mapping[str(td.name)] = lbl
                    if td.id:
                        mapping[str(td.id)] = lbl
                if mapping:
                    link_labels[f["fieldname"]] = mapping
            except Exception:
                continue
        from galaxy.core.pagination import compute_pagination
        from galaxy.core.views import aggregate_report, build_calendar_month, group_records_for_kanban, resolve_doctype_views

        pagination = compute_pagination(page=req_page, limit=req_limit, total=total_count, max_limit=500).to_dict()

        views = [v.to_dict() for v in resolve_doctype_views(bundle)]
        available_keys = {v["key"] for v in views if v["available"]}
        active_view = (request.query_params.get("view") or "list").lower()
        if active_view not in available_keys:
            active_view = "list"

        k_view = next((v for v in views if v["key"] == "kanban"), None)
        kanban_status_fields = (k_view or {}).get("options", {}).get("status_fields") or []
        kanban_columns = []
        kanban_field = None
        if active_view == "kanban":
            requested_kf = request.query_params.get("group_by")
            sf = next((s for s in kanban_status_fields if s["fieldname"] == requested_kf), kanban_status_fields[0] if kanban_status_fields else None)
            if sf:
                kanban_field = sf["fieldname"]
                all_kanban_records = (
                    data.list_all_records(bundle, max_rows=5000)
                    if hasattr(data, "list_all_records") else records
                )
                view_truncated = len(all_kanban_records) >= 5000
                kanban_columns = group_records_for_kanban(all_kanban_records, sf["fieldname"], sf.get("options") or [])

        report_rows = []
        report_group_by = request.query_params.get("group_by") or ""
        report_agg = (request.query_params.get("agg") or "count").lower()
        report_value_field = request.query_params.get("value_field") or ""
        if active_view == "report":
            report_source = data.list_all_records(bundle)
            report_rows = aggregate_report(
                report_source,
                group_by=report_group_by or None,
                value_field=report_value_field or None,
                agg=report_agg,
            )

        calendar_grid = None
        if active_view == "calendar":
            from datetime import date as _date

            today = _date.today()
            c_view = next((v for v in views if v["key"] == "calendar"), None)
            date_fields = (c_view or {}).get("options", {}).get("date_fields") or []
            req_df = request.query_params.get("date_field")
            df = req_df if any(d["fieldname"] == req_df for d in date_fields) else (date_fields[0]["fieldname"] if date_fields else None)
            if df:
                try:
                    cy = int(request.query_params.get("year") or today.year)
                except (TypeError, ValueError):
                    cy = today.year
                if not 1900 <= cy <= 2100:
                    cy = today.year
                try:
                    cm = int(request.query_params.get("month") or today.month)
                except (TypeError, ValueError):
                    cm = today.month
                if not 1 <= cm <= 12:
                    cm = today.month
                all_cal_records = (
                    data.list_all_records(bundle, max_rows=5000)
                    if hasattr(data, "list_all_records") else records
                )
                view_truncated = len(all_cal_records) >= 5000
                calendar_grid = build_calendar_month(all_cal_records, df, year=cy, month=cm)

        return render("desk/records.html", {
            "user": get_session_user(request),
            "doctype": data.bundle_dict(bundle), "fields": fields,
            "identity_field": identity.fieldname if identity else "name",
            "records": records, "capabilities": data.capabilities(bundle),
            "link_labels": link_labels,
            "views": views,
            "active_view": active_view,
            "kanban_field": kanban_field,
            "kanban_status_fields": kanban_status_fields,
            "kanban_columns": kanban_columns,
            "report_rows": report_rows,
            "report_group_by": report_group_by,
            "report_agg": report_agg,
            "report_value_field": report_value_field,
            "pagination": pagination,
            "calendar_grid": calendar_grid,
        })
    finally:
        conn.close()


def records_list_client(request: Request):
    redir = _guard(request)
    if redir:
        return redir
    conn = connect_site(request.app.state.cfg)
    try:
        data = _data(request, conn)
        doctype = request.path_params["doctype"]
        try:
            raw_page = int(request.query_params.get("page") or 1)
        except (TypeError, ValueError):
            raw_page = 1
        req_page = max(1, raw_page)
        try:
            raw_limit = int(request.query_params.get("limit") or 50)
        except (TypeError, ValueError):
            raw_limit = 50
        req_limit = max(1, min(raw_limit, 500))
        req_offset = (req_page - 1) * req_limit
        try:
            bundle = data.doctype_bundle(doctype)
            if not data.can(bundle, "read"):
                raise DocumentPermissionError("DocType is not available in Desk")
            records, total_count = data.list_page(bundle, limit=req_limit, offset=req_offset)
        except (KeyError, DocumentNotFoundError, DocumentStorageError):
            return _not_found(f"DocType {doctype!r} not found")
        except DocumentPermissionError:
            return render(
                "desk/not_found.html", {"message": "You cannot view this DocType."},
                status_code=403,
            )
        return render("desk/records_client.html", {
            "user": get_session_user(request),
            "doctype": doctype,
            "records": data.jsonable(records),
        })
    finally:
        conn.close()


def record_new(request: Request):
    return _record_page(request, "new")


def record_new_client(request: Request):
    return _record_client_page(request, "new")


def record_detail(request: Request):
    return _record_page(request, "view")


def record_detail_client(request: Request):
    return _record_client_page(request, "view")


def record_edit(request: Request):
    if (
        request.path_params.get("doctype") == "DocType"
        and request.query_params.get("raw") != "1"
    ):
        from urllib.parse import quote
        docname = request.path_params["docname"]
        return RedirectResponse(f"/studio/doctypes/{quote(docname, safe='')}", status_code=303)
    return _record_page(request, "edit")


def record_edit_client(request: Request):
    if (
        request.path_params.get("doctype") == "DocType"
        and request.query_params.get("raw") != "1"
    ):
        from urllib.parse import quote
        docname = request.path_params["docname"]
        return RedirectResponse(f"/studio/doctypes/{quote(docname, safe='')}", status_code=303)
    return _record_client_page(request, "edit")


def _resolve_link_labels(data, bundle, record: dict) -> dict[tuple[str, str], str]:
    """Resolve Link field raw IDs to their target DocType's title_field for display."""
    labels: dict[tuple[str, str], str] = {}
    if not isinstance(record, dict):
        return labels
    for field in bundle.fields:
        if field.fieldtype != "Link":
            continue
        target = getattr(field, "relation_target", None) or getattr(field, "options", None)
        value = record.get(field.fieldname)
        if not target or not value or not isinstance(value, str):
            continue
        try:
            target_bundle = data.doctype_bundle(target)
            title_field = target_bundle.doctype_properties.get("title_field")
            if not title_field:
                continue
            target_rec = data.record(target_bundle, value)
            display = target_rec.get(title_field)
            if isinstance(display, str) and display.strip():
                labels[(target, value)] = display.strip()
        except Exception:
            continue
    return labels


def _record_page(request: Request, mode: str):
    redir = _guard(request)
    if redir:
        return redir
    conn = connect_site(request.app.state.cfg)
    try:
        data = _data(request, conn)
        doctype = request.path_params["doctype"]
        try:
            bundle = data.doctype_bundle(doctype)
            capabilities = data.capabilities(bundle)
            required_action = {"new": "create", "edit": "write", "view": "read"}[mode]
            if not capabilities[required_action]:
                raise DocumentPermissionError(f"You cannot {required_action} this DocType.")
            if mode == "new":
                record = data.new_record(bundle)
            else:
                record = data.record(bundle, request.path_params["docname"])
            child_bundle_map = data.child_bundles(bundle)
            children = {
                name: data.bundle_dict(child)
                for name, child in child_bundle_map.items()
            }
            form_context = data.form_context(
                bundle, record, child_bundle_map
            )
            link_labels = _resolve_link_labels(data, bundle, record) if mode == "view" else {}
        except (KeyError, DocumentNotFoundError, DocumentStorageError):
            return _not_found(f"{doctype} record not found")
        except DocumentPermissionError as exc:
            return render(
                "desk/not_found.html", {"message": str(exc)}, status_code=403
            )
        return render("desk/record_form.html", {
            "user": get_session_user(request), "mode": mode,
            "doctype": data.bundle_dict(bundle), "record": record,
            "child_bundles": children, "capabilities": capabilities,
            "protected": data.is_protected(bundle),
            "csrf_token": _csrf_token(request),
            "form_context": form_context,
            "link_labels": link_labels,
            "form_asset_version": (
                Path(static_dir(), "desk-form.js").stat().st_mtime_ns
            ),
        })
    finally:
        conn.close()


def _record_client_page(request: Request, mode: str):
    redir = _guard(request)
    if redir:
        return redir
    conn = connect_site(request.app.state.cfg)
    try:
        data = _data(request, conn)
        doctype = request.path_params["doctype"]
        docname = request.path_params.get("docname")
        try:
            bundle = data.doctype_bundle(doctype)
            capabilities = data.capabilities(bundle)
            required_action = {"new": "create", "edit": "write", "view": "read"}[mode]
            if not capabilities[required_action]:
                raise DocumentPermissionError(f"You cannot {required_action} this DocType.")
        except (KeyError, DocumentNotFoundError, DocumentStorageError):
            return _not_found(f"{doctype} not found")
        except DocumentPermissionError as exc:
            return render(
                "desk/not_found.html", {"message": str(exc)}, status_code=403
            )
        return render("desk/record_client.html", {
            "user": get_session_user(request), "mode": mode,
            "doctype": doctype, "docname": docname,
            "csrf_token": _csrf_token(request),
        })
    finally:
        conn.close()


def record_json(request: Request):
    """JSON endpoint for client-side form rendering (Phase 1)."""
    redir = _guard(request)
    if redir:
        return JSONResponse({"error": "unauthenticated"}, status_code=401)
    conn = connect_site(request.app.state.cfg)
    try:
        data = _data(request, conn)
        doctype = request.path_params["doctype"]
        docname = request.path_params.get("docname")
        try:
            bundle = data.doctype_bundle(doctype)
            capabilities = data.capabilities(bundle)
            child_bundle_map = data.child_bundles(bundle)
            if docname:
                record = data.record(bundle, docname)
            else:
                record = data.new_record(bundle)
            form_context = data.form_context(bundle, record, child_bundle_map)
            return JSONResponse(data.jsonable({
                "meta": form_context["meta"],
                "doc": form_context["doc"],
                "child_meta": form_context["child_meta"],
                "capabilities": capabilities,
            }))
        except (KeyError, DocumentNotFoundError, DocumentStorageError):
            return JSONResponse({"error": "not found"}, status_code=404)
        except DocumentPermissionError as exc:
            return JSONResponse({"error": str(exc)}, status_code=403)
    finally:
        conn.close()


def static_dir() -> str:
    return str(Path(__file__).resolve().parent.parent / "static")
