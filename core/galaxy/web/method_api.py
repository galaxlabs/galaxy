"""Whitelisted RPC endpoint: GET/POST /api/v1/method/{method_path} (CORE-09)."""

from __future__ import annotations

import inspect

from starlette.requests import Request
from starlette.responses import Response

from galaxy.core.decorators import resolve_whitelisted_method
from galaxy.web.resource_api import _body, _error, _guard, _success


async def invoke_method(request: Request) -> Response:
    method_path = (request.path_params.get("method_path") or "").strip("/")
    resolved = resolve_whitelisted_method(method_path)
    if resolved is None:
        return _error(request, 404, "METHOD_NOT_FOUND", f"Unknown whitelisted method: {method_path!r}")
    fn, spec = resolved
    http_method = request.method.upper()
    if http_method not in spec.methods:
        return _error(request, 405, "METHOD_NOT_ALLOWED", f"{method_path!r} does not allow {http_method}")
    user: str | None = None
    if not spec.allow_guest:
        guarded = _guard(request, mutate=(http_method != "GET"))
        if isinstance(guarded, Response):
            return guarded
        user = guarded
        if spec.permission == "admin" and user != "Administrator":
            return _error(request, 403, "FORBIDDEN", f"Method {method_path!r} requires admin permission.")
    try:
        kwargs = dict(request.query_params)
        if http_method != "GET":
            body = await _body(request)
            kwargs.update(dict(body))
        sig = inspect.signature(fn)
        if "context" in sig.parameters and "context" not in kwargs:
            kwargs["context"] = {"user": user, "method": http_method, "path": method_path}
        if "user" in sig.parameters and "user" not in kwargs:
            kwargs["user"] = user
        result = fn(**kwargs) if kwargs else fn()
        return _success(request, result)
    except TypeError as exc:
        return _error(request, 400, "INVALID_ARGUMENTS", str(exc))
    except Exception as exc:
        from galaxy.web.resource_api import _exception_response

        return _exception_response(request, exc)
