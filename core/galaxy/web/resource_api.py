"""Authenticated V1 resource and Link-search HTTP contracts."""

from __future__ import annotations

import json
import secrets
import time as monotonic_time
import uuid
from collections.abc import Mapping
from datetime import date, datetime, time
from decimal import Decimal
from threading import Lock
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from galaxy.database import connect_site
from galaxy.document import (
    DocumentConflictError,
    DocumentContext,
    DocumentNotFoundError,
    DocumentPermissionError,
    DocumentService,
    DocumentStorageError,
    DocumentValidationError,
)
from galaxy.document.audit import PersistentAuditHook
from galaxy.document.policy import RoleBasedAuthorizationPolicy
from galaxy.model.lifecycle import LifecycleHookError
from galaxy.model.meta_service import MetaContext, MetaService
from galaxy.web.context import get_session_user
from galaxy.web.deskdata import PROTECTED_METADATA_DOCTYPES

CSRF_SESSION_KEY = "galaxy_csrf_token"
MAX_BODY_BYTES = 1_048_576
_RATE_WINDOW_SECONDS = 60.0
_RATE_LOCK = Lock()


class APIRequestError(ValueError):
    pass


def _request_id(request: Request) -> str:
    existing = getattr(request.state, "galaxy_request_id", None)
    if existing:
        return existing
    supplied = request.headers.get("x-request-id", "")
    if supplied and len(supplied) <= 100 and supplied.isascii():
        request_id = supplied
    else:
        request_id = uuid.uuid4().hex
    request.state.galaxy_request_id = request_id
    return request_id


def _jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list, set, frozenset)):
        return [_jsonable(item) for item in value]
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def _success(request: Request, data: Any, *, status_code: int = 200, **meta: Any):
    payload = {"success": True, "data": _jsonable(data), "request_id": _request_id(request)}
    payload.update(_jsonable(meta))
    return JSONResponse(payload, status_code=status_code)


def _error(request: Request, status: int, code: str, message: str):
    return JSONResponse({
        "success": False,
        "error": {"code": code, "message": message, "fields": {}},
        "request_id": _request_id(request),
    }, status_code=status)


def _csrf_token(request: Request) -> str:
    token = request.session.get(CSRF_SESSION_KEY)
    if not isinstance(token, str) or len(token) < 32:
        token = secrets.token_urlsafe(32)
        request.session[CSRF_SESSION_KEY] = token
    return token


def _guard(request: Request, *, mutate: bool = False) -> str | Response:
    user = get_session_user(request)
    bearer_auth = False
    token_scopes: str | None = None
    if not user:
        auth_header = request.headers.get("authorization") or ""
        if auth_header.startswith("Bearer "):
            raw_token = auth_header[7:].strip()
            from galaxy.core.api_tokens import token_allows_scope, verify_api_token_with_scopes

            conn = None
            try:
                conn = connect_site(request.app.state.cfg)
                info = verify_api_token_with_scopes(conn, raw_token)
                if info:
                    user = info["user_name"]
                    token_scopes = info["scopes"]
                    bearer_auth = True
            except Exception:
                user = None
            finally:
                if conn is not None:
                    conn.close()
    if not user:
        return _error(request, 401, "UNAUTHENTICATED", "Authentication is required.")
    if bearer_auth:
        from galaxy.core.api_tokens import token_allows_scope

        required_scope = "write" if mutate else "read"
        if not token_allows_scope(token_scopes, required_scope):
            return _error(
                request,
                403,
                "INSUFFICIENT_SCOPE",
                f"API token lacks required '{required_scope}' scope.",
            )
    rate_error = _rate_limit(request, user, limit=120 if mutate else 300)
    if rate_error is not None:
        return rate_error
    if mutate and not bearer_auth:
        expected = request.session.get(CSRF_SESSION_KEY)
        supplied = request.headers.get("x-csrf-token")
        if not isinstance(expected, str) or not isinstance(supplied, str) or not secrets.compare_digest(
            expected, supplied
        ):
            return _error(request, 403, "CSRF_FAILED", "A valid CSRF token is required.")
    return user


def _rate_limit(request: Request, user: str, *, limit: int) -> Response | None:
    now = monotonic_time.monotonic()
    client = request.client.host if request.client else "unknown"
    key = (
        request.app.state.cfg.identity.fingerprint,
        user,
        client,
        request.method in {"POST", "PATCH", "DELETE"},
    )
    with _RATE_LOCK:
        buckets = getattr(request.app.state, "resource_api_rates", None)
        if buckets is None:
            buckets = {}
            request.app.state.resource_api_rates = buckets
        cutoff = now - _RATE_WINDOW_SECONDS
        bucket = [stamp for stamp in buckets.get(key, ()) if stamp > cutoff]
        if len(bucket) >= limit:
            buckets[key] = bucket
            return _error(request, 429, "RATE_LIMITED", "API rate limit exceeded.")
        bucket.append(now)
        buckets[key] = bucket
        if len(buckets) > 10_000:
            for stale_key in list(buckets):
                if not any(stamp > cutoff for stamp in buckets[stale_key]):
                    del buckets[stale_key]
    return None


def _context(request: Request, user: str) -> DocumentContext:
    return DocumentContext(
        request.app.state.cfg.identity.site_key,
        request.app.state.cfg.identity.fingerprint,
        principal=user,
        request_id=_request_id(request),
        system=user == "Administrator",
    )


async def _body(request: Request) -> Mapping[str, Any]:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise APIRequestError("Content-Type must be application/json")
    length = request.headers.get("content-length")
    if length:
        try:
            if int(length) > MAX_BODY_BYTES:
                raise APIRequestError("request body is too large")
        except ValueError as exc:
            raise APIRequestError("invalid Content-Length") from exc
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise APIRequestError("request body is too large")
    try:
        value = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise APIRequestError("request body must be valid JSON") from exc
    if not isinstance(value, Mapping):
        raise APIRequestError("request body must be a JSON object")
    return value


def _doctype(request: Request) -> str:
    value = request.path_params.get("doctype") or request.query_params.get("doctype")
    if not isinstance(value, str) or not value or len(value) > 140 or any(ord(char) < 32 for char in value):
        raise APIRequestError("doctype is required and must be at most 140 characters")
    return value


def _one_query(request: Request, name: str) -> str | None:
    values = request.query_params.getlist(name)
    if len(values) > 1:
        raise APIRequestError(f"query parameter {name!r} may only be supplied once")
    return values[0] if values else None


def _bounded_int(raw: str | None, name: str, default: int, low: int, high: int) -> int:
    try:
        value = default if raw is None else int(raw)
    except ValueError as exc:
        raise APIRequestError(f"{name} must be an integer") from exc
    if not low <= value <= high:
        raise APIRequestError(f"{name} must be between {low} and {high}")
    return value


def _selected_fields(request: Request, service: DocumentService, context: DocumentContext, doctype: str):
    raw = _one_query(request, "fields")
    if raw is None:
        return None
    names = [name.strip() for name in raw.split(",") if name.strip()]
    if not names or len(names) > 50 or len(names) != len(set(names)):
        raise APIRequestError("fields must contain 1 to 50 unique field names")
    bundle = service.meta_service.get_meta(
        MetaContext(
            context.site, context.fingerprint, principal=context.principal
        ),
        doctype,
    )
    from galaxy.core.decorators import resolve_allowed_api_fields

    readable = set(service.policy.readable_fields(context, bundle))
    api_allowed = set(resolve_allowed_api_fields(bundle, "list"))
    effective = readable & api_allowed
    unknown = [name for name in names if name not in effective or name not in bundle.field_map]
    if unknown:
        raise APIRequestError(f"unknown or unreadable fields: {unknown}")
    return names


def _project(data: Mapping[str, Any], fields: list[str] | None):
    return dict(data) if fields is None else {name: data.get(name) for name in fields}


def _list_query(request: Request) -> dict[str, Any]:
    allowed = {"fields", "filters", "sort", "order", "limit", "offset"}
    unknown = set(request.query_params) - allowed
    if unknown:
        raise APIRequestError(f"unknown query parameters: {sorted(unknown)}")
    raw_filters = _one_query(request, "filters")
    if raw_filters is None:
        filters = {}
    else:
        if len(raw_filters) > 4096:
            raise APIRequestError("filters is too long")
        try:
            filters = json.loads(raw_filters)
        except json.JSONDecodeError as exc:
            raise APIRequestError("filters must be a JSON object") from exc
        if not isinstance(filters, Mapping) or len(filters) > 20:
            raise APIRequestError("filters must be a JSON object with at most 20 fields")
        _allowed_ops = {"=", "!=", ">", ">=", "<", "<=", "like", "ilike", "in", "not in", "between"}
        for name, value in filters.items():
            if not isinstance(name, str) or isinstance(value, dict):
                raise APIRequestError("filters must map field names to scalar or [op, value] pairs")
            if isinstance(value, list):
                if len(value) != 2 or not isinstance(value[0], str) or value[0].strip().lower() not in _allowed_ops:
                    raise APIRequestError(f"unsupported filter operator for field '{name}'")
    sort = _one_query(request, "sort")
    order = (_one_query(request, "order") or "asc").lower()
    if sort is not None and (not sort or len(sort) > 128):
        raise APIRequestError("sort field is invalid")
    if order not in {"asc", "desc"}:
        raise APIRequestError("order must be 'asc' or 'desc'")
    return {
        "filters": filters,
        "sort": sort,
        "order": order,
        "limit": _bounded_int(_one_query(request, "limit"), "limit", 20, 1, 100),
        "offset": _bounded_int(_one_query(request, "offset"), "offset", 0, 0, 100_000),
    }


class _PooledConnProxy:
    """Thin proxy returning borrowed psycopg connection back to SiteConnectionPool on .close()."""

    def __init__(self, pool, conn):
        self._pool = pool
        self._conn = conn
        self._closed = False

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        if not self._closed:
            self._closed = True
            self._pool.release(self._conn)


def _services(request: Request):
    from galaxy.database.pool import get_site_pool

    cfg = request.app.state.cfg
    try:
        pool = get_site_pool(cfg)
        conn = _PooledConnProxy(pool, pool.acquire())
    except Exception:
        conn = connect_site(cfg)
    identity = cfg.identity
    meta = MetaService(conn, identity)
    service = DocumentService(
        conn,
        identity,
        meta,
        policy=RoleBasedAuthorizationPolicy(conn),
        audit=PersistentAuditHook(conn, site_key=identity.site_key),
    )
    return conn, meta, service


def _known(meta: MetaService, context: DocumentContext, doctype: str):
    try:
        return meta.get_meta(
            MetaContext(
                context.site,
                context.fingerprint,
                principal=context.principal,
            ),
            doctype,
        )
    except KeyError as exc:
        raise DocumentNotFoundError(f"unknown doctype: {doctype}") from exc


async def auth_me(request: Request):
    guarded = _guard(request)
    if isinstance(guarded, Response):
        return guarded
    return _success(request, {
        "user": guarded,
        "is_administrator": guarded == "Administrator",
        "csrf_token": _csrf_token(request),
    })


async def resource_collection(request: Request):
    guarded = _guard(request, mutate=request.method == "POST")
    if isinstance(guarded, Response):
        return guarded
    context = _context(request, guarded)
    conn = None
    try:
        doctype = _doctype(request)
        conn, meta, service = _services(request)
        _known(meta, context, doctype)
        if request.method == "GET":
            query = _list_query(request)
            fields = _selected_fields(request, service, context, doctype)
            result = service.list(context, doctype, query)
            return _success(
                request, [_project(item.data, fields) for item in result.items],
                total=result.total, limit=result.limit, offset=result.offset,
            )
        body = await _body(request)
        if set(body) != {"data"} or not isinstance(body["data"], Mapping):
            raise APIRequestError("create body must contain only a 'data' object")
        document = service.create(context, doctype, body["data"])
        conn.commit()
        return _success(request, document.data, status_code=201)
    except Exception as exc:
        if conn is not None:
            conn.rollback()
        return _exception_response(request, exc)
    finally:
        if conn is not None:
            conn.close()


async def resource_item(request: Request):
    guarded = _guard(request, mutate=request.method in {"PATCH", "DELETE"})
    if isinstance(guarded, Response):
        return guarded
    context = _context(request, guarded)
    conn = None
    try:
        doctype = _doctype(request)
        identity = request.path_params["id"]
        if not identity or len(identity) > 200:
            raise APIRequestError("resource id is invalid")
        conn, meta, service = _services(request)
        _known(meta, context, doctype)
        if request.method == "GET":
            unknown = set(request.query_params) - {"fields"}
            if unknown:
                raise APIRequestError(f"unknown query parameters: {sorted(unknown)}")
            fields = _selected_fields(request, service, context, doctype)
            return _success(request, _project(service.get(context, doctype, identity).data, fields))
        if request.method == "PATCH":
            body = await _body(request)
            if set(body) != {"data", "expected_revision"} or not isinstance(body["data"], Mapping):
                raise APIRequestError("patch body requires 'data' and 'expected_revision'")
            revision = body["expected_revision"]
            if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
                raise APIRequestError("expected_revision must be a positive integer")
            document = service.update(
                context, doctype, identity, body["data"], expected_revision=revision
            )
            conn.commit()
            return _success(request, document.data)
        if request.query_params:
            raise APIRequestError("delete does not accept query parameters")
        if doctype in PROTECTED_METADATA_DOCTYPES:
            raise DocumentPermissionError(
                "Installed metadata cannot be deleted through the resource API. "
                "DocType removal requires a Class C migration preview and is not yet supported."
            )
        service.delete(context, doctype, identity)
        conn.commit()
        return Response(status_code=204)
    except Exception as exc:
        if conn is not None:
            conn.rollback()
        return _exception_response(request, exc)
    finally:
        if conn is not None:
            conn.close()


async def link_search(request: Request):
    guarded = _guard(request)
    if isinstance(guarded, Response):
        return guarded
    context = _context(request, guarded)
    conn = None
    try:
        allowed = {"doctype", "text", "limit", "source_doctype", "fieldname", "dynamic_target"}
        unknown = set(request.query_params) - allowed
        if unknown:
            raise APIRequestError(f"unknown query parameters: {sorted(unknown)}")
        doctype = _doctype(request)
        text = _one_query(request, "text") or ""
        if len(text) > 100:
            raise APIRequestError("text must be at most 100 characters")
        limit = _bounded_int(_one_query(request, "limit"), "limit", 20, 1, 50)
        conn, meta, service = _services(request)
        _known(meta, context, doctype)
        source_doctype = _one_query(request, "source_doctype")
        fieldname = _one_query(request, "fieldname")
        dynamic_target = _one_query(request, "dynamic_target")
        if bool(source_doctype) != bool(fieldname):
            raise APIRequestError("source_doctype and fieldname must be supplied together")
        if source_doctype and fieldname:
            source = _known(meta, context, source_doctype)
            field = source.field_map.get(fieldname)
            if field is None or field.fieldtype not in {"Link", "Dynamic Link"}:
                raise APIRequestError("fieldname must identify a Link or Dynamic Link field")
            if field.fieldtype == "Link":
                if dynamic_target is not None or (field.relation_target or field.options) != doctype:
                    raise APIRequestError("doctype does not match the Link field target")
            elif dynamic_target != doctype:
                raise APIRequestError("Dynamic Link search requires dynamic_target matching doctype")
        elif dynamic_target is not None:
            raise APIRequestError("dynamic_target requires source_doctype and fieldname")
        return _success(request, service.search_links(context, doctype, text, limit))
    except Exception as exc:
        return _exception_response(request, exc)
    finally:
        if conn is not None:
            conn.close()


async def unsupported_action(request: Request):
    guarded = _guard(request, mutate=True)
    if isinstance(guarded, Response):
        return guarded
    action = (request.path_params.get("action") or "").strip().lower()
    if action not in {"submit", "cancel", "amend"}:
        return _error(request, 404, "ACTION_NOT_FOUND", f"Unsupported resource action: {action!r}")

    from galaxy.core.lifecycle_actions import LifecycleTransitionError

    doctype = _doctype(request)
    identity = request.path_params.get("id") or request.path_params.get("docname") or ""
    if not identity or len(identity) > 255 or any(ord(char) < 32 for char in identity):
        return _error(request, 400, "INVALID_REQUEST", "resource id is invalid")
    context = _context(request, guarded)
    conn = None
    try:
        conn, meta, service = _services(request)
        _known(meta, context, doctype)
        if action == "submit":
            updated = service.submit(context, doctype, identity)
            conn.commit()
            return _success(request, {"action": "submit", "document": updated.to_dict()})
        if action == "cancel":
            updated = service.cancel(context, doctype, identity)
            conn.commit()
            return _success(request, {"action": "cancel", "document": updated.to_dict()})
        amend_res = service.amend(context, doctype, identity)
        conn.commit()
        if isinstance(amend_res, dict) and "document" in amend_res:
            return _success(request, amend_res)
        return _success(request, {"action": "amend", "draft_seed": amend_res})
    except LifecycleTransitionError as exc:
        if conn is not None:
            conn.rollback()
        return _error(request, 422, "LIFECYCLE_VALIDATION_ERROR", str(exc))
    except Exception as exc:
        if conn is not None:
            conn.rollback()
        return _exception_response(request, exc)
    finally:
        if conn is not None:
            conn.close()


def _exception_response(request: Request, exc: Exception):
    if isinstance(exc, APIRequestError):
        return _error(request, 400, "INVALID_REQUEST", str(exc))
    if isinstance(exc, DocumentNotFoundError):
        return _error(request, 404, "NOT_FOUND", str(exc))
    if isinstance(exc, DocumentPermissionError):
        return _error(request, 403, "FORBIDDEN", str(exc))
    if isinstance(exc, DocumentConflictError):
        return _error(request, 409, "REVISION_CONFLICT", str(exc))
    if isinstance(exc, LifecycleHookError):
        return _error(request, 422, "LIFECYCLE_VALIDATION_ERROR", str(exc))
    if isinstance(exc, DocumentValidationError):
        return _error(request, 422, "FIELD_VALIDATION_ERROR", str(exc))
    if isinstance(exc, DocumentStorageError):
        return _error(request, 404, "NOT_FOUND", "Resource storage is unavailable.")
    sqlstate = getattr(exc, "sqlstate", None) or getattr(getattr(exc, "__cause__", None), "sqlstate", None)
    if sqlstate == "23505" or exc.__class__.__name__ == "UniqueViolation":
        return _error(request, 409, "DUPLICATE_NAME", "A record with this name already exists.")
    _record_error_log(request, exc)
    return _error(request, 500, "INTERNAL_ERROR", "The request could not be completed.")


def _record_error_log(request: Request, exc: Exception) -> None:
    """Best-effort persist unhandled exceptions to __Error Log (CORE-22)."""
    import traceback as _tb

    cfg = getattr(getattr(request, "app", None), "state", None)
    cfg = getattr(cfg, "cfg", None)
    if cfg is None:
        return
    conn = None
    try:
        conn = connect_site(cfg)
        eid = uuid.uuid4().hex
        req_id = _request_id(request)
        principal = get_session_user(request) or "Guest"
        conn.execute(
            'INSERT INTO "__Error Log" (id, name, request_id, method, path, principal, error_type, message, traceback) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                str(uuid.uuid4()),
                f"ERR-{eid[:12]}",
                req_id,
                getattr(request, "method", None),
                str(getattr(getattr(request, "url", None), "path", ""))[:500],
                principal,
                exc.__class__.__name__[:140],
                str(exc)[:2000],
                "".join(_tb.format_exception(type(exc), exc, exc.__traceback__))[:10000],
            ),
        )
        conn.commit()
    except Exception:
        pass
    finally:
        if conn is not None:
            conn.close()
