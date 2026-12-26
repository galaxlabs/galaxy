"""Site bootstrap orchestration (Foundation sections 5, 68).

bootstrap_site() is the single entry point used by both the CLI and any
future Web Console (section 45), so operations stay consistent.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from galaxy.bootstrap.kernel import (
    BOOTSTRAP_ADVISORY_KEY,
    KERNEL_MIGRATIONS,
    kernel_status,
    migrate_kernel,
)
from galaxy.config import SiteConfig, ensure_site_dirs
from galaxy.core.loader import install_core_metadata, metadata_hash
from galaxy.database import (
    advisory_lock,
    advisory_unlock,
    assert_connection_identity,
    begin,
    commit,
    connect_site,
    rollback,
)
from galaxy.model.meta_service import MetaService


@dataclass
class BootstrapResult:
    ok: bool
    site: str
    steps: list[str] = field(default_factory=list)
    error: str | None = None

    def summary(self) -> str:
        lines = [f"bootstrap {self.site}: {'OK' if self.ok else 'FAILED'}"]
        for step in self.steps:
            lines.append(f"  - {step}")
        if self.error:
            lines.append(f"  error: {self.error}")
        return "\n".join(lines)


def bootstrap_site(cfg: SiteConfig) -> BootstrapResult:
    """Run the full bootstrap sequence for one site.

    Mirrors section 5.2:

        kernel migration → load special metadata → snapshot →
        load remaining Core metadata → compile → seed → fixtures later
    """
    result = BootstrapResult(ok=False, site=cfg.site_name)
    ensure_site_dirs(cfg.path.parent)
    conn = connect_site(cfg)
    try:
        # Section 30: advisory lock so a second bootstrap conflicts cleanly.
        if not advisory_lock(conn, BOOTSTRAP_ADVISORY_KEY):
            result.error = "another bootstrap/migration holds the schema lock"
            return result

        status = kernel_status(conn)
        from galaxy.core.metadata import CORE_METADATA

        installed_snapshot = status.kernel_meta.get("installed_metadata")
        installed_hash = None
        if installed_snapshot:
            try:
                installed_hash = json.loads(installed_snapshot).get("metadata_hash")
            except (json.JSONDecodeError, TypeError, AttributeError):
                pass
        package_hash = metadata_hash(CORE_METADATA)
        latest_kernel = max(version for version, _, _ in KERNEL_MIGRATIONS)
        if (
            status.bootstrapped
            and status.schema_version == latest_kernel
            and installed_hash == package_hash
        ):
            result.ok = True
            result.steps.append("already bootstrapped (idempotent)")
            return result

        begin(conn)

        # -- kernel migrations (bootstrap tables) ----------------------------
        migrate_kernel(conn, site_name=cfg.site_name)
        result.steps.append("kernel migrations applied")

        # -- canonical Core metadata → Installed Metadata Snapshot ----------
        install_core_metadata(
            conn,
            site_name=cfg.site_name,
            metadata=CORE_METADATA,
            auto_commit=False,
        )
        if installed_snapshot:
            result.steps.append("core metadata synchronized (package changed)")
        else:
            result.steps.append("core metadata snapshot written")

        # Validate the synchronized installed snapshot, including persisted
        # overlays and the active field type registry, before committing.
        try:
            MetaService(conn, cfg.identity).list_meta()
        except Exception as exc:
            raise RuntimeError(f"compile sanity failed: {exc}") from exc
        result.steps.append("metadata compiles")

        assert_connection_identity(conn, cfg.identity, require_kernel=True)
        result.steps.append("site connection identity verified")

        commit(conn)
        result.ok = True
        result.steps.append("bootstrap committed")
        return result
    except Exception as exc:
        try:
            rollback(conn)
        except Exception:
            pass
        result.error = str(exc)
        result.ok = False
        return result
    finally:
        advisory_unlock(conn, BOOTSTRAP_ADVISORY_KEY)
        conn.close()
