"""Authenticated, CSRF-protected Comments API backed by the Kernel v16 __Comment table."""

from __future__ import annotations

import uuid
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from galaxy.web.resource_api import _body, _context, _error, _guard, _known, _services, _success

MAX_COMMENT_LENGTH = 4000


def _serialize_comment(row: Any) -> dict[str, Any]:
    if isinstance(row, dict):
        d = dict(row)
    else:
        d = {
            "id": str(row[0]),
            "name": row[1],
            "reference_doctype": row[2],
            "reference_name": row[3],
            "comment_type": row[4],
            "content": row[5],
            "owner": row[6],
            "created_at": row[7],
        }
    if d.get("id") is not None:
        d["id"] = str(d["id"])
    if d.get("created_at") is not None and hasattr(d["created_at"], "isoformat"):
        d["created_at"] = d["created_at"].isoformat()
    return d


async def list_comments(request: Request) -> Response:
    guarded = _guard(request, mutate=False)
    if isinstance(guarded, Response):
        return guarded
    doctype = request.path_params.get("doctype") or ""
    identity = request.path_params.get("id") or ""
    context = _context(request, guarded)
    conn = None
    try:
        conn, meta, service = _services(request)
        _known(meta, context, doctype)
        # Verify caller can read the target document (enforces RBAC + if_owner + User Permission)
        service.get(context, doctype, identity)
        rows = conn.execute(
            'SELECT id::text AS id, name, reference_doctype, reference_name, '
            'comment_type, content, owner, created_at '
            'FROM "__Comment" '
            'WHERE reference_doctype = %s AND reference_name = %s AND is_deleted = FALSE '
            'ORDER BY created_at ASC LIMIT 200',
            (doctype, identity),
        ).fetchall()
        return _success(request, {"comments": [_serialize_comment(r) for r in rows]})
    except Exception as exc:
        from galaxy.web.resource_api import _exception_response

        return _exception_response(request, exc)
    finally:
        if conn is not None:
            conn.close()


async def create_comment(request: Request) -> Response:
    guarded = _guard(request, mutate=True)
    if isinstance(guarded, Response):
        return guarded
    doctype = request.path_params.get("doctype") or ""
    identity = request.path_params.get("id") or ""
    context = _context(request, guarded)
    conn = None
    try:
        body = await _body(request)
        content = str(body.get("content") or "").strip()
        if not content:
            return _error(request, 400, "INVALID_REQUEST", "Comment content is required.")
        if len(content) > MAX_COMMENT_LENGTH:
            return _error(request, 400, "INVALID_REQUEST", f"Comment must be at most {MAX_COMMENT_LENGTH} characters.")
        comment_type = str(body.get("comment_type") or "comment").strip().lower()
        if comment_type not in {"comment", "note", "info"}:
            comment_type = "comment"

        conn, meta, service = _services(request)
        _known(meta, context, doctype)
        service.get(context, doctype, identity)

        cid = str(uuid.uuid4())
        row = conn.execute(
            'INSERT INTO "__Comment" (id, name, reference_doctype, reference_name, comment_type, content, owner) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s) '
            'RETURNING id::text AS id, name, reference_doctype, reference_name, comment_type, content, owner, created_at',
            (cid, cid, doctype, identity, comment_type, content, context.principal),
        ).fetchone()
        conn.commit()
        return _success(request, {"comment": _serialize_comment(row)}, status_code=201)
    except Exception as exc:
        if conn is not None:
            conn.rollback()
        from galaxy.web.resource_api import _exception_response

        return _exception_response(request, exc)
    finally:
        if conn is not None:
            conn.close()


async def delete_comment(request: Request) -> Response:
    guarded = _guard(request, mutate=True)
    if isinstance(guarded, Response):
        return guarded
    comment_id = request.path_params.get("comment_id") or ""
    context = _context(request, guarded)
    conn = None
    try:
        conn, _meta, _service = _services(request)
        row = conn.execute(
            'SELECT owner FROM "__Comment" WHERE id::text = %s AND is_deleted = FALSE',
            (comment_id,),
        ).fetchone()
        if not row:
            return _error(request, 404, "NOT_FOUND", "Comment not found.")
        owner = row["owner"] if isinstance(row, dict) else row[0]
        if context.principal != "Administrator" and owner != context.principal:
            return _error(request, 403, "FORBIDDEN", "Only the comment author or Administrator can delete this comment.")
        conn.execute(
            'UPDATE "__Comment" SET is_deleted = TRUE, modified_at = now() WHERE id::text = %s',
            (comment_id,),
        )
        conn.commit()
        return JSONResponse({"success": True, "data": {"deleted": comment_id}})
    except Exception as exc:
        if conn is not None:
            conn.rollback()
        from galaxy.web.resource_api import _exception_response

        return _exception_response(request, exc)
    finally:
        if conn is not None:
            conn.close()
