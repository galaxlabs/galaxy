"""Jinja2 templating helpers for the web site."""

from __future__ import annotations

from contextvars import ContextVar
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.responses import HTMLResponse

from galaxy.core.i18n import is_rtl, translate

current_lang: ContextVar[str] = ContextVar("galaxy_lang", default="en")

_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)
_env.globals["t"] = lambda text, locale=None: translate(text, locale or current_lang.get())
_env.globals["is_rtl"] = is_rtl


def render(template: str, context: dict | None = None,
           *, status_code: int = 200) -> HTMLResponse:
    ctx = dict(context or {})
    ctx.setdefault("lang", current_lang.get())
    template_obj = _env.get_template(template)
    html = template_obj.render(**ctx)
    return HTMLResponse(html, status_code=status_code)
