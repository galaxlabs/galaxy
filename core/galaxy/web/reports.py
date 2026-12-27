"""Admin-only Query Report Runner UI & API (DESK-06 / DESK-07)."""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response

from galaxy.core.query_report import QueryReportError, format_report_export, run_query_report
from galaxy.database import connect_site
from galaxy.web.context import get_session_user
from galaxy.web.resource_api import _body, _csrf_token, _error, _guard, _success
from galaxy.web.templating import render


async def query_report_page(request: Request) -> Response:
    user = get_session_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator access is required for Query Reports.")
    return render(
        "studio/query_report.html",
        {
            "user": user,
            "site": request.app.state.cfg.site_name,
            "csrf_token": _csrf_token(request),
            "sql": "",
            "result": None,
            "error": None,
        },
    )


async def run_query_report_page(request: Request) -> Response:
    user = get_session_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator access is required for Query Reports.")
    form = await request.form()
    sql = str(form.get("sql") or "").strip()
    fmt = str(form.get("fmt") or "html").strip().lower()
    conn = None
    try:
        conn = connect_site(request.app.state.cfg)
        result = run_query_report(conn, sql, max_rows=500)
        if fmt in {"csv", "json"}:
            media_type, text = format_report_export(result, fmt=fmt)
            ext = "csv" if fmt == "csv" else "json"
            return Response(
                content=text,
                media_type=media_type,
                headers={"Content-Disposition": f'attachment; filename="query_report.{ext}"'},
            )
        return render(
            "studio/query_report.html",
            {
                "user": user,
                "site": request.app.state.cfg.site_name,
                "csrf_token": _csrf_token(request),
                "sql": sql,
                "result": result,
                "error": None,
            },
        )
    except QueryReportError as exc:
        return render(
            "studio/query_report.html",
            {
                "user": user,
                "site": request.app.state.cfg.site_name,
                "csrf_token": _csrf_token(request),
                "sql": sql,
                "result": None,
                "error": str(exc),
            },
            status_code=400,
        )
    finally:
        if conn is not None:
            conn.close()


async def query_report_api(request: Request) -> Response:
    guarded = _guard(request, mutate=True)
    if isinstance(guarded, Response):
        return guarded
    if guarded != "Administrator":
        return _error(request, 403, "FORBIDDEN", "Administrator access is required for Query Reports.")
    conn = None
    try:
        payload = await _body(request)
        sql = str(payload.get("sql") or "").strip()
        max_rows = int(payload.get("max_rows") or 500)
        fmt = str(payload.get("fmt") or "json").strip().lower()
        conn = connect_site(request.app.state.cfg)
        result = run_query_report(conn, sql, max_rows=max_rows)
        if fmt == "csv":
            media_type, text = format_report_export(result, fmt="csv")
            return Response(content=text, media_type=media_type)
        return _success(request, result)
    except QueryReportError as exc:
        return _error(request, 400, "INVALID_QUERY", str(exc))
    except Exception as exc:
        return JSONResponse(
            {"success": False, "error": {"code": "QUERY_FAILED", "message": str(exc)}},
            status_code=400,
        )
    finally:
        if conn is not None:
            conn.close()
