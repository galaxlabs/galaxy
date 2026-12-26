"""galaxy doctor — F1 conformance gate (sections 32, 73)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import psycopg

from galaxy.app_runtime import VersionConstraint
from galaxy.bootstrap.kernel import kernel_status, schema_signature
from galaxy.config import SiteConfig
from galaxy.database import connect_site
from galaxy.fixtures.parser import canonical_hash
from galaxy.website import normalize_route


@dataclass
class DoctorResult:
    site: str
    checks: list[dict] = field(default_factory=list)

    def add(self, name: str, ok: bool, detail: str = "") -> None:
        self.checks.append({"name": name, "ok": ok, "detail": detail})

    @property
    def healthy(self) -> bool:
        return all(c["ok"] for c in self.checks)

    def render(self) -> str:
        lines = [f"galaxy doctor - site {self.site}"]
        for check in self.checks:
            mark = "OK " if check["ok"] else "FAIL"
            line = f"  [{mark}] {check['name']}"
            if check.get("detail"):
                line += f" - {check['detail']}"
            lines.append(line)
        lines.append(
            "RESULT: " + ("HEALTHY" if self.healthy else "UNHEALTHY")
        )
        return "\n".join(lines)


_LIFECYCLE_TABLES = (
    "__Installed Application",
    "__Installed App Dependency",
    "__App Operation",
    "__Installed Metadata Generation",
    "__Asset Manifest",
    "__Website Route Registry",
    "__App Operation Phase",
    "__App Operation Artifact",
    "__App Recovery Action",
)
_FIXTURE_TABLE = "__Fixture Sync Record"


def _safe_check(
    result: DoctorResult,
    name: str,
    check: Callable[[], tuple[bool, str]],
) -> None:
    try:
        ok, detail = check()
    except Exception as exc:
        result.add(name, False, f"{type(exc).__name__}: {exc}")
    else:
        result.add(name, ok, detail)


def _path_check(path: Path, root: Path, *, must_be_root: bool = False) -> tuple[bool, str]:
    if path.is_symlink():
        return False, f"symlink is not allowed: {path}"
    resolved_root = root.resolve(strict=False)
    resolved = path.resolve(strict=False)
    try:
        resolved.relative_to(resolved_root)
    except ValueError:
        return False, f"path escapes site root: {resolved}"
    if must_be_root and resolved != resolved_root:
        return False, f"expected {resolved_root}, found {resolved}"
    current = path
    while current != root.parent:
        if current.is_symlink():
            return False, f"symlink component is not allowed: {current}"
        if current == root:
            break
        current = current.parent
    return True, f"safe path {resolved}"


def _config_isolation_checks(cfg: SiteConfig, result: DoctorResult) -> None:
    result.add(
        "config db_type",
        cfg.db_type == "postgresql",
        f"configured={cfg.db_type!r}, expected='postgresql'",
    )
    result.add(
        "config tenancy_mode",
        cfg.tenancy_mode == "database_per_site",
        f"configured={cfg.tenancy_mode!r}, expected='database_per_site'",
    )
    site_root = cfg.path.parent
    expected_root = site_root.parent / cfg.site_key
    _safe_check(
        result,
        "site root safety",
        lambda: (
            (cfg.path.name == "site_config.json" and site_root.resolve(strict=False) == expected_root.resolve(strict=False))
            and _path_check(site_root, expected_root, must_be_root=True)[0],
            f"configured={site_root.resolve(strict=False)}, expected={expected_root.resolve(strict=False)}",
        ),
    )
    _safe_check(
        result,
        "public root safety",
        lambda: _path_check(site_root / "public", site_root),
    )
    _safe_check(
        result,
        "staging root safety",
        lambda: _path_check(site_root / ".asset-staging", site_root),
    )


def _database_isolation_checks(conn, cfg: SiteConfig, result: DoctorResult) -> None:
    def connection_identity() -> tuple[bool, str]:
        row = conn.execute(
            "SELECT current_database() AS database, current_user AS username"
        ).fetchone()
        actual_db = row["database"]
        actual_user = row["username"]
        ok = actual_db == cfg.db_name and actual_user == cfg.db_user
        return ok, (
            f"configured={cfg.db_name}/{cfg.db_user}, "
            f"actual={actual_db}/{actual_user}"
        )

    _safe_check(result, "configured vs actual database/user", connection_identity)

    def owner() -> tuple[bool, str]:
        row = conn.execute(
            "SELECT owner.rolname AS owner FROM pg_database d "
            "JOIN pg_roles owner ON owner.oid = d.datdba "
            "WHERE d.datname = current_database()"
        ).fetchone()
        actual = None if row is None else row["owner"]
        return actual == cfg.db_user, f"owner={actual!r}, runtime_role={cfg.db_user!r}"

    _safe_check(result, "database owner is runtime role", owner)

    def role_flags() -> tuple[bool, str]:
        row = conn.execute(
            "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
            "rolreplication, rolbypassrls FROM pg_roles WHERE rolname = current_user"
        ).fetchone()
        if row is None:
            return False, "current runtime role is absent from pg_roles"
        unsafe = [
            name
            for name in (
                "rolsuper", "rolcreatedb", "rolcreaterole", "rolreplication", "rolbypassrls"
            )
            if row[name]
        ]
        ok = bool(row["rolcanlogin"]) and not unsafe
        return ok, "restricted login role" if ok else f"unsafe flags={','.join(unsafe) or 'NOLOGIN'}"

    _safe_check(result, "runtime role safety flags", role_flags)

    def memberships() -> tuple[bool, str]:
        rows = conn.execute(
            "SELECT parent.rolname AS role FROM pg_auth_members membership "
            "JOIN pg_roles member ON member.oid = membership.member "
            "JOIN pg_roles parent ON parent.oid = membership.roleid "
            "WHERE member.rolname = current_user ORDER BY parent.rolname"
        ).fetchall()
        names = [row["role"] for row in rows]
        return not names, "none" if not names else f"unexpected={','.join(names)}"

    _safe_check(result, "runtime role memberships", memberships)

    def public_connect() -> tuple[bool, str]:
        row = conn.execute(
            "SELECT has_database_privilege('public', current_database(), 'CONNECT') AS allowed"
        ).fetchone()
        allowed = bool(row["allowed"])
        return not allowed, "revoked" if not allowed else "PUBLIC can CONNECT"

    _safe_check(result, "PUBLIC CONNECT revoked", public_connect)

    def kernel_site() -> tuple[bool, str]:
        table = conn.execute("SELECT to_regclass('__kernel_meta') AS table_name").fetchone()
        if table is None or table["table_name"] is None:
            return False, "__kernel_meta is missing"
        row = conn.execute(
            "SELECT value FROM __kernel_meta WHERE key = %s", ("site_name",)
        ).fetchone()
        actual = None if row is None else row["value"]
        return actual == cfg.site_key, f"configured={cfg.site_key!r}, kernel={actual!r}"

    _safe_check(result, "kernel site key", kernel_site)

    def managed_database_access() -> tuple[bool, str]:
        rows = conn.execute(
            "SELECT d.datname, owner.rolname AS owner FROM pg_database d "
            "JOIN pg_roles owner ON owner.oid = d.datdba WHERE d.datallowconn "
            "AND datname LIKE 'galaxy\\_%' ESCAPE '\\' "
            "AND datname <> current_database() "
            "AND has_database_privilege(current_user, datname, 'CONNECT') "
            "ORDER BY datname"
        ).fetchall()
        names = [row["datname"] for row in rows]
        managed = [
            row["datname"]
            for row in rows
            if row["owner"] == f"galaxy_{row['datname']}"[:63]
        ]
        detail = "accessible other galaxy_* databases: " + (", ".join(names) or "none")
        if managed:
            detail += "; managed accessible: " + ", ".join(managed)
        return not managed, detail

    _safe_check(result, "other managed database access", managed_database_access)

    def engine_identity() -> tuple[bool, str]:
        from galaxy.db.engine import default_registry

        registry = default_registry()
        try:
            handle = registry.create_engine(cfg)
            ok = (
                handle.identity == cfg.identity
                and handle.db_name == cfg.db_name
                and handle.db_user == cfg.db_user
                and handle.health_check()
            )
            return ok, f"site={handle.site}, database={handle.db_name}, user={handle.db_user}"
        finally:
            registry.dispose_all()

    if cfg.db_type == "postgresql" and cfg.tenancy_mode == "database_per_site":
        _safe_check(result, "service engine identity", engine_identity)
    else:
        result.add("service engine identity", False, "invalid isolation configuration")


def _table_exists(conn, table: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name = %s",
        (table,),
    ).fetchone() is not None


def _runtime_checks(conn, result: DoctorResult) -> None:
    present = {table: _table_exists(conn, table) for table in _LIFECYCLE_TABLES}
    for table in _LIFECYCLE_TABLES:
        result.add(
            f"lifecycle table {table}",
            present[table],
            "present" if present[table] else "missing - bootstrap or upgrade this site",
        )

    fixture_present = _table_exists(conn, _FIXTURE_TABLE)
    result.add(
        f"fixture table {_FIXTURE_TABLE}",
        fixture_present,
        "present" if fixture_present else "missing - bootstrap or upgrade this site",
    )
    if fixture_present:
        failed = conn.execute(
            'SELECT COUNT(*) AS count FROM "__Fixture Sync Record" WHERE status = %s',
            ("failed",),
        ).fetchone()["count"]
        result.add(
            "fixture_failed_state",
            failed == 0,
            "none" if failed == 0 else f"{failed} failed fixture sync(s)",
        )
    else:
        result.add("fixture_failed_state", False, "fixture sync table unavailable")

    if not all(present.values()):
        missing = ", ".join(table for table, exists in present.items() if not exists)
        for name in (
            "installed_app_consistency",
            "app_operation_state",
            "active_asset_manifest_hashes",
            "active_website_routes",
            "lifecycle_phase_consistency",
            "lifecycle_linked_records",
            "lifecycle_residue",
            "old_active_generation_preserved",
            "incomplete_recovery_actions",
        ):
            result.add(name, False, f"required lifecycle tables missing: {missing}")
        return

    installed = conn.execute(
        'SELECT app_name, installed_version, enabled, active_generation '
        'FROM "__Installed Application" ORDER BY app_name'
    ).fetchall()
    versions = {row["app_name"]: row for row in installed}
    issues = []
    for row in installed:
        active = conn.execute(
            'SELECT id FROM "__Installed Metadata Generation" '
            'WHERE app_name = %s AND active = TRUE ORDER BY id',
            (row["app_name"],),
        ).fetchall()
        if row["enabled"] and (
            len(active) != 1 or str(active[0]["id"]) != str(row["active_generation"])
        ):
            issues.append(f"{row['app_name']}: active metadata generation mismatch")
        if not row["enabled"] and active:
            issues.append(f"{row['app_name']}: disabled app has active metadata")
    dependencies = conn.execute(
        'SELECT app_name, dependency_app, version_constraint, resolved_version '
        'FROM "__Installed App Dependency" ORDER BY app_name, dependency_app'
    ).fetchall()
    for dependency in dependencies:
        owner = versions.get(dependency["app_name"])
        target = versions.get(dependency["dependency_app"])
        if owner is None:
            issues.append(f"{dependency['app_name']}: dependency owner is not installed")
        if target is None or not target["enabled"]:
            issues.append(
                f"{dependency['app_name']}: dependency {dependency['dependency_app']} is unavailable"
            )
        else:
            try:
                matches = VersionConstraint.parse(dependency["version_constraint"]).matches(
                    target["installed_version"]
                )
            except ValueError as exc:
                issues.append(
                    f"{dependency['app_name']}: invalid dependency state ({exc})"
                )
                continue
            if not matches:
                issues.append(
                    f"{dependency['app_name']}: dependency "
                    f"{dependency['dependency_app']} version mismatch"
                )
                continue
        if target is not None and dependency["resolved_version"] != target["installed_version"]:
            issues.append(
                f"{dependency['app_name']}: dependency {dependency['dependency_app']} snapshot is stale"
            )
    result.add(
        "installed_app_consistency",
        not issues,
        "consistent" if not issues else "; ".join(sorted(set(issues))),
    )

    operations = conn.execute(
        'SELECT status, COUNT(*) AS count FROM "__App Operation" '
        "WHERE status <> %s GROUP BY status ORDER BY status",
        ("completed",),
    ).fetchall()
    operation_detail = ", ".join(
        f"{row['status']}={row['count']}" for row in operations
    )
    result.add(
        "app_operation_state",
        not operations,
        "none failed or incomplete" if not operations else operation_detail,
    )

    phase_issues = conn.execute(
        'SELECT o.id, o.phase, o.status, p.status AS phase_status FROM "__App Operation" o '
        'LEFT JOIN LATERAL (SELECT status FROM "__App Operation Phase" '
        'WHERE operation_id = o.id AND phase = o.phase ORDER BY attempt DESC LIMIT 1) p ON TRUE '
        "WHERE (o.status = 'completed' AND o.phase <> 'completed') "
        "OR (o.status = 'running' AND COALESCE(p.status, '') <> 'running') "
        "OR (o.status = 'failed' AND COALESCE(p.status, '') <> 'failed') ORDER BY o.id"
    ).fetchall()
    phase_ids = [str(row["id"]) for row in phase_issues]
    result.add(
        "lifecycle_phase_consistency",
        not phase_issues,
        "consistent" if not phase_issues else f"count={len(phase_ids)} ids={','.join(phase_ids)}",
    )

    linked_issues = conn.execute(
        'SELECT o.id FROM "__App Operation" o WHERE o.status <> %s AND ('
        "(EXISTS (SELECT 1 FROM \"__App Operation Phase\" p WHERE p.operation_id = o.id "
        "AND p.phase = 'migration') AND NOT EXISTS (SELECT 1 FROM \"__Migration Record\" m "
        "WHERE m.operation_id = o.id AND m.status = 'applied')) OR "
        "(EXISTS (SELECT 1 FROM \"__App Operation Phase\" p WHERE p.operation_id = o.id "
        "AND p.phase = 'fixtures' AND p.status = 'succeeded') AND "
        "jsonb_array_length(o.fixture_hashes_json::jsonb) > 0 AND NOT EXISTS "
        "(SELECT 1 FROM \"__Fixture Sync Record\" f WHERE f.operation_id = o.id "
        "AND f.status = 'applied'))) ORDER BY o.id",
        ("planned",),
    ).fetchall()
    linked_ids = [str(row["id"]) for row in linked_issues]
    result.add(
        "lifecycle_linked_records",
        not linked_issues,
        "linked migration and fixtures valid"
        if not linked_issues
        else f"count={len(linked_ids)} ids={','.join(linked_ids)}",
    )

    residue_rows = conn.execute(
        'SELECT o.id, '
        '(SELECT COUNT(*) FROM "__Installed Metadata Generation" g '
        'WHERE g.operation_id = o.id AND g.active = FALSE) AS generations, '
        '(SELECT COUNT(*) FROM "__Asset Manifest" a '
        'WHERE a.operation_id = o.id AND a.active = FALSE) AS manifests, '
        '(SELECT COUNT(*) FROM "__Website Route Registry" r '
        'WHERE r.operation_id = o.id AND r.active = FALSE) AS routes, '
        '(SELECT COUNT(*) FROM "__App Operation Artifact" f '
        "WHERE f.operation_id = o.id AND f.status IN ('expected', 'verified')) AS artifacts "
        'FROM "__App Operation" o WHERE o.status = %s ORDER BY o.id',
        ("failed",),
    ).fetchall()
    residue = [
        row for row in residue_rows
        if row["generations"] or row["manifests"] or row["routes"] or row["artifacts"]
    ]
    residue_detail = ";".join(
        f"{row['id']}:generation={row['generations']},manifest={row['manifests']},"
        f"route={row['routes']},artifact={row['artifacts']}" for row in residue
    )
    result.add(
        "lifecycle_residue",
        not residue,
        "none" if not residue else f"count={len(residue)} {residue_detail}",
    )

    old_active_issues = conn.execute(
        'SELECT o.id FROM "__App Operation" o WHERE o.status = %s AND o.from_version IS NOT NULL '
        'AND NOT EXISTS (SELECT 1 FROM "__Installed Application" a JOIN '
        '"__Installed Metadata Generation" g ON g.id = a.active_generation '
        'WHERE a.app_name = o.app_name AND a.installed_version = o.from_version '
        'AND g.active = TRUE) ORDER BY o.id',
        ("failed",),
    ).fetchall()
    old_ids = [str(row["id"]) for row in old_active_issues]
    result.add(
        "old_active_generation_preserved",
        not old_active_issues,
        "preserved" if not old_active_issues else f"count={len(old_ids)} ids={','.join(old_ids)}",
    )

    incomplete_actions = conn.execute(
        'SELECT id, operation_id FROM "__App Recovery Action" '
        "WHERE status IN ('requested', 'executing') ORDER BY operation_id, id"
    ).fetchall()
    action_ids = [str(row["id"]) for row in incomplete_actions]
    result.add(
        "incomplete_recovery_actions",
        not incomplete_actions,
        "none" if not incomplete_actions else f"count={len(action_ids)} ids={','.join(action_ids)}",
    )

    manifests = conn.execute(
        'SELECT app_name, manifest_hash, manifest_json FROM "__Asset Manifest" '
        "WHERE active = TRUE ORDER BY app_name, id"
    ).fetchall()
    manifest_issues = []
    active_by_app: dict[str, int] = {}
    for manifest in manifests:
        active_by_app[manifest["app_name"]] = active_by_app.get(manifest["app_name"], 0) + 1
        try:
            actual = canonical_hash(json.loads(manifest["manifest_json"]))
        except (TypeError, ValueError) as exc:
            manifest_issues.append(f"{manifest['app_name']}: invalid manifest JSON ({exc})")
        else:
            if actual != manifest["manifest_hash"]:
                manifest_issues.append(f"{manifest['app_name']}: manifest hash mismatch")
    for row in installed:
        count = active_by_app.get(row["app_name"], 0)
        if row["enabled"] and count != 1:
            manifest_issues.append(f"{row['app_name']}: expected one active manifest, found {count}")
        if not row["enabled"] and count:
            manifest_issues.append(f"{row['app_name']}: disabled app has active manifest")
    result.add(
        "active_asset_manifest_hashes",
        not manifest_issues,
        "valid" if not manifest_issues else "; ".join(sorted(set(manifest_issues))),
    )

    routes = conn.execute(
        'SELECT route, canonical_route, app_name FROM "__Website Route Registry" '
        "WHERE active = TRUE ORDER BY canonical_route, app_name"
    ).fetchall()
    route_issues = []
    claims: dict[str, str] = {}
    for route in routes:
        canonical = route["canonical_route"]
        if canonical in claims:
            route_issues.append(
                f"{route['route']}: collision between {claims[canonical]} and {route['app_name']}"
            )
        claims[canonical] = route["app_name"]
        try:
            normalized = normalize_route(route["route"])
            if normalized.casefold() != canonical:
                route_issues.append(f"{route['route']}: canonical route mismatch")
        except ValueError as exc:
            route_issues.append(f"{route['route']}: {exc}")
    result.add(
        "active_website_routes",
        not route_issues,
        "no collisions or protected claims"
        if not route_issues
        else "; ".join(sorted(set(route_issues))),
    )


def _schema_recovery_check(conn, cfg: SiteConfig, result: DoctorResult) -> None:
    if not all(
        _table_exists(conn, table)
        for table in ("__App Operation", "__Migration Record", "__App Operation Phase")
    ):
        result.add("lifecycle_schema_residue", False, "recovery ledger unavailable")
        return
    operations = conn.execute(
        'SELECT id FROM "__App Operation" WHERE status <> %s ORDER BY id',
        ("completed",),
    ).fetchall()
    if not operations:
        result.add("lifecycle_schema_residue", True, "none")
        return
    from galaxy.app_runtime import LifecycleRecoveryService
    from galaxy.db.engine import default_registry
    from galaxy.migration import MigrationService
    from galaxy.model.meta_service import MetaService

    recovery = LifecycleRecoveryService(
        conn,
        MigrationService(
            MetaService(conn, cfg.identity),
            default_registry().create_engine(cfg),
            cfg.identity,
        ),
        identity=cfg.identity,
        asset_public_root=cfg.path.parent / "public",
        asset_staging_root=cfg.path.parent / ".asset-staging",
    )
    residue = []
    failures = []
    for operation in operations:
        operation_id = str(operation["id"])
        try:
            report = recovery.reconcile(operation_id)
        except Exception as exc:
            failures.append(f"{operation_id}:{type(exc).__name__}")
            continue
        schema = [item for item in report.residue if item.kind in {"schema", "migration_record"}]
        if schema:
            residue.append(f"{operation_id}:{len(schema)}")
    ok = not residue and not failures
    detail = "none" if ok else f"count={len(residue) + len(failures)} ids={','.join(residue + failures)}"
    result.add("lifecycle_schema_residue", ok, detail)


def run_doctor(
    cfg: SiteConfig,
    *,
    connect: Callable[..., psycopg.Connection] = connect_site,
    expected_kernel_version: int | None = None,
) -> DoctorResult:
    """Run doctor checks for one site.

    Read-only: never performs DDL (section 1.2).
    """
    result = DoctorResult(site=cfg.site_name)
    _config_isolation_checks(cfg, result)
    try:
        conn = connect(cfg)
    except Exception as exc:
        result.add(
            "database_connection",
            False,
            f"{type(exc).__name__}: {exc}",
        )
        return result
    try:
        # --- connection ----------------------------------------------------
        result.add("database_connection", True,
                   f"connected to {cfg.db_name}@{cfg.db_host}")
        _database_isolation_checks(conn, cfg, result)

        # --- kernel bootstrapped? ------------------------------------------
        try:
            status = kernel_status(conn)
        except Exception as exc:
            result.add(
                "kernel_bootstrap",
                False,
                f"cannot inspect kernel: {type(exc).__name__}: {exc}",
            )
            return result
        if not status.bootstrapped:
            result.add("kernel_bootstrap", False,
                       "kernel tables missing - run bootstrap")
            _runtime_checks(conn, result)
            return result

        result.add("kernel_bootstrap", True,
                   f"kernel schema version {status.schema_version}")
        if expected_kernel_version is not None:
            result.add(
                "kernel_version_matches",
                status.schema_version == expected_kernel_version,
                f"expected {expected_kernel_version}, "
                f"found {status.schema_version}",
            )

        # --- kernel meta ---------------------------------------------------
        installed = status.kernel_meta.get("installed_metadata")
        if not installed:
            result.add("installed_metadata", False,
                       "no installed metadata snapshot")
        else:
            result.add("installed_metadata", True,
                       "installed metadata snapshot present")

        # --- bootstrap tables ----------------------------------------------
        required = {
            "__Application", "__Module Def", "__DocType", "__DocField",
            "__Metadata Version", "__Migration Record",
        }
        for table in sorted(required):
            row = conn.execute(
                "SELECT 1 FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_name = %s",
                (table,),
            ).fetchone()
            result.add(f"table {table}", row is not None)

        # --- schema signatures ---------------------------------------------
        for table in sorted(required):
            sig = schema_signature(conn, table)
            result.add(f"signature {table}", bool(sig),
                       sig[:16] if sig else "empty")

        # --- read-only guarantee -------------------------------------------
        # Detect unexpected writes during metadata reads by checking that
        # __kernel_meta updated_at did not change across a metadata read.
        before = conn.execute(
            "SELECT updated_at FROM __kernel_meta WHERE key = %s",
            ("site_name",),
        ).fetchone()
        conn.execute('SELECT 1 FROM "__DocType" LIMIT 1')
        after = conn.execute(
            "SELECT updated_at FROM __kernel_meta WHERE key = %s",
            ("site_name",),
        ).fetchone()
        result.add(
            "read_only_metadata",
            (before and after and before["updated_at"] == after["updated_at"]),
            "no writes during metadata read" if before and after else
            "cannot verify",
        )

        # --- metadata hash consistency (audit #20) --------------------------
        try:
            import json
            payload = json.loads(installed or "{}")
            hashed = payload.get("metadata_hash")
            result.add("metadata_hash_present", bool(hashed),
                       f"hash {str(hashed)[:16] if hashed else 'missing'}")
            # compare package metadata hash vs installed snapshot hash
            from galaxy.core.loader import metadata_hash
            from galaxy.core.metadata import CORE_METADATA
            pkg_hash = metadata_hash(CORE_METADATA)
            result.add(
                "package_metadata_current",
                hashed == pkg_hash,
                "snapshot matches package" if hashed == pkg_hash else
                f"PACKAGE METADATA OUTDATED: snapshot {str(hashed)[:16]} != package {pkg_hash[:16]}",
            )
        except Exception as exc:
            result.add("metadata_hash_present", False, str(exc))

        try:
            _runtime_checks(conn, result)
        except Exception as exc:
            result.add(
                "runtime isolation checks",
                False,
                f"cannot inspect runtime tables: {type(exc).__name__}: {exc}",
            )
        try:
            _schema_recovery_check(conn, cfg, result)
        except Exception as exc:
            result.add(
                "lifecycle_schema_residue",
                False,
                f"cannot inspect lifecycle schema: {type(exc).__name__}: {exc}",
            )

        return result
    finally:
        try:
            conn.rollback()
        except Exception:
            pass
        conn.close()


def doctor_site(cfg: SiteConfig) -> DoctorResult:
    return run_doctor(cfg)


def assert_doctor_healthy(cfg: SiteConfig) -> None:
    """Raise if doctor reports unhealthy (used by CLI exit code)."""
    result = run_doctor(cfg)
    if not result.healthy:
        raise SystemExit(result.render())
