"""uvicorn app factory for the live Galaxy site.

Used by `galaxy start`.  The factory reads GALAXY_SITE / GALAXY_SITES_DIR
from the environment, loads the site config, ensures the site is
bootstrapped + Administrator seeded, and returns the Starlette app.
"""

from __future__ import annotations

import os

from galaxy.bootstrap.site import bootstrap_site
from galaxy.config import SiteConfig, ensure_site_secret, resolve_site
from galaxy.web import create_app
from galaxy.web.auth import seed_administrator


def app_factory():
    sites_dir = os.environ.get("GALAXY_SITES_DIR", "sites")
    site_name = os.environ.get("GALAXY_SITE")
    if not site_name:
        site_name = resolve_site(sites_dir, None)
    cfg = SiteConfig.load(sites_dir, site_name)

    # Ensure the site is bootstrapped (idempotent) and Administrator exists.
    result = bootstrap_site(cfg)
    if not result.ok and "already bootstrapped" not in str(result.error or ""):
        raise RuntimeError(f"site bootstrap failed: {result.error}")

    # Seed the Administrator if missing.  The one-time password is surfaced
    # by `galaxy start` on the operator terminal, never written to logs
    # (audit #22).
    seed_administrator(cfg)

    # R2-11: session signing key.  Local first run auto-generates a per-site
    # secret file; production fails startup if the key is missing.
    secret_key = ensure_site_secret(cfg)

    app = create_app(cfg, secret_key=secret_key)
    app.state.cfg = cfg
    return app
