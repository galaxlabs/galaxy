"""Safe Web Console + read-only metadata API (sections 21, 43).

The Web Console is an operations console, not a shell (FD012): it shows
health, metadata status, migrations, and users.  No endpoint accepts raw
SQL/DDL from the browser.

R2-12: Console and metadata administration are Administrator-only.
"""

from __future__ import annotations

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse
from starlette.routing import Route

from galaxy.database import connect_site
from galaxy.model.meta_service import MetaService
from galaxy.web.auth import get_session_user
from galaxy.web.deskdata import DeskData
from galaxy.web.templating import render


def _require_user(request: Request) -> str | None:
    return get_session_user(request)


def _require_administrator(request: Request) -> str | None:
    """Return the username only if authenticated AND Administrator."""
    user = get_session_user(request)
    if not user:
        return None
    conn = connect_site(request.app.state.cfg)
    try:
        row = conn.execute(
            'SELECT is_administrator FROM "__User" WHERE name = %s',
            (user,),
        ).fetchone()
        if row and row["is_administrator"]:
            return user
        return None
    finally:
        conn.close()


def _guard_admin(request: Request, *, redirect: bool = True):
    """Return a response if the caller may not access admin resources.

    redirect=True (pages) -> 303 to /login when unauthenticated.
    redirect=False (API)  -> 401/403 JSON.
    """
    if _require_administrator(request) is not None:
        return None
    if get_session_user(request) is None:
        if redirect:
            return RedirectResponse("/login", status_code=303)
        return JSONResponse({"error": "unauthenticated"}, status_code=401)
    return JSONResponse({"error": "forbidden: administrator required"},
                        status_code=403)


def console_page(request: Request):
    redir = _guard_admin(request)
    if redir:
        return redir
    conn = connect_site(request.app.state.cfg)
    try:
        data = DeskData(conn, identity=request.app.state.cfg.identity)
        return render("console/index.html", {
            "user": get_session_user(request),
            "kernel_version": data.kernel_version(),
            "applications": data.applications(),
            "doctypes": data.doctype_bundles(),
            "migrations": data.migration_records(),
            "users": data.users(),
        })
    finally:
        conn.close()


def health_json(request: Request):
    user = get_session_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "unauthenticated"},
                            status_code=401)
    try:
        conn = connect_site(request.app.state.cfg)
        try:
            conn.execute("SELECT 1")
            db_ok = True
        finally:
            conn.close()
    except Exception:
        db_ok = False
    return JSONResponse({
        "site": request.app.state.cfg.site_name,
        "ok": db_ok,
        "database": "connected" if db_ok else "unreachable",
    })


def status_json(request: Request):
    redir = _guard_admin(request)
    if redir:
        return redir
    conn = connect_site(request.app.state.cfg)
    try:
        data = DeskData(conn, identity=request.app.state.cfg.identity)
        return JSONResponse({
            "site": request.app.state.cfg.site_name,
            "kernel_version": data.kernel_version(),
            "counts": {
                "applications": data.count("__Application"),
                "modules": data.count("__Module Def"),
                "doctypes": data.count("__DocType"),
                "fields": data.count("__DocField"),
                "users": data.count("__User"),
            },
            "migrations": data.migration_records(limit=10),
        })
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Read-only metadata API (section 21) — Administrator only (R2-12)
# ---------------------------------------------------------------------------

def _meta_list(request: Request):
    redir = _guard_admin(request, redirect=False)
    if redir:
        return redir
    cfg = request.app.state.cfg
    conn = connect_site(cfg)
    try:
        data = DeskData(conn, identity=cfg.identity)
        return JSONResponse([
            {"name": b.doctype, "label": b.label, "kind": b.kind,
             "table_name": b.table_name}
            for b in data.doctype_bundles()
        ])
    finally:
        conn.close()


def _meta_detail(request: Request):
    redir = _guard_admin(request, redirect=False)
    if redir:
        return redir
    name = request.path_params["doctype"]
    cfg = request.app.state.cfg
    conn = connect_site(cfg)
    try:
        data = DeskData(conn, identity=cfg.identity)
        if not data.doctype_exists(name):
            return JSONResponse({"error": "not found"}, status_code=404)
        bundle = data.doctype_bundle(name)
        return JSONResponse(data.metadata_bundle_dict(bundle))
    finally:
        conn.close()


def _field_types(request: Request):
    redir = _guard_admin(request, redirect=False)
    if redir:
        return redir
    conn = connect_site(request.app.state.cfg)
    try:
        service = MetaService(conn, request.app.state.cfg.identity)
        return JSONResponse({
            "field_types": [
                {
                    "name": name,
                    "category": service.get_field_type(name).category,
                    "db_type": service.resolve_field_type_db(name),
                    "is_layout": service.get_field_type(name).is_layout,
                }
                for name in service.list_field_types()
            ]
        })
    finally:
        conn.close()


def make_meta_api(cfg) -> Starlette:
    """Build the read-only metadata API mounted at /api/v1/meta."""
    api = Starlette(routes=[
        Route("/doctypes", _meta_list, methods=["GET"]),
        Route("/doctypes/{doctype}", _meta_detail, methods=["GET"]),
        Route("/field-types", _field_types, methods=["GET"]),
    ])
    api.state.cfg = cfg
    return api


def public_health(request: Request):
    """Unauthenticated liveness/readiness probe for load balancers and monitors.

    Reveals nothing about the site: only whether the app is up and the
    database answers. Host validation still applies (SiteHostMiddleware).
    """
    try:
        conn = connect_site(request.app.state.cfg)
        try:
            conn.execute("SELECT 1")
        finally:
            conn.close()
        return JSONResponse({"status": "ok"})
    except Exception:
        return JSONResponse({"status": "unavailable"}, status_code=503)
