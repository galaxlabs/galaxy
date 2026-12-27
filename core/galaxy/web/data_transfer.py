"""HTTP routes for Data Import, Data Export, and RTL Print views (v0.11.0)."""

from __future__ import annotations

import secrets

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response

from galaxy.core.data_transfer import export_records, import_records
from galaxy.core.printing import render_document_html
from galaxy.database import connect_site
from galaxy.document.audit import PersistentAuditHook
from galaxy.document.models import DocumentContext
from galaxy.document.policy import RoleBasedAuthorizationPolicy
from galaxy.document.service import DocumentService
from galaxy.model.meta_service import MetaContext, MetaService
from galaxy.web.context import get_session_user

CSRF_SESSION_KEY = "galaxy_csrf_token"


async def export_api(request: Request) -> Response:
    user = get_session_user(request)
    if not user:
        return JSONResponse({"success": False, "error": {"code": "UNAUTHENTICATED"}}, status_code=401)
    doctype = request.path_params["doctype"]
    fmt = (request.query_params.get("fmt") or "csv").lower()
    cfg = request.app.state.cfg
    ctx = DocumentContext(cfg.identity.site_key, cfg.identity.fingerprint, principal=user, system=user == "Administrator")
    conn = connect_site(cfg)
    try:
        meta = MetaService(conn, cfg.identity)
        policy = RoleBasedAuthorizationPolicy(conn)
        service = DocumentService(conn, cfg.identity, meta, policy=policy)
        try:
            bundle = meta.get_meta(
                MetaContext(cfg.identity.site_key, cfg.identity.fingerprint, principal=user),
                doctype,
            )
            if not ctx.system and not policy.authorize(ctx, "export", bundle):
                return JSONResponse(
                    {"success": False, "error": {"code": "FORBIDDEN", "message": "Export permission required."}},
                    status_code=403,
                )
            filename, media_type, content = export_records(service, ctx, doctype, fmt=fmt)
        except KeyError:
            return JSONResponse({"success": False, "error": {"code": "NOT_FOUND"}}, status_code=404)
        except ValueError as exc:
            return JSONResponse({"success": False, "error": {"code": "INVALID_FORMAT", "message": str(exc)}}, status_code=400)
        return PlainTextResponse(
            content,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Content-Type-Options": "nosniff",
            },
        )
    finally:
        conn.close()


async def import_api(request: Request) -> Response:
    user = get_session_user(request)
    if not user:
        return JSONResponse({"success": False, "error": {"code": "UNAUTHENTICATED"}}, status_code=401)
    expected = request.session.get(CSRF_SESSION_KEY)
    supplied = request.headers.get("x-csrf-token")
    if not isinstance(expected, str) or not isinstance(supplied, str) or not secrets.compare_digest(expected, supplied):
        return JSONResponse({"success": False, "error": {"code": "CSRF_FAILED"}}, status_code=403)

    doctype = request.path_params["doctype"]
    fmt = (request.query_params.get("fmt") or "csv").lower()
    dry_run = request.query_params.get("dry_run") in {"1", "true", "yes"}
    body = await request.body()
    cfg = request.app.state.cfg
    ctx = DocumentContext(cfg.identity.site_key, cfg.identity.fingerprint, principal=user, system=user == "Administrator")
    conn = connect_site(cfg)
    try:
        meta = MetaService(conn, cfg.identity)
        policy = RoleBasedAuthorizationPolicy(conn)
        service = DocumentService(
            conn, cfg.identity, meta,
            policy=policy,
            audit=PersistentAuditHook(conn, site_key=cfg.identity.site_key),
        )
        try:
            bundle = meta.get_meta(
                MetaContext(cfg.identity.site_key, cfg.identity.fingerprint, principal=user),
                doctype,
            )
            if not ctx.system and not policy.authorize(ctx, "import", bundle):
                return JSONResponse(
                    {"success": False, "error": {"code": "FORBIDDEN", "message": "Import permission required."}},
                    status_code=403,
                )
            summary = import_records(service, ctx, doctype, fmt, body, dry_run=dry_run)
            if not dry_run:
                conn.commit()
        except ValueError as exc:
            return JSONResponse({"success": False, "error": {"code": "INVALID_IMPORT", "message": str(exc)}}, status_code=400)
        return JSONResponse({"success": True, "data": summary})
    finally:
        conn.close()


async def print_document_view(request: Request) -> Response:
    user = get_session_user(request)
    if not user:
        return JSONResponse({"success": False, "error": {"code": "UNAUTHENTICATED"}}, status_code=401)
    doctype = request.path_params["doctype"]
    docname = request.path_params["id"]
    lang = (request.query_params.get("lang") or "en").lower()
    cfg = request.app.state.cfg
    ctx = DocumentContext(cfg.identity.site_key, cfg.identity.fingerprint, principal=user, system=user == "Administrator")
    conn = connect_site(cfg)
    try:
        meta = MetaService(conn, cfg.identity)
        service = DocumentService(conn, cfg.identity, meta, policy=RoleBasedAuthorizationPolicy(conn))
        try:
            bundle = meta.get_meta(
                MetaContext(cfg.identity.site_key, cfg.identity.fingerprint, principal=user),
                doctype,
            )
            doc = service.get(ctx, doctype, docname)
        except Exception:
            return JSONResponse({"success": False, "error": {"code": "NOT_FOUND"}}, status_code=404)
        html_out = render_document_html(bundle, doc.data, lang=lang)
        return HTMLResponse(html_out, headers={"X-Content-Type-Options": "nosniff"})
    finally:
        conn.close()
