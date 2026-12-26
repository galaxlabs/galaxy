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
from galaxy.database import connect_site
from galaxy.web.context import (
    SESSION_KEY,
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
        return cur.rowcount > 0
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
        try:
            row = conn.execute(
                'SELECT password_hash, enabled FROM "__User" '
                "WHERE name = %s", (username,),
            ).fetchone()
            if not row or not row["enabled"]:
                error = "Invalid username or password."
            elif not verify_password(password, row["password_hash"]):
                error = "Invalid username or password."
            else:
                request.session[SESSION_KEY] = username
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
    request.session.pop(SESSION_KEY, None)
    return RedirectResponse("/login", status_code=303)
