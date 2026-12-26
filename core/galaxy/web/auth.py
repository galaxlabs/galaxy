"""Authentication for the live site (sections 5.2, 46-47).

Administrator account is seeded at first bootstrap with a bcrypt hash;
login passwords are never retrievable (FD014).
"""

from __future__ import annotations

import secrets
import uuid

from starlette.requests import Request
from starlette.responses import RedirectResponse

from galaxy.config import SiteConfig
from galaxy.core.runtime_services import (
    AuditService,
    EventOutboxService,
    SessionService,
)
from galaxy.database import connect_site
from galaxy.web.context import (
    SESSION_KEY,
    SESSION_TOKEN_KEY,
    db_conn,
    get_session_user,
    hash_password,
    verify_password,
)
from galaxy.web.resource_api import CSRF_SESSION_KEY
from galaxy.web.templating import render

MIN_PASSWORD_LENGTH = 8


def require_login(request: Request):
    """Redirect to /login if not authenticated."""
    if get_session_user(request):
        return None
    return RedirectResponse("/login", status_code=303)


def seed_administrator(cfg: SiteConfig, password: str | None = None) -> str:
    """Create the Administrator user with a bcrypt hash.  Returns the
    (generated) password so the CLI can show it once (section 49)."""
    conn = db_conn(cfg)
    try:
        row = conn.execute(
            'SELECT 1 FROM "__User" WHERE name = %s', ("Administrator",)
        ).fetchone()
        if row:
            return "Administrator already exists"
        password = password or secrets.token_urlsafe(12)
        conn.execute(
            'INSERT INTO "__User" (id, name, password_hash, enabled, '
            "is_administrator, created_at, modified_at) "
            "VALUES (%s, %s, %s, TRUE, TRUE, now(), now())",
            (str(uuid.uuid4()), "Administrator", hash_password(password)),
        )
        conn.commit()
        return password
    finally:
        conn.close()


def reset_password(cfg: SiteConfig, username: str, new_password: str) -> bool:
    """Reset a user's password (operator action, section 46: reset, never
    view the old one)."""
    if len(new_password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"password must be at least {MIN_PASSWORD_LENGTH} characters"
        )
    conn = db_conn(cfg)
    try:
        cur = conn.execute(
            'UPDATE "__User" SET password_hash = %s, modified_at = now() '
            "WHERE name = %s",
            (hash_password(new_password), username),
        )
        conn.commit()
        updated = cur.rowcount > 0
        if updated:
            revoked = SessionService(conn).revoke_user_sessions(username)
            AuditService(conn, site_key=cfg.identity.site_key).append(
                actor=username,
                action="auth.password_reset",
                doctype="__User",
                docname=username,
                payload={"revoked_sessions": revoked},
            )
        return updated
    finally:
        conn.close()


def login_page(request: Request):
    user = get_session_user(request)
    if user:
        return RedirectResponse("/", status_code=303)
    return render("login.html", {
        "error": None,
        "site": request.app.state.cfg.identity.site_key,
        "username": "",
    })


async def login_action(request: Request):
    form = await request.form()
    username = (form.get("username") or "").strip()
    password = form.get("password") or ""
    error = None
    if not username or not password:
        error = "Username and password are required."
    else:
        conn = connect_site(request.app.state.cfg)
        site_key = request.app.state.cfg.identity.site_key
        client_ip = request.client.host if request.client else None
        user_agent = (request.headers.get("user-agent") or "")[:300] or None
        try:
            row = conn.execute(
                'SELECT password_hash, enabled FROM "__User" '
                "WHERE name = %s", (username,),
            ).fetchone()
            if not row or not row["enabled"]:
                error = "Invalid username or password."
                AuditService(conn, site_key=site_key).append(
                    actor=username or "anonymous",
                    action="auth.login_failed",
                    doctype="__User",
                    docname=username or None,
                    payload={"reason": "unknown_or_disabled", "ip": client_ip},
                )
            elif not verify_password(password, row["password_hash"]):
                error = "Invalid username or password."
                AuditService(conn, site_key=site_key).append(
                    actor=username,
                    action="auth.login_failed",
                    doctype="__User",
                    docname=username,
                    payload={"reason": "bad_password", "ip": client_ip},
                )
            else:
                session_id, raw_token = SessionService(conn).create(
                    username,
                    ip_address=client_ip,
                    user_agent=user_agent,
                )
                EventOutboxService(conn).publish(
                    event_type="auth.login",
                    actor=username,
                    aggregate_doctype="__User",
                    aggregate_id=username,
                    payload={"session_id": session_id, "ip": client_ip},
                    commit=False,
                )
                AuditService(conn, site_key=site_key).append(
                    actor=username,
                    action="auth.login",
                    doctype="__Session",
                    docname=session_id,
                    payload={"ip": client_ip},
                    commit=True,
                )
                request.session[SESSION_KEY] = username
                request.session[SESSION_TOKEN_KEY] = raw_token
                request.session[CSRF_SESSION_KEY] = secrets.token_urlsafe(32)
                return RedirectResponse("/", status_code=303)
        finally:
            conn.close()
    return render("login.html", {
        "error": error,
        "site": request.app.state.cfg.identity.site_key,
        "username": username,
    }, status_code=401)


def logout_action(request: Request):
    user = request.session.get(SESSION_KEY)
    token = request.session.get(SESSION_TOKEN_KEY)
    cfg = getattr(getattr(request, "app", None), "state", None)
    cfg = getattr(cfg, "cfg", None)
    if cfg is not None and (token or user):
        conn = connect_site(cfg)
        try:
            revoked = False
            if token:
                revoked = SessionService(conn).revoke_token(token)
            AuditService(conn, site_key=cfg.identity.site_key).append(
                actor=user or "anonymous",
                action="auth.logout",
                doctype="__Session",
                payload={"revoked": revoked},
            )
        finally:
            conn.close()
    request.session.pop(SESSION_KEY, None)
    request.session.pop(SESSION_TOKEN_KEY, None)
    request.session.pop(CSRF_SESSION_KEY, None)
    return RedirectResponse("/login", status_code=303)
