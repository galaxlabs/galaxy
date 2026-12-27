"""First-run Setup Wizard (`/setup`) — saves workspace locale & defaults cleanly."""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse

from galaxy.web.auth import get_session_user
from galaxy.web.resource_api import CSRF_SESSION_KEY
from galaxy.web.templating import render

LANGUAGES = [
    ("en", "English (LTR)"),
    ("ur", "اردو — Urdu (RTL)"),
    ("ar", "العربية — Arabic (RTL)"),
]
COUNTRIES = ["Pakistan", "Saudi Arabia", "UAE", "United Kingdom", "United States", "Other"]
TIMEZONES = ["Asia/Karachi", "Asia/Riyadh", "Asia/Dubai", "Europe/London", "UTC"]
CURRENCIES = ["PKR", "SAR", "AED", "USD", "GBP"]


def _settings_path(request: Request) -> Path:
    cfg = request.app.state.cfg
    site_dir = getattr(cfg, "site_dir", None)
    if site_dir:
        base = Path(site_dir)
    elif getattr(cfg, "path", None):
        base = Path(cfg.path).parent
    else:
        base = Path.cwd()
    return base / "setup_settings.json"


def _load_settings(request: Request) -> dict[str, Any]:
    path = _settings_path(request)
    if not path.is_file():
        return {
            "language": "en",
            "country": "Pakistan",
            "timezone": "Asia/Karachi",
            "currency": "PKR",
            "organization_name": "",
            "full_name": "Administrator",
            "completed": False,
        }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


async def setup_page(request: Request):
    user = get_session_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user != "Administrator":
        return PlainTextResponse("Administrator access is required for Setup Wizard.", status_code=403)
    settings = _load_settings(request)
    saved = request.query_params.get("saved") == "1"
    csrf_token = request.session.get(CSRF_SESSION_KEY)
    if not isinstance(csrf_token, str) or len(csrf_token) < 32:
        csrf_token = secrets.token_urlsafe(32)
        request.session[CSRF_SESSION_KEY] = csrf_token
    return render("setup.html", {
        "user": user,
        "site": getattr(request.app.state.cfg, "site_key", getattr(request.app.state.cfg, "site", "Current site")),
        "settings": settings,
        "languages": LANGUAGES,
        "countries": COUNTRIES,
        "timezones": TIMEZONES,
        "currencies": CURRENCIES,
        "saved": saved,
        "csrf_token": csrf_token,
    })


async def setup_save(request: Request):
    user = get_session_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if user != "Administrator":
        return PlainTextResponse("Administrator access is required for Setup Wizard.", status_code=403)
    existing = _load_settings(request)
    if existing.get("completed") is True:
        return PlainTextResponse("Setup Wizard has already been completed and is locked.", status_code=403)
    form = await request.form()
    expected_csrf = request.session.get(CSRF_SESSION_KEY)
    if isinstance(expected_csrf, str) and len(expected_csrf) >= 32:
        supplied_csrf = str(form.get("_csrf") or request.headers.get("x-csrf-token") or "")
        if not secrets.compare_digest(expected_csrf, supplied_csrf):
            return PlainTextResponse("Invalid or missing CSRF token.", status_code=403)
    lang = str(form.get("language") or "en")
    if lang not in {code for code, _ in LANGUAGES}:
        lang = "en"
    country = str(form.get("country") or "Pakistan")
    if country not in COUNTRIES:
        country = "Other"
    timezone = str(form.get("timezone") or "Asia/Karachi")
    if timezone not in TIMEZONES:
        timezone = "UTC"
    currency = str(form.get("currency") or "PKR")
    if currency not in CURRENCIES:
        currency = "PKR"

    payload = {
        "language": lang,
        "direction": "rtl" if lang in {"ur", "ar"} else "ltr",
        "country": country,
        "timezone": timezone,
        "currency": currency,
        "organization_name": str(form.get("organization_name") or "").strip()[:120],
        "full_name": str(form.get("full_name") or user).strip()[:120],
        "completed": True,
        "updated_by": user,
    }
    path = _settings_path(request)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if os.name != "nt":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return RedirectResponse("/setup?saved=1", status_code=303)
