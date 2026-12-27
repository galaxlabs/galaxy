"""Site backup and restore helpers (CORE-16) using pg_dump / psql with SHA-256 verification."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_backup_filename(site_name: str, now: datetime | None = None) -> str:
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%d_%H%M%S")
    safe_site = "".join(c if c.isalnum() or c in "._-" else "_" for c in site_name)
    return f"{stamp}-{safe_site}-database.sql"


def backup_site(cfg: Any, *, backup_dir: Path | None = None) -> dict[str, Any]:
    """Dump the site's PostgreSQL database into ``private/backups`` with a SHA-256 manifest."""
    pg_dump = shutil.which("pg_dump")
    if not pg_dump:
        raise RuntimeError("pg_dump is not installed on PATH")
    target_dir = backup_dir or (cfg.path.parent / "private" / "backups")
    target_dir.mkdir(parents=True, exist_ok=True)
    out_file = target_dir / build_backup_filename(cfg.site_name)
    env = os.environ.copy()
    if getattr(cfg, "db_password", None):
        env["PGPASSWORD"] = str(cfg.db_password)
    cmd = [
        pg_dump,
        "--host", str(getattr(cfg, "db_host", "127.0.0.1")),
        "--port", str(getattr(cfg, "db_port", 5432)),
        "--username", str(getattr(cfg, "db_user", "postgres")),
        "--dbname", str(cfg.db_name),
        "--clean", "--if-exists", "--no-owner",
        "--file", str(out_file),
    ]
    subprocess.run(cmd, check=True, env=env, capture_output=True, text=True)
    sha256 = _sha256_file(out_file)
    sha_file = out_file.with_suffix(out_file.suffix + ".sha256")
    sha_file.write_text(f"{sha256}  {out_file.name}\n", encoding="utf-8")
    return {
        "site": cfg.site_name,
        "file": str(out_file),
        "bytes": out_file.stat().st_size,
        "sha256": sha256,
    }


def restore_site(cfg: Any, backup_file: Path, *, verify_sha256: bool = True) -> dict[str, Any]:
    """Restore a PostgreSQL SQL backup created by ``backup_site()``."""
    if not backup_file.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_file}")
    sha_file = backup_file.with_suffix(backup_file.suffix + ".sha256")
    if verify_sha256 and sha_file.exists():
        expected = sha_file.read_text(encoding="utf-8").strip().split()[0]
        actual = _sha256_file(backup_file)
        if expected != actual:
            raise ValueError(f"SHA-256 mismatch for {backup_file.name}")
    psql = shutil.which("psql")
    if not psql:
        raise RuntimeError("psql is not installed on PATH")
    env = os.environ.copy()
    if getattr(cfg, "db_password", None):
        env["PGPASSWORD"] = str(cfg.db_password)
    cmd = [
        psql,
        "--host", str(getattr(cfg, "db_host", "127.0.0.1")),
        "--port", str(getattr(cfg, "db_port", 5432)),
        "--username", str(getattr(cfg, "db_user", "postgres")),
        "--dbname", str(cfg.db_name),
        "--set", "ON_ERROR_STOP=1",
        "--file", str(backup_file),
    ]
    subprocess.run(cmd, check=True, env=env, capture_output=True, text=True)
    return {"site": cfg.site_name, "restored_from": str(backup_file)}
