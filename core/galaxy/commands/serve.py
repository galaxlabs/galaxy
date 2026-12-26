"""galaxy start / stop — run the live web site (sections 44, 68-69)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from galaxy.config import SiteConfig

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


def _pid_file(cfg: SiteConfig) -> Path:
    return cfg.path.parent / ".galaxy.pid"


def is_running(cfg: SiteConfig) -> bool:
    pid_file = _pid_file(cfg)
    if not pid_file.exists():
        return False
    try:
        pid = int(pid_file.read_text().strip())
        # On Windows, os.kill(pid, 0) works for permission check.
        os.kill(pid, 0)
        return True
    except (ValueError, OSError, ProcessLookupError):
        return False


def start_site(
    cfg: SiteConfig,
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    dev: bool = False,
) -> subprocess.Popen | None:
    """Start uvicorn serving the site app.  Returns the process (or None
    if already running).  The child inherits the site config path."""
    if is_running(cfg):
        return None
    app_module = "galaxy.web.serve:app_factory"
    cmd = [
        sys.executable, "-m", "uvicorn",
        f"--factory", app_module,
        "--host", host, "--port", str(port),
        "--app-dir", str(Path(__file__).resolve().parent.parent),
    ]
    if dev:
        cmd.append("--reload")
    # Pass the site through the environment so the factory can load it.
    env = dict(os.environ)
    env["GALAXY_SITE"] = cfg.site_name
    env["GALAXY_SITES_DIR"] = str(cfg.path.parent.parent)
    proc = subprocess.Popen(cmd, env=env)
    _pid_file(cfg).write_text(str(proc.pid))
    return proc


def stop_site(cfg: SiteConfig) -> bool:
    pid_file = _pid_file(cfg)
    if not pid_file.exists():
        return False
    try:
        pid = int(pid_file.read_text().strip())
    except ValueError:
        pid_file.unlink(missing_ok=True)
        return False
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass
    # give it a moment, then remove the pid file
    time.sleep(1)
    pid_file.unlink(missing_ok=True)
    return True
