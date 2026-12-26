"""Site configuration and runtime settings.

Implements Foundation sections 2 (Runtime and installation modes) and
65 (Configuration storage boundaries).

A site is a named runtime workspace.  Site config files hold bootstrap /
connection information only; business settings belong in the database
(System Settings et al., later foundation parts).
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import secrets
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_SITES_DIR = "sites"
LOCAL_DB_HOST = "localhost"
LOCAL_DB_PORT = 5432
LOCAL_DB_SUPERUSER = "postgres"
LOCAL_DB_SUPERUSER_PASSWORD = "postgres"


class SiteConfigError(Exception):
    """Raised when a site config file is missing or invalid."""


_SITE_KEY_RE = re.compile(
    r"^(?=.{1,253}\Z)(?!-)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.(?!-)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
)
KNOWN_DB_TYPES = frozenset({"postgresql", "mariadb"})
SUPPORTED_DB_TYPES = frozenset({"postgresql"})
DB_DEFAULT_PORTS = {"postgresql": 5432, "mariadb": 3306}
SUPPORTED_TENANCY_MODES = frozenset({"database_per_site"})
SITE_SUBDIRS = (
    "private/backups",
    "private/files",
    "public/files",
    "logs",
    "locks",
)
PRIVATE_SITE_SUBDIRS = frozenset({"private", "private/backups", "private/files", "locks"})


def _chmod_best_effort(path: Path, mode: int) -> None:
    if os.name == "nt":
        return
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def ensure_site_dirs(site_root: Path) -> None:
    """Create Frappe-proven per-site workspace folders with restrictive permissions."""
    site_root.mkdir(parents=True, exist_ok=True)
    for rel in SITE_SUBDIRS:
        target = site_root / rel
        target.mkdir(parents=True, exist_ok=True)
    for rel in PRIVATE_SITE_SUBDIRS:
        _chmod_best_effort(site_root / rel, 0o700)


def canonical_site_key(value: str) -> str:
    value = str(value).strip().lower().rstrip(".")
    if not _SITE_KEY_RE.fullmatch(value):
        raise SiteConfigError(f"invalid site key: {value!r}")
    return value


def canonical_hostname(value: str) -> str:
    """Return a canonical DNS name or IP literal without a port."""
    value = str(value).strip().lower()
    if value.startswith("[") and value.endswith("]"):
        literal = value[1:-1]
        try:
            address = ipaddress.ip_address(literal)
        except ValueError as exc:
            raise SiteConfigError(f"invalid hostname: {value!r}") from exc
        if address.version != 6:
            raise SiteConfigError(f"invalid bracketed hostname: {value!r}")
        return f"[{address.compressed}]"
    try:
        return ipaddress.ip_address(value).compressed
    except ValueError:
        return canonical_site_key(value)


@dataclass(frozen=True)
class SiteIdentity:
    """Immutable, non-secret identity for one configured site runtime."""

    site_key: str
    accepted_hosts: tuple[str, ...]
    db_type: str
    tenancy_mode: str
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    site_root: Path
    fingerprint: str


def _identity_fingerprint(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _load_json(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise SiteConfigError(f"site config not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise SiteConfigError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SiteConfigError(f"site config {path} must contain a JSON object")
    return data


@dataclass(frozen=True)
class RuntimeSettings:
    """Environment flags from section 2.1.  Kept as one explicit struct
    rather than a single boolean so deployment mode and developer
    privileges stay distinct."""

    environment: str = "local"  # local | server | cloud
    production_mode: bool = False
    developer_mode: bool = False
    cloud_mode: bool = False
    test_mode: bool = False
    allow_server_scripts: bool = False

    def __post_init__(self) -> None:
        if self.environment not in ("local", "server", "cloud"):
            raise ValueError(f"invalid environment: {self.environment}")
        if self.environment == "cloud" and not self.cloud_mode:
            raise ValueError("environment=cloud requires cloud_mode=true")
        if self.cloud_mode and self.environment != "cloud":
            raise ValueError("cloud_mode=true requires environment=cloud")
        if self.production_mode and self.environment == "local":
            # A local box may be a production deployment, but the spec's
            # canonical production profile uses environment=server.
            pass

    def as_dict(self) -> dict[str, Any]:
        return {
            "environment": self.environment,
            "production_mode": self.production_mode,
            "developer_mode": self.developer_mode,
            "cloud_mode": self.cloud_mode,
            "test_mode": self.test_mode,
            "allow_server_scripts": self.allow_server_scripts,
        }

    @classmethod
    def local_normal(cls) -> RuntimeSettings:
        return cls()

    @classmethod
    def local_developer(cls) -> RuntimeSettings:
        return cls(developer_mode=True)

    @classmethod
    def production_server(cls) -> RuntimeSettings:
        return cls(environment="server", production_mode=True)

    @classmethod
    def test_site(cls) -> RuntimeSettings:
        return cls(test_mode=True)


@dataclass
class SiteConfig:
    """Parsed site_config.json for one site.

    Holds bootstrap / connection information only (section 65).
    """

    site_name: str
    path: Path
    db_name: str
    db_host: str = LOCAL_DB_HOST
    db_port: int = LOCAL_DB_PORT
    db_user: str = "postgres"
    db_password: str = LOCAL_DB_SUPERUSER_PASSWORD
    secret_key_ref: str = "env:GALAXY_SECRET_KEY"
    storage_provider: str = "local"
    environment: str = "local"
    site_key: str | None = None
    accepted_hosts: tuple[str, ...] = ()
    db_type: str = "postgresql"
    tenancy_mode: str = "database_per_site"
    raw: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        key = canonical_site_key(self.site_key or self.site_name)
        if canonical_site_key(self.site_name) != key:
            raise SiteConfigError("site_name and site_key must identify the same site")
        if self.db_type not in SUPPORTED_DB_TYPES:
            raise SiteConfigError(f"unsupported db_type: {self.db_type!r}")
        if self.tenancy_mode not in SUPPORTED_TENANCY_MODES:
            raise SiteConfigError(
                f"unsupported tenancy_mode: {self.tenancy_mode!r}"
            )
        hosts = tuple(dict.fromkeys(canonical_hostname(h) for h in self.accepted_hosts))
        if not hosts:
            hosts = self._default_accepted_hosts(key)
        self.site_name = key
        self.site_key = key
        self.accepted_hosts = hosts
        self.db_port = int(self.db_port)
        if not 1 <= self.db_port <= 65535:
            raise SiteConfigError(f"invalid database port: {self.db_port}")

    def _default_accepted_hosts(self, key: str) -> tuple[str, ...]:
        if self.environment == "local" and not bool(
            self.raw.get("production_mode", False)
        ):
            return (key, "localhost", "127.0.0.1", "[::1]")
        return (key,)

    @classmethod
    def load(cls, sites_dir: str | Path, site_name: str) -> SiteConfig:
        sites_dir = Path(sites_dir)
        site_key = canonical_site_key(site_name)
        path = sites_dir / site_key / "site_config.json"
        data = _load_json(path)
        db = data.get("db", {})
        if not isinstance(db, dict):
            raise SiteConfigError(f"site config {path}: 'db' must be an object")
        db_name = db.get("name") or data.get("db_name")
        if not db_name:
            raise SiteConfigError(
                f"site config {path}: missing db name (expected db.name)"
            )
        db_type = data.get("db_type", "postgresql")
        tenancy_mode = data.get("tenancy_mode", "database_per_site")
        if not isinstance(db_type, str) or db_type not in SUPPORTED_DB_TYPES:
            raise SiteConfigError(f"site config {path}: unsupported db_type {db_type!r}")
        if (
            not isinstance(tenancy_mode, str)
            or tenancy_mode not in SUPPORTED_TENANCY_MODES
        ):
            raise SiteConfigError(
                f"site config {path}: unsupported tenancy_mode {tenancy_mode!r}"
            )
        accepted_hosts = data.get("accepted_hosts", ())
        if not isinstance(accepted_hosts, (list, tuple)):
            raise SiteConfigError(
                f"site config {path}: 'accepted_hosts' must be an array"
            )
        configured_key = data.get("site_key", data.get("site_name", site_key))
        return cls(
            site_name=site_key,
            site_key=str(configured_key),
            path=path,
            db_name=str(db_name),
            db_host=str(db.get("host", LOCAL_DB_HOST)),
            db_port=int(db.get("port", LOCAL_DB_PORT)),
            db_user=str(db.get("user", "postgres")),
            db_password=str(db.get("password", "")),
            secret_key_ref=str(
                data.get("secret_key_ref", "env:GALAXY_SECRET_KEY")
            ),
            storage_provider=str(data.get("storage_provider", "local")),
            environment=str(data.get("environment", "local")),
            accepted_hosts=tuple(accepted_hosts),
            db_type=db_type,
            tenancy_mode=tenancy_mode,
            raw=data,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "site_name": self.site_name,
            "site_key": self.site_key,
            "accepted_hosts": list(self.accepted_hosts),
            "db_type": self.db_type,
            "tenancy_mode": self.tenancy_mode,
            "db": {
                "name": self.db_name,
                "host": self.db_host,
                "port": self.db_port,
                "user": self.db_user,
                "password": self.db_password,
            },
            "secret_key_ref": self.secret_key_ref,
            "storage_provider": self.storage_provider,
            "environment": self.environment,
        }

    def write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = dict(self.raw)
        payload.update(self.to_dict())
        content = json.dumps(payload, indent=2, sort_keys=True)
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
                temp_path = Path(handle.name)
            os.replace(temp_path, self.path)
            _chmod_best_effort(self.path, 0o600)
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()

    @property
    def identity(self) -> SiteIdentity:
        site_root = self.path.parent.resolve()
        values = {
            "site_key": self.site_key,
            "accepted_hosts": list(self.accepted_hosts),
            "db_type": self.db_type,
            "tenancy_mode": self.tenancy_mode,
            "db_host": self.db_host,
            "db_port": self.db_port,
            "db_name": self.db_name,
            "db_user": self.db_user,
            "site_root": str(site_root),
        }
        return SiteIdentity(
            site_key=self.site_key or self.site_name,
            accepted_hosts=self.accepted_hosts,
            db_type=self.db_type,
            tenancy_mode=self.tenancy_mode,
            db_host=self.db_host,
            db_port=self.db_port,
            db_name=self.db_name,
            db_user=self.db_user,
            site_root=site_root,
            fingerprint=_identity_fingerprint(values),
        )

    @property
    def runtime(self) -> RuntimeSettings:
        return RuntimeSettings(
            environment=self.environment,
            production_mode=bool(self.raw.get("production_mode", False)),
            developer_mode=bool(self.raw.get("developer_mode", False)),
            cloud_mode=bool(self.raw.get("cloud_mode", False)),
            test_mode=bool(self.raw.get("test_mode", False)),
            allow_server_scripts=bool(
                self.raw.get("allow_server_scripts", False)
            ),
        )

    @property
    def developer_mode(self) -> bool:
        return bool(self.raw.get("developer_mode", False))


def create_site_config(
    sites_dir: str | Path,
    site_name: str,
    db_name: str | None = None,
    *,
    developer_mode: bool = False,
    production_mode: bool = False,
    environment: str = "local",
    db_host: str = LOCAL_DB_HOST,
    db_port: int | None = None,
    db_user: str = "postgres",
    db_password: str = LOCAL_DB_SUPERUSER_PASSWORD,
    secret_key_ref: str | None = None,
    accepted_hosts: tuple[str, ...] | list[str] | None = None,
    db_type: str = "postgresql",
) -> SiteConfig:
    """Create a new site config file with secure-by-default runtime flags."""
    try:
        site_key = canonical_site_key(site_name)
    except SiteConfigError as exc:
        raise ValueError(str(exc)) from exc
    cfg = SiteConfig(
        site_name=site_key,
        site_key=site_key,
        path=Path(sites_dir) / site_key / "site_config.json",
        db_name=db_name or f"galaxy_{site_key.replace('.', '_')}",
        db_host=db_host,
        db_port=db_port or DB_DEFAULT_PORTS.get(db_type, LOCAL_DB_PORT),
        db_user=db_user,
        db_password=db_password,
        secret_key_ref=secret_key_ref or "env:GALAXY_SECRET_KEY",
        storage_provider="local",
        environment=environment,
        accepted_hosts=tuple(accepted_hosts or ()),
        db_type=db_type,
        raw={
            "production_mode": production_mode,
            "developer_mode": developer_mode,
            "cloud_mode": False,
            "test_mode": False,
            "allow_server_scripts": False,
        },
    )
    ensure_site_dirs(cfg.path.parent)
    cfg.write()
    return cfg


def resolve_site(sites_dir: str | Path, site_name: str | None) -> str:
    """Pick the site to operate on.  CLI passes --site; otherwise the
    env var GALAXY_SITE; otherwise the default site."""
    if site_name:
        return canonical_site_key(site_name)
    env = os.environ.get("GALAXY_SITE")
    if env:
        return canonical_site_key(env)
    sites_dir = Path(sites_dir)
    if sites_dir.exists():
        names = [
            p.name for p in sites_dir.iterdir() if (p / "site_config.json").exists()
        ]
        if len(names) == 1:
            return canonical_site_key(names[0])
        if len(names) > 1:
            raise SiteConfigError(
                "multiple sites configured: pass --site or set GALAXY_SITE"
            )
    raise SiteConfigError(
        "no site selected: pass --site or set GALAXY_SITE or create a site"
    )


class SecretKeyError(Exception):
    """Raised when a site's session signing key cannot be resolved."""


def resolve_secret_key(
    cfg: SiteConfig,
    *,
    env: dict | None = None,
) -> str:
    """Resolve the session signing secret from secret_key_ref (R2-11).

    Supported refs:
        env:VAR_NAME        - read from environment (required)
        file:PATH           - read first line from a file
        literal:VALUE       - explicit value (dev/testing only)

    Missing keys always raise; production never silently falls back to a
    known default.
    """
    env = env if env is not None else os.environ
    ref = cfg.secret_key_ref or ""
    if ref.startswith("env:"):
        name = ref[4:]
        value = env.get(name)
        if not value:
            raise SecretKeyError(
                f"secret_key_ref {ref!r}: environment variable {name!r} "
                "is not set"
            )
        return value
    if ref.startswith("file:"):
        path = Path(ref[5:])
        if not path.is_file():
            raise SecretKeyError(f"secret_key_ref {ref!r}: file not found")
        value = path.read_text(encoding="utf-8").strip()
        if not value:
            raise SecretKeyError(f"secret_key_ref {ref!r}: file is empty")
        return value
    if ref.startswith("literal:"):
        value = ref[8:]
        if not value:
            raise SecretKeyError("literal secret key is empty")
        return value
    raise SecretKeyError(
        f"unknown secret_key_ref scheme: {ref!r} (expected env:/file:/literal:)"
    )


def ensure_site_secret(cfg: SiteConfig, *, env: dict | None = None) -> str:
    """Resolve the site secret for the current runtime context.

    Local (non-production) sites may auto-generate and persist a secret in
    the site directory on first use.  Production always requires an explicit
    key and fails startup if missing (R2-11).
    """
    env = env if env is not None else os.environ
    if cfg.runtime.production_mode:
        return resolve_secret_key(cfg, env=env)
    try:
        return resolve_secret_key(cfg, env=env)
    except SecretKeyError:
        # Local first run: generate + persist a per-site secret file.
        secret_file = cfg.path.parent / ".galaxy_secret"
        if secret_file.exists():
            value = secret_file.read_text(encoding="utf-8").strip()
            if value:
                return value
        value = secrets.token_urlsafe(32)
        secret_file.parent.mkdir(parents=True, exist_ok=True)
        secret_file.write_text(value, encoding="utf-8")
        _chmod_best_effort(secret_file, 0o600)
        return value
