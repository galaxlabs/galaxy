"""Request context and auth/session helpers for the web site."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import bcrypt
import psycopg

from galaxy.config import SiteConfig, SiteIdentity, canonical_hostname
from galaxy.database import connect_site

SESSION_KEY = "galaxy_user"
SESSION_TOKEN_KEY = "galaxy_session_token"


@dataclass(frozen=True)
class SiteContext:
    cfg: SiteConfig
    identity: SiteIdentity
    request: object = None


@dataclass(frozen=True)
class RequestContext:
    identity: SiteIdentity
    request_id: str
    principal: str | None = None
    tenant: str | None = None
    locale: str | None = None
    security_context: Any = None


def normalize_request_host(value: str) -> str:
    """Normalize an HTTP Host value and reject ambiguous/malformed forms."""
    if not value or value != value.strip() or any(c in value for c in "/\\@,\r\n\t"):
        raise ValueError("malformed Host header")
    if value.startswith("["):
        closing = value.find("]")
        if closing < 0:
            raise ValueError("malformed IPv6 Host header")
        host = value[: closing + 1]
        suffix = value[closing + 1 :]
        if suffix:
            if not suffix.startswith(":") or not suffix[1:].isdigit():
                raise ValueError("invalid Host port")
            if not 1 <= int(suffix[1:]) <= 65535:
                raise ValueError("invalid Host port")
        try:
            return canonical_hostname(host)
        except Exception as exc:
            raise ValueError("malformed IPv6 Host header") from exc
    if value.count(":") > 1:
        raise ValueError("IPv6 Host literals must be bracketed")
    host, separator, port_text = value.partition(":")
    if separator:
        if not port_text.isdigit() or not 1 <= int(port_text) <= 65535:
            raise ValueError("invalid Host port")
    try:
        return canonical_hostname(host)
    except Exception as exc:
        raise ValueError("malformed Host header") from exc


class SiteHostMiddleware:
    """Fail closed at the app boundary for the statically bound site."""

    def __init__(self, app, *, identity: SiteIdentity):
        self.app = app
        self.identity = identity

    async def __call__(self, scope, receive, send):
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        hosts = [value for key, value in scope.get("headers", ()) if key.lower() == b"host"]
        valid = False
        if len(hosts) == 1:
            try:
                host = normalize_request_host(hosts[0].decode("ascii"))
                valid = host in self.identity.accepted_hosts
            except (UnicodeDecodeError, ValueError):
                pass
        if not valid:
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            else:
                await send({
                    "type": "http.response.start",
                    "status": 421,
                    "headers": [(b"content-type", b"text/plain; charset=utf-8")],
                })
                await send({
                    "type": "http.response.body", "body": b"Misdirected Request"
                })
            return
        scope.setdefault("state", {})["request_context"] = RequestContext(
            identity=self.identity,
            request_id=uuid4().hex,
        )
        await self.app(scope, receive, send)


def site_context(request) -> SiteContext:
    """Return the SiteContext bound to a request (site config from state)."""
    cfg: SiteConfig = request.app.state.cfg
    return SiteContext(cfg=cfg, identity=cfg.identity, request=request)


def db_conn(cfg: SiteConfig) -> psycopg.Connection:
    """Open a site DB connection (caller must close)."""
    return connect_site(cfg)


def get_session_user(request) -> str | None:
    """Username from the session, enforcing server-side revocation when a token is bound."""
    user = request.session.get(SESSION_KEY)
    if not user:
        return None
    token = request.session.get(SESSION_TOKEN_KEY)
    if not token:
        return user
    cfg = getattr(getattr(request, "app", None), "state", None)
    cfg = getattr(cfg, "cfg", None)
    if cfg is None:
        return user
    conn = connect_site(cfg)
    try:
        from galaxy.core.runtime_services import SessionService

        row = SessionService(conn).validate(token)
        if not row or row.get("user_name") != user:
            request.session.pop(SESSION_KEY, None)
            request.session.pop(SESSION_TOKEN_KEY, None)
            return None
        user_row = conn.execute(
            'SELECT enabled FROM "__User" WHERE name = %s', (user,)
        ).fetchone()
        if user_row is not None and not (user_row["enabled"] if isinstance(user_row, dict) else user_row[0]):
            request.session.pop(SESSION_KEY, None)
            request.session.pop(SESSION_TOKEN_KEY, None)
            return None
        return user
    finally:
        conn.close()


def hash_password(password: str) -> str:
    """bcrypt one-way hash (FD014: passwords never retrievable)."""
    return bcrypt.hashpw(password.encode("utf-8"),
                         bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"),
                              hashed.encode("utf-8"))
    except ValueError:
        return False
