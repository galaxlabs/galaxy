"""Permission-scoped Global Search API: GET /api/v1/search?q=... (CORE-23)."""

from __future__ import annotations

from starlette.requests import Request
from starlette.responses import Response

from galaxy.web.resource_api import _context, _error, _guard, _services, _success


async def global_search(request: Request) -> Response:
    guarded = _guard(request, mutate=False)
    if isinstance(guarded, Response):
        return guarded
    q = (request.query_params.get("q") or "").strip()
    if len(q) < 2:
        return _success(request, {"query": q, "results": []})
    if len(q) > 100:
        return _error(request, 400, "INVALID_REQUEST", "Search query must be at most 100 characters.")
    try:
        per_type_limit = max(1, min(int(request.query_params.get("limit") or 5), 20))
    except (TypeError, ValueError):
        per_type_limit = 5

    context = _context(request, guarded)
    conn = None
    try:
        conn, meta, service = _services(request)
        results = []
        for bundle in meta.list_meta():
            if bundle.doctype.startswith("__") or bundle.doctype_properties.get("is_child"):
                continue
            try:
                if not service.policy.authorize(context, "read", bundle):
                    continue
                hits = service.search_links(context, bundle.doctype, text=q, limit=per_type_limit)
                for hit in hits:
                    rec_name = hit.get("value") or hit.get("name")
                    if not rec_name:
                        continue
                    from urllib.parse import quote

                    results.append({
                        "doctype": bundle.doctype,
                        "name": rec_name,
                        "label": hit.get("label") or rec_name,
                        "url": f"/records/{quote(bundle.doctype, safe='')}/{quote(str(rec_name), safe='')}",
                    })
                    if len(results) >= 50:
                        break
            except Exception:
                continue
            if len(results) >= 50:
                break
        return _success(request, {"query": q, "results": results})
    except Exception as exc:
        from galaxy.web.resource_api import _exception_response

        return _exception_response(request, exc)
    finally:
        if conn is not None:
            conn.close()
