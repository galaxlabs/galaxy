"""First-run Setup Wizard (`/setup`) — saves workspace locale & defaults cleanly."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import RedirectResponse

from galaxy.web.auth import get_session_user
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
    base = Path(cfg.site_dir) if getattr(cfg, "site_dir", None) else Path.cwd()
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
    settings = _load_settings(request)
    saved = request.query_params.get("saved") == "1"
    return render("setup.html", {
        "user": user,
        "site": getattr(request.app.state.cfg, "site", "Current site"),
        "settings": settings,
        "languages": LANGUAGES,
        "countries": COUNTRIES,
        "timezones": TIMEZONES,
        "currencies": CURRENCIES,
        "saved": saved,
    })


async def setup_save(request: Request):
    user = get_session_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    form = await request.form()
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
