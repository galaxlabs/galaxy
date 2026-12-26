"""Galaxy Desk + Web Console (Foundation sections 22, 43).

A live web site: Galaxy Desk (Home / Records) and a safe operations
Web Console (health, metadata, migrations).  All routes are read-only
except auth (login/logout) and the Administrator bootstrap.
"""

from __future__ import annotations

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from galaxy.config import SiteConfig
from galaxy.web import auth, console, desk, resource_api, setup, studio
from galaxy.web.context import SiteHostMiddleware, site_context


def create_app(cfg: SiteConfig, *, secret_key: str = "dev-secret") -> Starlette:
    """Build the Starlette app for one site (section 45: shared services)."""
    routes = [
        # --- auth ---------------------------------------------------------
        Route("/login", auth.login_page, methods=["GET"]),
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
        Route("/api/v1/action/{doctype}/{id}/{action}",
              resource_api.unsupported_action, methods=["POST"]),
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
        Middleware(SiteHostMiddleware, identity=cfg.identity),
        Middleware(SessionMiddleware, secret_key=secret_key,
                   session_cookie="galaxy_session", max_age=86400),
    ]
    app = Starlette(routes=routes, middleware=middleware)
    app.state.cfg = cfg
    return app


async def _setup(request):
    """Shared request state: site config."""
    return site_context(request)


__all__ = ["_setup", "create_app"]
