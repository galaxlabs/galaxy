"""Self-describing OpenAPI 3.1 discovery endpoint (inspired by Frappe v16 api/discovery.py)."""

from __future__ import annotations

from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

import galaxy
from galaxy.core.decorators import resolve_allowed_api_fields
from galaxy.database import connect_site
from galaxy.model.meta_service import MetaService
from galaxy.web.context import get_session_user

_FIELDTYPE_TO_JSON_SCHEMA: dict[str, dict[str, Any]] = {
    "Data": {"type": "string"},
    "Small Text": {"type": "string"},
    "Long Text": {"type": "string"},
    "Text": {"type": "string"},
    "Markdown": {"type": "string"},
    "Code": {"type": "string"},
    "Email": {"type": "string", "format": "email"},
    "Phone": {"type": "string"},
    "URL": {"type": "string", "format": "uri"},
    "Color": {"type": "string"},
    "Select": {"type": "string"},
    "Link": {"type": "string"},
    "Dynamic Link": {"type": "string"},
    "Attach": {"type": "string"},
    "Attach Image": {"type": "string"},
    "Int": {"type": "integer"},
    "BigInt": {"type": "integer"},
    "Rating": {"type": "integer"},
    "Duration": {"type": "integer"},
    "Float": {"type": "number"},
    "Decimal": {"type": "number"},
    "Currency": {"type": "number"},
    "Percent": {"type": "number"},
    "Check": {"type": "boolean"},
    "Date": {"type": "string", "format": "date"},
    "Time": {"type": "string", "format": "time"},
    "Datetime": {"type": "string", "format": "date-time"},
    "JSON": {"type": "object"},
    "Multi Select": {"type": "array", "items": {"type": "string"}},
    "Table": {"type": "array", "items": {"type": "object"}},
    "Table MultiSelect": {"type": "array", "items": {"type": "object"}},
}


def build_openapi_spec(meta: MetaService, *, site_name: str) -> dict[str, Any]:
    """Generate an OpenAPI 3.1 document from compiled site metadata.

    Strictly omits ``sensitive``, ``hidden``, and layout-only fields.
    """
    paths: dict[str, Any] = {
        "/api/v1/auth/me": {
            "get": {
                "summary": "Current authenticated session and CSRF token",
                "tags": ["Auth"],
                "responses": {"200": {"description": "OK"}, "401": {"description": "Unauthenticated"}},
            }
        },
        "/api/v1/files/upload": {
            "post": {
                "summary": "Upload a multipart file (private or public)",
                "tags": ["Files"],
                "responses": {
                    "201": {"description": "Uploaded"},
                    "400": {"description": "Invalid or blocked file type"},
                    "401": {"description": "Unauthenticated"},
                    "403": {"description": "CSRF failed"},
                    "413": {"description": "File too large"},
                },
            }
        },
    }
    schemas: dict[str, Any] = {}

    for bundle in meta.list_meta():
        if bundle.is_child or bundle.is_single:
            continue
        props: dict[str, Any] = {}
        required: list[str] = []
        allowed_get = set(resolve_allowed_api_fields(bundle, "get"))
        allowed_list = resolve_allowed_api_fields(bundle, "list")
        allowed_post = resolve_allowed_api_fields(bundle, "post")
        allowed_patch = resolve_allowed_api_fields(bundle, "patch")
        for field in bundle.fields:
            if field.fieldname not in allowed_get:
                continue
            schema = dict(_FIELDTYPE_TO_JSON_SCHEMA.get(field.fieldtype, {"type": "string"}))
            if field.label:
                schema["title"] = field.label
            if field.fieldtype == "Select" and field.options:
                opts = [o.strip() for o in str(field.options).splitlines() if o.strip()]
                if opts:
                    schema["enum"] = opts
            props[field.fieldname] = schema
            if field.required:
                required.append(field.fieldname)

        schema_name = bundle.doctype.replace(" ", "_")
        obj_schema: dict[str, Any] = {
            "type": "object",
            "properties": props,
            "x-api-fields": {
                "get": sorted(allowed_get),
                "list": allowed_list,
                "post": allowed_post,
                "patch": allowed_patch,
            },
        }
        if required:
            obj_schema["required"] = required
        schemas[schema_name] = obj_schema

        col_path = f"/api/v1/resource/{bundle.doctype}"
        item_path = f"/api/v1/resource/{bundle.doctype}/{{id}}"
        tag = bundle.module or bundle.application or "Resources"
        ref = {"$ref": f"#/components/schemas/{schema_name}"}

        paths[col_path] = {
            "get": {
                "summary": f"List {bundle.doctype}",
                "tags": [tag],
                "responses": {"200": {"description": "OK"}, "403": {"description": "Forbidden"}},
            },
            "post": {
                "summary": f"Create {bundle.doctype}",
                "tags": [tag],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {"type": "object", "properties": {"data": ref}, "required": ["data"]}
                        }
                    },
                },
                "responses": {"201": {"description": "Created"}, "422": {"description": "Validation error"}},
            },
        }
        paths[item_path] = {
            "get": {
                "summary": f"Get {bundle.doctype}",
                "tags": [tag],
                "responses": {"200": {"description": "OK"}, "404": {"description": "Not found"}},
            },
            "patch": {
                "summary": f"Update {bundle.doctype}",
                "tags": [tag],
                "responses": {"200": {"description": "Updated"}, "409": {"description": "Revision conflict"}},
            },
            "delete": {
                "summary": f"Delete {bundle.doctype}",
                "tags": [tag],
                "responses": {"204": {"description": "Deleted"}, "403": {"description": "Forbidden"}},
            },
        }

    return {
        "openapi": "3.1.0",
        "info": {
            "title": f"Galaxy API — {site_name}",
            "version": galaxy.__version__,
        },
        "paths": paths,
        "components": {"schemas": schemas},
    }


async def openapi_json(request: Request) -> Response:
    user = get_session_user(request)
    if not user:
        return JSONResponse(
            {"success": False, "error": {"code": "UNAUTHENTICATED", "message": "Login required."}},
            status_code=401,
        )
    conn = connect_site(request.app.state.cfg)
    try:
        meta = MetaService(conn, request.app.state.cfg.identity)
        spec = build_openapi_spec(meta, site_name=request.app.state.cfg.site_name)
        return JSONResponse(spec, status_code=200)
    finally:
        conn.close()
