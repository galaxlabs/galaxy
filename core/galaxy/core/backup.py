"""Site backup and restore helpers (CORE-16) using pg_dump / psql with SHA-256 verification."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tarfile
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


def _archive_site_files(site_root: Path, out_tar: Path) -> bool:
    """Archive ``private/files`` and ``public/files`` if either exists."""
    dirs = [rel for rel in ("private/files", "public/files") if (site_root / rel).is_dir()]
    if not dirs:
        return False
    with tarfile.open(out_tar, "w:gz") as tar:
        for rel in dirs:
            tar.add(site_root / rel, arcname=rel)
    return True


def _extract_site_files_safely(tar_path: Path, site_root: Path) -> int:
    """Extract only safe relative paths under ``private/files`` or ``public/files``."""
    root_resolved = site_root.resolve()
    count = 0
    with tarfile.open(tar_path, "r:gz") as tar:
        for member in tar.getmembers():
            name = member.name.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/"):
                raise ValueError(f"Unsafe path in backup archive: {member.name!r}")
            if not (name.startswith("private/files") or name.startswith("public/files")):
                raise ValueError(f"Unexpected entry in backup archive: {member.name!r}")
            target = (site_root / name).resolve()
            if root_resolved not in target.parents and target != root_resolved:
                raise ValueError(f"Archive path escapes site root: {member.name!r}")
            tar.extract(member, path=site_root)
            count += 1
    return count


def backup_site(cfg: Any, *, backup_dir: Path | None = None) -> dict[str, Any]:
    """Dump the site's PostgreSQL DB and uploaded files into ``private/backups`` with SHA-256."""
    pg_dump = shutil.which("pg_dump")
    if not pg_dump:
        raise RuntimeError("pg_dump is not installed on PATH")
    site_root = Path(cfg.path).parent
    target_dir = backup_dir or (site_root / "private" / "backups")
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
    sha_lines = [f"{sha256}  {out_file.name}"]

    files_archive = out_file.with_suffix(".files.tar.gz")
    files_sha: str | None = None
    has_files = _archive_site_files(site_root, files_archive)
    if has_files:
        files_sha = _sha256_file(files_archive)
        sha_lines.append(f"{files_sha}  {files_archive.name}")

    sha_file = out_file.with_suffix(out_file.suffix + ".sha256")
    sha_file.write_text("\n".join(sha_lines) + "\n", encoding="utf-8")
    return {
        "site": cfg.site_name,
        "file": str(out_file),
        "bytes": out_file.stat().st_size,
        "sha256": sha256,
        "files_archive": str(files_archive) if has_files else None,
        "files_sha256": files_sha,
    }


def restore_site(cfg: Any, backup_file: Path, *, verify_sha256: bool = True) -> dict[str, Any]:
    """Restore a PostgreSQL SQL backup (and optional files archive) with strict SHA-256 check."""
    if not backup_file.exists():
        raise FileNotFoundError(f"Backup file not found: {backup_file}")
    sha_file = backup_file.with_suffix(backup_file.suffix + ".sha256")
    checksums: dict[str, str] = {}
    if verify_sha256:
        if not sha_file.exists():
            raise ValueError(
                f"SHA-256 manifest missing for {backup_file.name}: {sha_file.name} "
                "(pass verify_sha256=False to override explicitly)"
            )
        for line in sha_file.read_text(encoding="utf-8").splitlines():
            parts = line.strip().split()
            if len(parts) >= 2:
                checksums[parts[1]] = parts[0]
        expected = checksums.get(backup_file.name)
        if not expected:
            raise ValueError(f"No SHA-256 entry for {backup_file.name} in {sha_file.name}")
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

    restored_files = 0
    files_archive = backup_file.with_suffix(".files.tar.gz")
    if files_archive.exists():
        if verify_sha256:
            exp_files = checksums.get(files_archive.name)
            if not exp_files or exp_files != _sha256_file(files_archive):
                raise ValueError(f"SHA-256 mismatch for {files_archive.name}")
        restored_files = _extract_site_files_safely(files_archive, Path(cfg.path).parent)
    return {
        "site": cfg.site_name,
        "restored_from": str(backup_file),
        "restored_files": restored_files,
    }
