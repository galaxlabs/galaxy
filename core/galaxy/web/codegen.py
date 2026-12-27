"""HTTP endpoints and Studio page for the Codegen Export Studio."""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response

from galaxy.codegen import SUPPORTED_TARGETS, generate_code
from galaxy.database import connect_site
from galaxy.model.meta_service import MetaService
from galaxy.web.context import get_session_user
from galaxy.web.desk import render


async def codegen_api(request: Request) -> Response:
    if not get_session_user(request):
        return JSONResponse(
            {"success": False, "error": {"code": "UNAUTHENTICATED", "message": "Login required."}},
            status_code=401,
        )
    doctype = request.path_params["doctype"]
    target = (request.query_params.get("target") or "typescript").lower()
    dialect = (request.query_params.get("dialect") or "postgres").lower()
    download = request.query_params.get("download") == "1"

    conn = connect_site(request.app.state.cfg)
    try:
        meta = MetaService(conn, request.app.state.cfg.identity)
        try:
            bundle = meta.get_meta(doctype)
        except KeyError:
            return JSONResponse(
                {"success": False, "error": {"code": "NOT_FOUND", "message": f"Unknown DocType {doctype!r}."}},
                status_code=404,
            )
        try:
            filename, code = generate_code(bundle, target=target, dialect=dialect)
        except ValueError as exc:
            return JSONResponse(
                {"success": False, "error": {"code": "INVALID_TARGET", "message": str(exc)}},
                status_code=400,
            )
        if download:
            return PlainTextResponse(
                code,
                headers={
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "X-Content-Type-Options": "nosniff",
                },
            )
        return JSONResponse(
            {
                "success": True,
                "data": {
                    "doctype": bundle.doctype,
                    "target": target,
                    "dialect": dialect if target == "sql" else None,
                    "filename": filename,
                    "code": code,
                },
            }
        )
    finally:
        conn.close()


async def codegen_page(request: Request) -> Response:
    user = get_session_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    selected_dt = request.path_params.get("doctype") or request.query_params.get("doctype") or ""
    target = (request.query_params.get("target") or "typescript").lower()
    if target not in SUPPORTED_TARGETS:
        target = "typescript"
    dialect = (request.query_params.get("dialect") or "postgres").lower()
    if dialect not in {"postgres", "mysql", "sqlite"}:
        dialect = "postgres"

    conn = connect_site(request.app.state.cfg)
    try:
        meta = MetaService(conn, request.app.state.cfg.identity)
        doctypes = sorted(
            [b.doctype for b in meta.list_meta() if not b.is_child],
        )
        if not selected_dt and doctypes:
            selected_dt = doctypes[0]
        filename = ""
        code = ""
        if selected_dt:
            try:
                bundle = meta.get_meta(selected_dt)
                filename, code = generate_code(bundle, target=target, dialect=dialect)
            except (KeyError, ValueError):
                code = f"// Could not generate code for DocType: {selected_dt}"
        return render("studio/codegen.html", {
            "user": user,
            "doctypes": doctypes,
            "selected_doctype": selected_dt,
            "target": target,
            "dialect": dialect,
            "targets": SUPPORTED_TARGETS,
            "filename": filename,
            "code": code,
        })
    finally:
        conn.close()
