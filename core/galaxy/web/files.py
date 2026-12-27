"""Authenticated multipart file upload and safe serving for Attach fields."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import re
import secrets
import uuid
from pathlib import Path

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response

from galaxy.web.context import get_session_user

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB
CSRF_SESSION_KEY = "galaxy_csrf_token"

_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_FORCE_DOWNLOAD_EXTS = frozenset({
    ".html", ".htm", ".xhtml", ".svg", ".xml", ".js", ".mjs", ".css",
})
_BLOCKED_EXTS = frozenset({
    ".exe", ".bat", ".cmd", ".sh", ".ps1", ".dll", ".so", ".php", ".py",
})


def _site_files_root(request: Request, visibility: str) -> Path:
    cfg = request.app.state.cfg
    base = getattr(cfg, "site_dir", None)
    if base is None:
        base = Path.cwd() / "sites" / cfg.identity.site_key
    root = Path(base) / visibility / "files"
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def sanitize_filename(raw_name: str) -> str:
    leaf = Path(raw_name or "file").name.strip()
    cleaned = _SAFE_NAME_RE.sub("_", leaf).strip("._")
    if not cleaned:
        cleaned = "file"
    if len(cleaned) > 120:
        stem = Path(cleaned).stem[:80]
        suffix = Path(cleaned).suffix[:20]
        cleaned = f"{stem}{suffix}"
    return cleaned


async def upload_file(request: Request) -> Response:
    user = get_session_user(request)
    if not user:
        return JSONResponse(
            {"success": False, "error": {"code": "UNAUTHENTICATED", "message": "Login required."}},
            status_code=401,
        )
    expected = request.session.get(CSRF_SESSION_KEY)
    supplied = request.headers.get("x-csrf-token")
    if not isinstance(expected, str) or not isinstance(supplied, str) or not secrets.compare_digest(
        expected, supplied
    ):
        return JSONResponse(
            {"success": False, "error": {"code": "CSRF_FAILED", "message": "Invalid CSRF token."}},
            status_code=403,
        )

    form = await request.form()
    upload = form.get("file")
    if upload is None or not hasattr(upload, "read"):
        return JSONResponse(
            {"success": False, "error": {"code": "INVALID_REQUEST", "message": "Multipart 'file' field is required."}},
            status_code=400,
        )

    visibility = str(form.get("visibility") or "private").strip().lower()
    if visibility not in {"private", "public"}:
        return JSONResponse(
            {"success": False, "error": {"code": "INVALID_REQUEST", "message": "visibility must be 'private' or 'public'."}},
            status_code=400,
        )

    original_name = sanitize_filename(getattr(upload, "filename", "file"))
    ext = Path(original_name).suffix.lower()
    if ext in _BLOCKED_EXTS:
        return JSONResponse(
            {"success": False, "error": {"code": "BLOCKED_FILE_TYPE", "message": f"File type {ext!r} is not allowed."}},
            status_code=400,
        )

    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        return JSONResponse(
            {"success": False, "error": {"code": "FILE_TOO_LARGE", "message": "File exceeds 25 MB limit."}},
            status_code=413,
        )

    sha256 = hashlib.sha256(data).hexdigest()
    stored_name = f"{uuid.uuid4().hex[:12]}_{original_name}"
    target_dir = _site_files_root(request, visibility)
    target_path = (target_dir / stored_name).resolve()
    if target_dir not in target_path.parents:
        return JSONResponse(
            {"success": False, "error": {"code": "INVALID_PATH", "message": "Invalid storage path."}},
            status_code=400,
        )
    target_path.write_bytes(data)
    meta_payload = {"uploaded_by": user, "visibility": visibility}
    ref_doctype = str(form.get("doctype") or "").strip()
    ref_record = str(form.get("record_name") or "").strip()
    if ref_doctype and ref_record:
        meta_payload["doctype"] = ref_doctype
        meta_payload["record_name"] = ref_record
    meta_path = (target_dir / f"{stored_name}.meta.json").resolve()
    if target_dir in meta_path.parents:
        meta_path.write_text(json.dumps(meta_payload), encoding="utf-8")

    return JSONResponse(
        {
            "success": True,
            "data": {
                "filename": stored_name,
                "original_filename": original_name,
                "visibility": visibility,
                "size": len(data),
                "sha256": sha256,
                "content_type": getattr(upload, "content_type", None)
                or mimetypes.guess_type(original_name)[0]
                or "application/octet-stream",
                "url": f"/api/v1/files/{visibility}/{stored_name}",
                "uploaded_by": user,
            },
        },
        status_code=201,
    )


async def download_file(request: Request) -> Response:
    visibility = request.path_params.get("visibility", "")
    filename = request.path_params.get("filename", "")
    if visibility not in {"private", "public"}:
        return JSONResponse({"success": False, "error": {"code": "NOT_FOUND"}}, status_code=404)
    if visibility == "private" and not get_session_user(request):
        return JSONResponse(
            {"success": False, "error": {"code": "UNAUTHENTICATED", "message": "Login required."}},
            status_code=401,
        )
    if not filename or "/" in filename or "\\" in filename or ".." in filename or filename.endswith(".meta.json"):
        return JSONResponse({"success": False, "error": {"code": "INVALID_PATH"}}, status_code=400)

    target_dir = _site_files_root(request, visibility)
    target_path = (target_dir / filename).resolve()
    if target_dir not in target_path.parents or not target_path.is_file():
        return JSONResponse({"success": False, "error": {"code": "NOT_FOUND"}}, status_code=404)

    if visibility == "private":
        viewer = get_session_user(request)
        meta_path = (target_dir / f"{filename}.meta.json").resolve()
        if viewer != "Administrator":
            if not meta_path.is_file():
                return JSONResponse(
                    {"success": False, "error": {"code": "FORBIDDEN", "message": "Access denied."}},
                    status_code=403,
                )
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                owner = meta.get("uploaded_by")
                allowed = bool(owner and viewer == owner)
                if not allowed and meta.get("doctype") and meta.get("record_name"):
                    from galaxy.web.resource_api import _context, _services

                    conn = None
                    try:
                        conn, _meta, service = _services(request)
                        ctx = _context(request, viewer)
                        service.get(ctx, str(meta["doctype"]), str(meta["record_name"]))
                        allowed = True
                    except Exception:
                        allowed = False
                    finally:
                        if conn is not None:
                            conn.close()
                if not allowed:
                    return JSONResponse(
                        {"success": False, "error": {"code": "FORBIDDEN", "message": "Access denied."}},
                        status_code=403,
                    )
            except (json.JSONDecodeError, OSError):
                return JSONResponse(
                    {"success": False, "error": {"code": "FORBIDDEN", "message": "Access denied."}},
                    status_code=403,
                )

    ext = target_path.suffix.lower()
    headers = {"X-Content-Type-Options": "nosniff"}
    media_type = mimetypes.guess_type(target_path.name)[0] or "application/octet-stream"
    if ext in _FORCE_DOWNLOAD_EXTS:
        headers["Content-Disposition"] = f'attachment; filename="{target_path.name}"'
        media_type = "application/octet-stream"
    return FileResponse(str(target_path), media_type=media_type, headers=headers)
