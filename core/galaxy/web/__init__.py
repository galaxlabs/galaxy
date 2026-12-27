"""Galaxy Desk + Web Console (Foundation sections 22, 43).

A live web site: Galaxy Desk (Home / Records) and a safe operations
Web Console (health, metadata, migrations).  All routes are read-only
except auth (login/logout) and the Administrator bootstrap.
"""

from __future__ import annotations

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import RedirectResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from galaxy.config import SecretKeyError, SiteConfig
from galaxy.web import auth, codegen, comments, console, data_transfer, desk, discovery, files, method_api, reports, resource_api, search, setup, studio
from galaxy.web.context import SiteHostMiddleware, site_context
from galaxy.web.templating import current_lang

_DEFAULT_DEV_SECRET = "dev-secret"


async def _switch_lang(request):
    code = (request.path_params.get("code") or "en").strip().lower()
    if code not in {"en", "ur"}:
        code = "en"
    referer = request.headers.get("referer") or "/"
    target = referer if referer.startswith("/") else "/"
    resp = RedirectResponse(url=target, status_code=303)
    resp.set_cookie("galaxy_lang", code, max_age=365 * 86400, httponly=False, samesite="lax")
    return resp
_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach baseline browser security headers on every response."""

    def __init__(self, app, *, production_mode: bool = False):
        super().__init__(app)
        self.production_mode = production_mode

    async def dispatch(self, request, call_next):
        lang_cookie = (request.cookies.get("galaxy_lang") or "en").strip().lower()
        lang = lang_cookie if lang_cookie in {"en", "ur"} else "en"
        token = current_lang.set(lang)
        try:
            response = await call_next(request)
        finally:
            current_lang.reset(token)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        response.headers.setdefault("Content-Security-Policy", _CSP_POLICY)
        if self.production_mode:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


def create_app(cfg: SiteConfig, *, secret_key: str = _DEFAULT_DEV_SECRET) -> Starlette:
    """Build the Starlette app for one site (section 45: shared services)."""
    is_prod = bool(getattr(getattr(cfg, "runtime", None), "production_mode", False))
    if is_prod and (not secret_key or secret_key == _DEFAULT_DEV_SECRET or len(secret_key) < 16):
        raise SecretKeyError(
            "Production mode requires an explicit secret_key (>= 16 chars); "
            "the default dev-secret is not allowed."
        )
    routes = [
        # --- auth ---------------------------------------------------------
        Route("/login", auth.login_page, methods=["GET"]),
        Route("/lang/{code}", _switch_lang, methods=["GET"]),
        Route("/login", auth.login_action, methods=["POST"]),
        Route("/logout", auth.logout_action, methods=["POST"]),
        Route("/setup", setup.setup_page, methods=["GET"]),
        Route("/setup", setup.setup_save, methods=["POST"]),
        Route("/api/v1/auth/me", resource_api.auth_me, methods=["GET"]),
        Route("/api/v1/resource/{doctype}", resource_api.resource_collection,
              methods=["GET", "POST"]),
        Route("/api/v1/resource/{doctype}/{id}", resource_api.resource_item,
              methods=["GET", "PATCH", "DELETE"]),
        Route("/api/v1/search/link", resource_api.link_search, methods=["GET"]),
        Route("/api/v1/search", search.global_search, methods=["GET"]),
        Route("/api/v1/action/{doctype}/{id}/{action}",
              resource_api.unsupported_action, methods=["POST"]),
        Route("/api/v1/method/{method_path:path}",
              method_api.invoke_method, methods=["GET", "POST"]),
        Route("/api/v1/comments/{doctype}/{id}",
              comments.list_comments, methods=["GET"]),
        Route("/api/v1/comments/{doctype}/{id}",
              comments.create_comment, methods=["POST"]),
        Route("/api/v1/comments/{doctype}/{id}/{comment_id}",
              comments.delete_comment, methods=["DELETE"]),
        Route("/api/v1/export/{doctype}", data_transfer.export_api, methods=["GET"]),
        Route("/api/v1/import/{doctype}", data_transfer.import_api, methods=["POST"]),
        Route("/api/v1/print/{doctype}/{id}", data_transfer.print_document_view, methods=["GET"]),
        Route("/api/v1/codegen/{doctype}", codegen.codegen_api, methods=["GET"]),
        Route("/studio/codegen", codegen.codegen_page, methods=["GET"]),
        Route("/studio/reports", reports.query_report_page, methods=["GET"]),
        Route("/studio/reports", reports.run_query_report_page, methods=["POST"]),
        Route("/api/v1/reports/query", reports.query_report_api, methods=["POST"]),
        Route("/studio/doctypes/{doctype}/export", codegen.codegen_page, methods=["GET"]),
        Route("/api/v1/openapi.json", discovery.openapi_json, methods=["GET"]),
        Route("/api/v1/files/upload", files.upload_file, methods=["POST"]),
        Route("/api/v1/files/{visibility}/{filename}", files.download_file,
              methods=["GET"]),
        # --- desk ---------------------------------------------------------
        Route("/", desk.dashboard, methods=["GET"]),
        Route("/records", desk.records_list, methods=["GET"]),
        Route("/records/{doctype}/new", desk.record_new, methods=["GET"]),
        Route("/records/{doctype}/new/client", desk.record_new_client,
              methods=["GET"]),
        Route("/records/{doctype}/{docname}/edit", desk.record_edit,
              methods=["GET"]),
        Route("/records/{doctype}/{docname}/edit/client",
              desk.record_edit_client, methods=["GET"]),
        Route("/records/{doctype}/{docname}/client",
              desk.record_detail_client, methods=["GET"]),
        Route("/records/{doctype}", desk.records_list, methods=["GET"]),
        Route("/records/{doctype}/client", desk.records_list_client,
              methods=["GET"]),
        Route("/records/{doctype}/{docname}", desk.record_detail,
              methods=["GET"]),
        Route("/api/v1/records/{doctype}", desk.record_json, methods=["GET"]),
        Route("/api/v1/records/{doctype}/{docname}", desk.record_json,
              methods=["GET"]),
        # --- Studio / metadata authoring projection -----------------------
        Route("/studio/apps", studio.apps_modules_page,
              methods=["GET"]),
        Route("/api/v1/studio/apps", studio.apps_modules_json,
              methods=["GET"]),
        Route("/api/v1/studio/apps", studio.mutate_apps_modules,
              methods=["POST"]),
        Route("/api/v1/studio/doctypes/scaffold", studio.scaffold_doctype_api,
              methods=["POST"]),
        Route("/studio/doctypes/new", studio.new_doctype_builder_page,
              methods=["GET"]),
        Route("/studio/doctypes/drafts/{draft_id}",
              studio.doctype_draft_builder_page, methods=["GET"]),
        Route("/studio/doctypes/{definition}", studio.doctype_builder_page,
              methods=["GET"]),
        Route("/studio/layout-preview", studio.doctype_layout_preview_page,
              methods=["GET"]),
        Route("/studio/permissions", studio.permission_matrix_page,
              methods=["GET"]),
        Route("/api/v1/studio/permissions", studio.permission_matrix_json,
              methods=["GET"]),
        Route("/api/v1/studio/permissions", studio.mutate_permission_matrix,
              methods=["POST"]),
        Route("/studio/workflows", studio.workflow_designer_page,
              methods=["GET"]),
        Route("/api/v1/studio/workflows", studio.workflow_designer_json,
              methods=["GET"]),
        Route("/api/v1/studio/workflows", studio.mutate_workflow_designer,
              methods=["POST"]),
        Route("/studio/users", studio.user_permissions_page,
              methods=["GET"]),
        Route("/api/v1/studio/users", studio.user_permissions_json,
              methods=["GET"]),
        Route("/api/v1/studio/users", studio.mutate_user_permissions,
              methods=["POST"]),
        Route("/studio/ops", studio.ops_console_page,
              methods=["GET"]),
        Route("/api/v1/studio/ops", studio.ops_console_json,
              methods=["GET"]),
        Route("/api/v1/studio/ops", studio.mutate_ops_console,
              methods=["POST"]),
        Route("/studio/print-formats", studio.print_format_builder_page,
              methods=["GET"]),
        Route("/api/v1/studio/print-formats", studio.print_formats_json,
              methods=["GET"]),
        Route("/api/v1/studio/print-formats", studio.mutate_print_formats,
              methods=["POST"]),
        Route("/studio/registry", studio.parts_registry_page,
              methods=["GET"]),
        Route("/api/v1/studio/registry", studio.parts_registry_json,
              methods=["GET"]),
        Route("/api/v1/studio/registry", studio.mutate_parts_registry,
              methods=["POST"]),
        Route("/api/v1/studio/doctypes/drafts",
              studio.list_doctype_drafts, methods=["GET"]),
        Route("/api/v1/studio/doctypes/drafts/{draft_id}",
              studio.delete_doctype_draft, methods=["DELETE"]),
        Route("/api/v1/studio/doctypes/{definition}",
              studio.doctype_builder_json, methods=["GET"]),
        Route("/api/v1/studio/doctypes/{definition}/drafts",
              studio.save_doctype_draft, methods=["POST"]),
        Route("/api/v1/studio/doctypes/drafts",
              studio.save_new_doctype_draft, methods=["POST"]),
        Route("/api/v1/studio/doctypes/{definition}/preview",
              studio.preview_doctype_draft, methods=["POST"]),
        Route("/api/v1/studio/doctypes/{definition}/activate",
              studio.activate_doctype_draft, methods=["POST"]),
        Route("/api/v1/studio/doctypes/{definition}",
              studio.delete_site_doctype, methods=["DELETE"]),
        # --- read-only metadata API (section 21) ---------------------------
        Mount("/api/v1/meta", app=console.make_meta_api(cfg),
              name="meta_api"),
        # --- safe Web Console (section 43) ---------------------------------
        Route("/console", console.console_page, methods=["GET"]),
        Route("/health", console.public_health, methods=["GET"]),
        Route("/console/health", console.health_json, methods=["GET"]),
        Route("/console/status", console.status_json, methods=["GET"]),
        # --- static --------------------------------------------------------
        Mount("/static", StaticFiles(directory=str(desk.static_dir())),
              name="static"),
    ]
    middleware = [
        Middleware(SecurityHeadersMiddleware, production_mode=is_prod),
        Middleware(SiteHostMiddleware, identity=cfg.identity),
        Middleware(
            SessionMiddleware,
            secret_key=secret_key,
            session_cookie="galaxy_session",
            max_age=86400,
            same_site="lax",
            https_only=is_prod,
        ),
    ]
    app = Starlette(routes=routes, middleware=middleware)
    app.state.cfg = cfg
    try:
        from galaxy.app_runtime.hooks import discover_and_register_site_hooks

        discover_and_register_site_hooks(cfg)
    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "App hook discovery failed during startup for site %s",
            getattr(cfg, "site_key", "unknown"),
        )
    return app


async def _setup(request):
    """Shared request state: site config."""
    return site_context(request)


__all__ = ["_setup", "create_app"]
