"""Jinja2 templating helpers for the web site."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.responses import HTMLResponse

_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)


def render(template: str, context: dict | None = None,
           *, status_code: int = 200) -> HTMLResponse:
    template_obj = _env.get_template(template)
    html = template_obj.render(**(context or {}))
    return HTMLResponse(html, status_code=status_code)
