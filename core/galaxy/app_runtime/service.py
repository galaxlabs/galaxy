"""Filesystem application creation, discovery, and validation service."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg

from galaxy.assets import AssetManifest, AssetRoot, AssetService
from galaxy.config import SiteIdentity
from galaxy.core.loader import install_core_metadata
from galaxy.database import assert_connection_identity
from galaxy.db.identifiers import InvalidIdentifierError, default_policy
from galaxy.fixtures import FixtureService
from galaxy.migration import MigrationApproval, MigrationService
from galaxy.migration.models import canonical_hash
from galaxy.website import WebsiteRoot, WebsiteRoutePlan, WebsiteRouteService

from .catalog import AppCatalog, AppCatalogError
from .manifest import ManifestError, parse_manifest
from .metadata_loader import AppMetadataLoader, CandidateMetadata
from .models import AppCreateSpec, AppLifecyclePlan, DiscoveredApp, ValidationReport
from .semver import SemVer, VersionConstraint, VersionError


class AppServiceError(ValueError):
    """Raised when an application service operation cannot be completed."""


class AppService:
    def __init__(
        self,
        roots: tuple[str | Path, ...] | list[str | Path],
        *,
        conn: psycopg.Connection | None = None,
        migration_service: MigrationService | None = None,
        identity: SiteIdentity | None = None,
        framework_version: str = "0.1.0",
        asset_public_root: str | Path | None = None,
        asset_staging_root: str | Path | None = None,
        injection_hook: Callable[[str, str], None] | None = None,
        lease_seconds: int = 300,
    ) -> None:
        self.catalog = AppCatalog(roots)
        self.conn = conn
        self.migration_service = migration_service
        derived = migration_service.identity if migration_service is not None else None
        if identity is not None and derived is not None and identity != derived:
            raise AppServiceError("AppService and MigrationService identities do not match")
        self.identity = identity or derived
        if conn is not None or migration_service is not None:
            if conn is None or migration_service is None or self.identity is None:
                raise AppServiceError(
                    "persistent lifecycle requires conn, migration_service, and identity"
                )
            assert_connection_identity(conn, self.identity, require_kernel=True)
        self.framework_version = str(SemVer.parse(framework_version))
        self.tenancy_mode = (
            self.identity.tenancy_mode if self.identity is not None else None
        )
        self.asset_public_root = self._bound_root(asset_public_root, "public")
        self.asset_staging_root = self._bound_root(
            asset_staging_root, ".asset-staging"
        )
        self.injection_hook = injection_hook
        self.lease_seconds = lease_seconds

    def create_app(self, spec: AppCreateSpec, root: str | Path | None = None) -> DiscoveredApp:
        selected_root = Path(root).resolve(strict=False) if root is not None else None
        if selected_root is None:
            if len(self.catalog.roots) != 1:
                raise AppServiceError("root is required when more than one application root is configured")
            selected_root = self.catalog.roots[0]
        if selected_root not in self.catalog.roots:
            raise AppServiceError("creation root is not a configured application root")
        if not selected_root.is_dir():
            raise AppServiceError(f"application root does not exist: {selected_root}")
        try:
            default_policy().validate(spec.app_name, "app")
            SemVer.parse(spec.version)
            minimum = SemVer.parse(spec.framework.min)
            maximum = SemVer.parse(spec.framework.max)
        except (InvalidIdentifierError, VersionError) as exc:
            raise AppServiceError(str(exc)) from exc
        if minimum > maximum:
            raise AppServiceError("framework min must not exceed max")
        if (
            not isinstance(spec.label, str)
            or not spec.label.strip()
            or spec.label != spec.label.strip()
            or not isinstance(spec.publisher, str)
            or not spec.publisher.strip()
            or spec.publisher != spec.publisher.strip()
        ):
            raise AppServiceError("label and publisher must not be empty")
        target = selected_root / spec.app_name
        if os.path.lexists(target):
            raise AppServiceError(f"application path already exists: {target}")

        payload = {
            "schema_version": 1,
            "app_name": spec.app_name,
            "label": spec.label,
            "version": spec.version,
            "publisher": spec.publisher,
            "framework": {"min": spec.framework.min, "max": spec.framework.max},
            "dependencies": [],
            "required_db_capabilities": [],
            "tenancy_compatibility": ["database_per_site"],
            "modules": [],
            "fixture_sets": [],
            "public_assets": [],
            "www_pages": [],
        }
        temporary = Path(tempfile.mkdtemp(prefix=f".{spec.app_name}-", dir=selected_root))
        try:
            (temporary / "app.json").write_text(
                json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            for directory in ("fixtures", "modules", "public", "www"):
                (temporary / directory).mkdir()
            os.rename(temporary, target)
        except FileExistsError as exc:
            raise AppServiceError(f"application path already exists: {target}") from exc
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
        manifest = parse_manifest(target / "app.json")
        return DiscoveredApp(selected_root, target.resolve(), manifest)

    def discover(self) -> tuple[DiscoveredApp, ...]:
        return self.catalog.discover()

    def discover_apps(self) -> tuple[DiscoveredApp, ...]:
        return self.discover()

    def validate_app(self, path: str | Path) -> ValidationReport:
        app_path = Path(path).resolve(strict=False)
        if not any(AppCatalog._contained(app_path, root) for root in self.catalog.roots):
            return ValidationReport(app_path, errors=("application path is outside configured roots",))
        try:
            manifest = parse_manifest(app_path / "app.json")
        except (ManifestError, AppCatalogError, OSError) as exc:
            return ValidationReport(app_path, errors=(str(exc),))
        return ValidationReport(app_path, manifest=manifest)

    def plan_install(
        self, path: str | Path, *, requested_by: str = "Administrator"
    ) -> AppLifecyclePlan:
        return self._plan(path, "install", requested_by)

    def plan_upgrade(
        self, path: str | Path, *, requested_by: str = "Administrator"
    ) -> AppLifecyclePlan:
        return self._plan(path, "upgrade", requested_by)

    def install_app(
        self,
        plan_hash: str,
        *,
        executed_by: str = "Administrator",
        approval: MigrationApproval | None = None,
    ) -> dict[str, Any]:
        return self._apply_lifecycle(plan_hash, "install", executed_by, approval)

    def upgrade_app(
        self,
        plan_hash: str,
        *,
        executed_by: str = "Administrator",
        approval: MigrationApproval | None = None,
    ) -> dict[str, Any]:
        return self._apply_lifecycle(plan_hash, "upgrade", executed_by, approval)

    def uninstall_app(self, app_name: str, *, executed_by: str = "Administrator") -> dict[str, Any]:
        self._require_lifecycle()
        row = self._installed(app_name)
        if row is None:
            raise AppServiceError(f"application {app_name!r} is not installed")
        dependent = self.conn.execute(
            'SELECT d.app_name FROM "__Installed App Dependency" d '
            'JOIN "__Installed Application" a ON a.app_name = d.app_name '
            'WHERE d.dependency_app = %s AND a.enabled = TRUE ORDER BY d.app_name',
            (app_name,),
        ).fetchall()
        if dependent:
            names = ", ".join(item["app_name"] for item in dependent)
            raise AppServiceError(f"uninstall blocked; {app_name} is required by {names}")
        self.conn.commit()
        operation_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        with self.conn.transaction():
            self.conn.execute(
                'UPDATE "__Installed Application" SET enabled = FALSE, status = %s, '
                'disabled_at = %s, updated_at = %s WHERE app_name = %s',
                ("disabled", now, now, app_name),
            )
            self._deactivate(app_name, now)
            self._record_immediate(operation_id, "disable", row, executed_by, now)
        self.migration_service.meta_service.invalidate()
        return self.operation_status(operation_id)

    def enable_app(self, app_name: str, *, executed_by: str = "Administrator") -> dict[str, Any]:
        self._require_lifecycle()
        installed = self._installed(app_name)
        if installed is None:
            raise AppServiceError(f"application {app_name!r} is not installed")
        app = self._discover_path(installed["source_path"])
        if app.manifest.version != installed["installed_version"]:
            raise AppServiceError("installed source version changed; plan an upgrade instead")
        self._validate_compatibility(app.manifest, upgrading=app_name)
        collisions = self.conn.execute(
            'SELECT disabled.route FROM "__Website Route Registry" disabled '
            'JOIN "__Website Route Registry" active '
            'ON active.canonical_route = disabled.canonical_route AND active.active = TRUE '
            'WHERE disabled.app_name = %s AND disabled.active = FALSE '
            'AND active.app_name <> %s LIMIT 1',
            (app_name, app_name),
        ).fetchone()
        if collisions:
            raise AppServiceError(f"website route collision: {collisions['route']}")
        self.conn.commit()
        operation_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        with self.conn.transaction():
            self.conn.execute(
                'UPDATE "__Installed Application" SET enabled = TRUE, status = %s, '
                'disabled_at = NULL, updated_at = %s WHERE app_name = %s',
                ("installed", now, app_name),
            )
            self.conn.execute(
                'UPDATE "__Installed Metadata Generation" SET active = TRUE, '
                'activated_at = %s, deactivated_at = NULL WHERE id = %s',
                (now, installed["active_generation"]),
            )
            for table in ('"__Asset Manifest"', '"__Website Route Registry"'):
                self.conn.execute(
                    f"UPDATE {table} SET active = TRUE, status = 'active', "
                    "deactivated_at = NULL WHERE app_name = %s AND operation_id = "
                    '(SELECT operation_id FROM "__Installed Metadata Generation" WHERE id = %s)',
                    (app_name, installed["active_generation"]),
                )
            self._record_immediate(operation_id, "enable", installed, executed_by, now)
        self.migration_service.meta_service.invalidate()
        return self.operation_status(operation_id)

    def installed(self, app_name: str | None = None) -> dict[str, Any] | list[dict[str, Any]]:
        self._require_lifecycle()
        if app_name is not None:
            row = self._installed(app_name)
            if row is None:
                raise AppServiceError(f"application {app_name!r} is not installed")
            return dict(row)
        return [
            dict(row) for row in self.conn.execute(
                'SELECT * FROM "__Installed Application" ORDER BY app_name'
            ).fetchall()
        ]

    list_installed = installed

    def operation_status(self, operation_id_or_hash: str) -> dict[str, Any]:
        self._require_lifecycle()
        row = self.conn.execute(
            'SELECT * FROM "__App Operation" WHERE id::text = %s OR plan_hash = %s',
            (operation_id_or_hash, operation_id_or_hash),
        ).fetchone()
        if row is None:
            raise AppServiceError("unknown application operation")
        self._assert_operation_identity(row)
        return dict(row)

    def operation_history(self, app_name: str | None = None, *, limit: int = 100) -> list[dict[str, Any]]:
        self._require_lifecycle()
        if limit < 1 or limit > 1000:
            raise ValueError("history limit must be between 1 and 1000")
        if app_name is None:
            rows = self.conn.execute(
                'SELECT * FROM "__App Operation" ORDER BY created_at DESC LIMIT %s',
                (limit,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                'SELECT * FROM "__App Operation" WHERE app_name = %s '
                'ORDER BY created_at DESC LIMIT %s',
                (app_name, limit),
            ).fetchall()
        result = []
        for row in rows:
            self._assert_operation_identity(row)
            result.append(dict(row))
        return result

    history = operation_history

    def _plan(self, path: str | Path, operation: str, requested_by: str) -> AppLifecyclePlan:
        self._require_lifecycle()
        app = self._discover_path(path)
        installed = self._installed(app.manifest.app_name)
        if operation == "install" and installed is not None:
            raise AppServiceError(f"application {app.manifest.app_name!r} is already installed")
        if operation == "upgrade" and installed is None:
            raise AppServiceError(f"application {app.manifest.app_name!r} is not installed")
        if installed and SemVer.parse(app.manifest.version) <= SemVer.parse(installed["installed_version"]):
            raise AppServiceError("upgrade version must be newer than the installed version")
        candidate = AppMetadataLoader(self.migration_service.meta_service).load(app.path, app.manifest)
        self._validate_compatibility(app.manifest, upgrading=app.manifest.app_name if installed else None)
        migration = self.migration_service.preview_bundles(candidate.bundles)
        assets = self._asset_manifest(app)
        routes = self._route_plan(app)
        self._validate_route_collisions(app.manifest.app_name, routes)
        fixtures = FixtureService(
            self.conn,
            self.identity,
            self.migration_service.meta_service,
            {item.doctype: item for item in candidate.bundles},
        ).load_selected(app.path, app.manifest)
        warnings = [*migration.warnings, *self._removed_warnings(app.manifest.app_name, candidate)]
        payload = {
            "site_fingerprint": self.identity.fingerprint,
            "operation": operation,
            "app_name": app.manifest.app_name,
            "from_version": installed["installed_version"] if installed else None,
            "to_version": app.manifest.version,
            "source_path": str(app.path),
            "manifest_hash": app.manifest.manifest_hash,
            "metadata_hash": candidate.metadata_hash,
            "migration_plan_hash": migration.plan_hash,
            "migration_operations": [item.to_dict() for item in migration.operations],
            "fixture_hashes": [item.fixture_hash for item in fixtures],
            "asset_manifest_hash": assets.manifest_hash,
            "route_plan_hash": routes.plan_hash,
            "dependencies": [
                {"app_name": item.app_name, "version": item.version}
                for item in app.manifest.dependencies
            ],
            "warnings": warnings,
        }
        plan_hash = canonical_hash(payload)
        operation_id = str(uuid.uuid4())
        self.conn.execute(
            'INSERT INTO "__App Operation" (id, operation, app_name, from_version, '
            'to_version, status, phase, plan_hash, source_path, manifest_hash, '
            'metadata_hash, plan_json, warnings_json, requested_by, migration_plan_hash, '
            'expected_schema_hash, fixture_hashes_json, asset_manifest_hash, '
            'route_plan_hash, heartbeat_at) VALUES '
            '(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, '
            '%s, %s, %s, %s, %s, %s) '
            'ON CONFLICT (plan_hash) DO NOTHING',
            (
                operation_id, operation, app.manifest.app_name,
                payload["from_version"], app.manifest.version, "planned", "validate",
                plan_hash, str(app.path), app.manifest.manifest_hash,
                candidate.metadata_hash, json.dumps(payload, sort_keys=True),
                json.dumps(warnings), requested_by, migration.plan_hash,
                migration.schema_hash, json.dumps(payload["fixture_hashes"]),
                assets.manifest_hash, routes.plan_hash, datetime.now(UTC),
            ),
        )
        self.conn.commit()
        row = self.conn.execute(
            'SELECT id FROM "__App Operation" WHERE plan_hash = %s', (plan_hash,)
        ).fetchone()
        self._ensure_planned_inventory(str(row["id"]), assets)
        self._ensure_validate_checkpoint(str(row["id"]), app.manifest.manifest_hash)
        return AppLifecyclePlan(
            str(row["id"]), operation, app.manifest.app_name, payload["from_version"],
            app.manifest.version, plan_hash, migration.plan_hash, migration.risk,
            tuple(warnings), payload,
        )

    def _apply_lifecycle(
        self,
        plan_hash: str,
        operation: str,
        executed_by: str,
        approval: MigrationApproval | None,
    ) -> dict[str, Any]:
        self._require_lifecycle()
        stored = self.conn.execute(
            'SELECT * FROM "__App Operation" WHERE plan_hash = %s', (plan_hash,)
        ).fetchone()
        self.conn.commit()
        if stored is None or stored["operation"] != operation or stored["status"] != "planned":
            raise AppServiceError("unknown, consumed, or mismatched application plan hash")
        self._assert_operation_identity(stored)
        operation_id = str(stored["id"])
        current_phase = "validate"
        self._enter_phase(operation_id, current_phase, stored["manifest_hash"])
        try:
            app = self._discover_path(stored["source_path"])
            candidate = AppMetadataLoader(self.migration_service.meta_service).load(
                app.path, app.manifest
            )
            rebuilt = self._rebuild_payload(operation, app, candidate)
            if canonical_hash(rebuilt) != plan_hash:
                raise AppServiceError(
                    "stale application plan; source, dependencies, routes, or schema changed"
                )
            self._succeed_phase(operation_id, current_phase, app.manifest.manifest_hash)
        except Exception as exc:
            self._fail_phase(operation_id, current_phase, exc)
            raise
        lock_key = self._lifecycle_lock_key(app.manifest.app_name)
        locked = self.conn.execute("SELECT pg_try_advisory_lock(%s) AS locked", (lock_key,)).fetchone()
        self.conn.commit()
        if not locked["locked"]:
            error = AppServiceError("another application lifecycle operation holds the lock")
            self._fail_phase(operation_id, current_phase, error)
            raise error
        try:
            current_phase = "migration"
            self._enter_phase(operation_id, current_phase, stored["expected_schema_hash"])
            migration_record = self.migration_service.apply_bundles(
                rebuilt["migration_plan_hash"], approval=approval,
                executed_by=executed_by, request_id=operation_id,
                operation_id=operation_id,
            )
            self._succeed_phase(
                operation_id, current_phase, migration_record["schema_hash_after"]
            )
            self._inject("after_migration", operation_id)

            current_phase = "fixtures"
            fixture_expected = canonical_hash(rebuilt["fixture_hashes"])
            self._enter_phase(operation_id, current_phase, fixture_expected)
            fixture_service = FixtureService(
                self.conn,
                self.identity,
                self.migration_service.meta_service,
                {item.doctype: item for item in candidate.bundles},
            )
            for fixture_set in fixture_service.load_selected(app.path, app.manifest):
                fixture_plan = fixture_service.preview(app.manifest.app_name, fixture_set)
                result = fixture_service.sync(
                    app.manifest.app_name,
                    fixture_set,
                    fixture_plan.plan_hash,
                    executed_by=executed_by,
                    operation_id=operation_id,
                )
                if result.status != "applied":
                    raise AppServiceError(f"fixture set {fixture_set.name} has conflicts")
                self._heartbeat(operation_id)
                self._inject(f"after_fixture:{fixture_set.name}", operation_id)
            self._succeed_phase(operation_id, current_phase, fixture_expected)
            self._inject("after_fixtures", operation_id)

            assets = self._asset_manifest(app)
            routes = self._route_plan(app)
            self._validate_route_collisions(app.manifest.app_name, routes)
            generation_id = self._stage_candidate_metadata(stored, app, candidate, assets)

            current_phase = "asset_stage"
            self._enter_phase(operation_id, current_phase, assets.manifest_hash)
            if assets.entries:
                self._require_asset_roots()
                self._asset_service(app).stage(assets, self.asset_staging_root)
                self._verify_artifacts(operation_id, "staged")
            self._succeed_phase(operation_id, current_phase, assets.manifest_hash)
            self._inject("after_asset_stage", operation_id)

            current_phase = "asset_publish"
            self._enter_phase(operation_id, current_phase, assets.manifest_hash)
            if assets.entries:
                self._asset_service(app).publish(assets, self.asset_public_root)
                self._verify_artifacts(operation_id, "published")
            self._succeed_phase(operation_id, current_phase, assets.manifest_hash)
            self._inject("after_asset_publication", operation_id)

            current_phase = "route_stage"
            self._enter_phase(operation_id, current_phase, routes.plan_hash)
            self._stage_candidate_routes(stored, app, routes)
            self._succeed_phase(operation_id, current_phase, routes.plan_hash)
            self._inject("after_route_stage", operation_id)

            current_phase = "activation"
            self._enter_phase(operation_id, current_phase, candidate.metadata_hash)
            self._inject("pre_activation", operation_id)
            self._activate_candidate(stored, app, candidate, generation_id, executed_by)
            self._succeed_phase(operation_id, current_phase, candidate.metadata_hash)
            self._enter_phase(operation_id, "completed", plan_hash)
            self._succeed_phase(operation_id, "completed", plan_hash, completed=True)
        except Exception as exc:
            self._fail_phase(operation_id, current_phase, exc)
            self.migration_service.meta_service.invalidate()
            raise
        finally:
            self.conn.execute("SELECT pg_advisory_unlock(%s)", (lock_key,))
            self.conn.commit()
        self.migration_service.meta_service.invalidate()
        return self.operation_status(operation_id)

    def _rebuild_payload(
        self, operation: str, app: DiscoveredApp, candidate: CandidateMetadata
    ) -> dict[str, Any]:
        installed = self._installed(app.manifest.app_name)
        if operation == "install" and installed is not None:
            raise AppServiceError("install target became installed after planning")
        if operation == "upgrade" and installed is None:
            raise AppServiceError("upgrade target is no longer installed")
        self._validate_compatibility(
            app.manifest, upgrading=app.manifest.app_name if installed else None
        )
        migration = self.migration_service.preview_bundles(candidate.bundles)
        assets = self._asset_manifest(app)
        routes = self._route_plan(app)
        self._validate_route_collisions(app.manifest.app_name, routes)
        fixtures = FixtureService(
            self.conn,
            self.identity,
            self.migration_service.meta_service,
            {item.doctype: item for item in candidate.bundles},
        ).load_selected(app.path, app.manifest)
        warnings = [*migration.warnings, *self._removed_warnings(app.manifest.app_name, candidate)]
        return {
            "site_fingerprint": self.identity.fingerprint,
            "operation": operation,
            "app_name": app.manifest.app_name,
            "from_version": installed["installed_version"] if installed else None,
            "to_version": app.manifest.version,
            "source_path": str(app.path),
            "manifest_hash": app.manifest.manifest_hash,
            "metadata_hash": candidate.metadata_hash,
            "migration_plan_hash": migration.plan_hash,
            "migration_operations": [item.to_dict() for item in migration.operations],
            "fixture_hashes": [item.fixture_hash for item in fixtures],
            "asset_manifest_hash": assets.manifest_hash,
            "route_plan_hash": routes.plan_hash,
            "dependencies": [
                {"app_name": item.app_name, "version": item.version}
                for item in app.manifest.dependencies
            ],
            "warnings": warnings,
        }

    def _validate_compatibility(self, manifest, *, upgrading: str | None) -> None:
        framework = SemVer.parse(self.framework_version)
        if not (
            SemVer.parse(manifest.framework.min)
            <= framework
            <= SemVer.parse(manifest.framework.max)
        ):
            raise AppServiceError(
                f"application requires framework {manifest.framework.min}..{manifest.framework.max}"
            )
        if self.tenancy_mode not in manifest.tenancy_compatibility:
            raise AppServiceError(
                f"application does not support tenancy mode {self.tenancy_mode!r}"
            )
        missing = [
            name for name in manifest.required_db_capabilities
            if not self.migration_service.engine_handle.dialect.supports(name)
        ]
        if missing:
            raise AppServiceError(f"database lacks required capabilities: {missing}")
        for dependency in manifest.dependencies:
            row = self._installed(dependency.app_name)
            if row is None or not row["enabled"]:
                raise AppServiceError(
                    f"{manifest.app_name} requires enabled dependency {dependency.app_name}"
                )
            if not VersionConstraint.parse(dependency.version).matches(row["installed_version"]):
                raise AppServiceError(
                    f"{manifest.app_name} requires {dependency.app_name} {dependency.version}, "
                    f"found {row['installed_version']}"
                )
        if upgrading:
            reverse = self.conn.execute(
                'SELECT d.app_name, d.version_constraint FROM "__Installed App Dependency" d '
                'JOIN "__Installed Application" a ON a.app_name = d.app_name '
                'WHERE d.dependency_app = %s AND a.enabled = TRUE ORDER BY d.app_name',
                (upgrading,),
            ).fetchall()
            for item in reverse:
                if not VersionConstraint.parse(item["version_constraint"]).matches(manifest.version):
                    raise AppServiceError(
                        f"upgrade blocked: {item['app_name']} requires "
                        f"{upgrading} {item['version_constraint']}"
                    )

    def _asset_service(self, app: DiscoveredApp) -> AssetService:
        roots = []
        if app.manifest.public_assets:
            roots.append(
                AssetRoot(
                    app.manifest.app_name,
                    app.path / "public",
                    source_identity=f"{app.manifest.app_name}:{app.manifest.version}",
                )
            )
        return AssetService(roots, identity=self.identity)

    def _asset_manifest(self, app: DiscoveredApp) -> AssetManifest:
        manifest = self._asset_service(app).build_manifest()
        selected = {
            item.removeprefix("public/").rstrip("/")
            for item in app.manifest.public_assets
        }
        if not selected:
            return manifest
        entries = tuple(
            entry for entry in manifest.entries
            if any(
                entry.relative_path == item or entry.relative_path.startswith(item + "/")
                for item in selected
            )
        )
        matched = {
            item for item in selected
            if any(
                entry.relative_path == item or entry.relative_path.startswith(item + "/")
                for entry in entries
            )
        }
        if matched != selected:
            raise AppServiceError(f"declared public assets are missing: {sorted(selected - matched)}")
        payload = [
            {
                "logical_key": item.logical_key,
                "output_url": item.output_url,
                "sha256": item.sha256,
                "size": item.size,
            }
            for item in entries
        ]
        return AssetManifest(
            entries,
            canonical_hash(
                {"site_fingerprint": self.identity.fingerprint, "entries": payload}
            ),
            self.identity.fingerprint,
            "site",
        )

    def _route_plan(self, app: DiscoveredApp) -> WebsiteRoutePlan:
        roots = []
        if app.manifest.www_pages:
            roots.append(
                WebsiteRoot(
                    app.manifest.app_name,
                    app.path / "www",
                    source_identity=f"{app.manifest.app_name}:{app.manifest.version}",
                )
            )
        plan = WebsiteRouteService(roots, identity=self.identity).build_plan()
        selected = {item.removeprefix("www/") for item in app.manifest.www_pages}
        if not selected:
            return plan
        entries = tuple(item for item in plan.entries if item.relative_path in selected)
        found = {item.relative_path for item in entries}
        if found != selected:
            raise AppServiceError(f"declared website pages are missing: {sorted(selected - found)}")
        payload = [
            {"route": item.route, "sha256": item.sha256, "path": item.relative_path}
            for item in entries
        ]
        return WebsiteRoutePlan(
            entries,
            canonical_hash(
                {"site_fingerprint": self.identity.fingerprint, "entries": payload}
            ),
            self.identity.fingerprint,
            "site",
        )

    def _validate_route_collisions(self, app_name: str, routes: WebsiteRoutePlan) -> None:
        for entry in routes.entries:
            collision = self.conn.execute(
                'SELECT app_name FROM "__Website Route Registry" '
                'WHERE canonical_route = %s AND active = TRUE AND app_name <> %s',
                (entry.route.casefold(), app_name),
            ).fetchone()
            if collision:
                raise AppServiceError(
                    f"website route collision {entry.route!r} with {collision['app_name']}"
                )

    def _stage_candidate_metadata(
        self,
        operation,
        app: DiscoveredApp,
        candidate: CandidateMetadata,
        assets: AssetManifest,
    ) -> str:
        operation_id = str(operation["id"])
        generation_id = str(uuid.uuid4())
        asset_payload = [
            {
                "logical_key": item.logical_key,
                "output_url": item.output_url,
                "sha256": item.sha256,
                "size": item.size,
            }
            for item in assets.entries
        ]
        asset_manifest_payload = {
            "site_fingerprint": self.identity.fingerprint,
            "entries": asset_payload,
        }
        with self.conn.transaction():
            row = self.conn.execute(
                'SELECT id FROM "__Installed Metadata Generation" '
                'WHERE app_name = %s AND generation_hash = %s',
                (app.manifest.app_name, candidate.metadata_hash),
            ).fetchone()
            if row:
                generation_id = str(row["id"])
            else:
                self.conn.execute(
                    'INSERT INTO "__Installed Metadata Generation" '
                    '(id, app_name, app_version, generation_hash, metadata_json, active, '
                    'status, operation_id) VALUES (%s, %s, %s, %s, %s, FALSE, %s, %s)',
                    (
                        generation_id,
                        app.manifest.app_name,
                        app.manifest.version,
                        candidate.metadata_hash,
                        json.dumps(candidate.payload, sort_keys=True),
                        "candidate",
                        operation_id,
                    ),
                )
            self.conn.execute(
                'INSERT INTO "__Asset Manifest" (id, app_name, app_version, '
                'manifest_hash, manifest_json, status, active, operation_id, staged_at) '
                'VALUES (%s, %s, %s, %s, %s, %s, FALSE, %s, %s) '
                'ON CONFLICT (app_name, app_version, manifest_hash) DO UPDATE SET '
                'manifest_json = EXCLUDED.manifest_json, status = EXCLUDED.status, '
                'operation_id = EXCLUDED.operation_id, staged_at = EXCLUDED.staged_at '
                'WHERE "__Asset Manifest".active = FALSE',
                (
                    str(uuid.uuid4()),
                    app.manifest.app_name,
                    app.manifest.version,
                    assets.manifest_hash,
                    json.dumps(asset_manifest_payload, sort_keys=True),
                    "candidate",
                    operation_id,
                    datetime.now(UTC),
                ),
            )
            self.conn.execute(
                'UPDATE "__App Operation" SET candidate_generation = %s, '
                'updated_at = %s WHERE id = %s',
                (generation_id, datetime.now(UTC), operation_id),
            )
        return generation_id

    def _stage_candidate_routes(
        self, operation, app: DiscoveredApp, routes: WebsiteRoutePlan
    ) -> None:
        operation_id = str(operation["id"])
        with self.conn.transaction():
            self.conn.execute(
                'DELETE FROM "__Website Route Registry" '
                'WHERE operation_id = %s AND active = FALSE',
                (operation_id,),
            )
            for entry in routes.entries:
                route_payload = {
                    "route": entry.route,
                    "relative_path": entry.relative_path,
                    "sha256": entry.sha256,
                    "size": entry.size,
                }
                self.conn.execute(
                    'INSERT INTO "__Website Route Registry" '
                    '(id, route, canonical_route, app_name, app_version, source_path, '
                    'content_hash, route_json, status, active, operation_id) '
                    'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, FALSE, %s)',
                    (
                        str(uuid.uuid4()), entry.route, entry.route.casefold(),
                        app.manifest.app_name, app.manifest.version,
                        entry.relative_path, entry.sha256,
                        json.dumps(route_payload, sort_keys=True), "candidate",
                        operation_id,
                    ),
                )

    def _activate_candidate(
        self,
        operation,
        app: DiscoveredApp,
        candidate: CandidateMetadata,
        generation_id: str,
        executed_by: str,
    ) -> None:
        now = datetime.now(UTC)
        with self.conn.transaction():
            core_snapshot = self.conn.execute(
                "SELECT value FROM __kernel_meta WHERE key = 'installed_metadata'"
            ).fetchone()
            install_core_metadata(
                self.conn,
                site_name=self.migration_service.site,
                metadata=candidate.payload,
                auto_commit=False,
            )
            if core_snapshot is not None:
                self.conn.execute(
                    "UPDATE __kernel_meta SET value = %s, updated_at = now() "
                    "WHERE key = 'installed_metadata'",
                    (core_snapshot["value"],),
                )
            self._deactivate(app.manifest.app_name, now)
            self.conn.execute(
                'UPDATE "__Installed Metadata Generation" SET active = TRUE, '
                'status = %s, activated_at = %s, deactivated_at = NULL '
                'WHERE id = %s AND operation_id = %s',
                ("active", now, generation_id, operation["id"]),
            )
            self.conn.execute(
                'UPDATE "__Asset Manifest" SET active = TRUE, status = %s, '
                'published_at = %s, deactivated_at = NULL '
                'WHERE operation_id = %s',
                ("active", now, operation["id"]),
            )
            self.conn.execute(
                'UPDATE "__Website Route Registry" SET active = TRUE, status = %s, '
                'activated_at = %s, deactivated_at = NULL '
                'WHERE operation_id = %s',
                ("active", now, operation["id"]),
            )
            dependency_payload = [
                {"app_name": item.app_name, "version": item.version}
                for item in app.manifest.dependencies
            ]
            self.conn.execute(
                'INSERT INTO "__Installed Application" '
                '(id, app_name, application, installed_version, enabled, status, '
                'manifest_hash, metadata_hash, active_generation, source_path, '
                'dependency_json, capabilities_json, tenancy_json, operation_id, '
                'installed_at, updated_at) VALUES '
                '(%s, %s, %s, %s, TRUE, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) '
                'ON CONFLICT (app_name) DO UPDATE SET application = EXCLUDED.application, '
                'installed_version = EXCLUDED.installed_version, enabled = TRUE, '
                'status = EXCLUDED.status, manifest_hash = EXCLUDED.manifest_hash, '
                'metadata_hash = EXCLUDED.metadata_hash, active_generation = EXCLUDED.active_generation, '
                'source_path = EXCLUDED.source_path, dependency_json = EXCLUDED.dependency_json, '
                'capabilities_json = EXCLUDED.capabilities_json, tenancy_json = EXCLUDED.tenancy_json, '
                'operation_id = EXCLUDED.operation_id, '
                'updated_at = EXCLUDED.updated_at, disabled_at = NULL, error_code = NULL, '
                'error_message = NULL',
                (
                    str(uuid.uuid4()), app.manifest.app_name, app.manifest.label,
                    app.manifest.version, "installed", app.manifest.manifest_hash,
                    candidate.metadata_hash, generation_id, str(app.path),
                    json.dumps(dependency_payload, sort_keys=True),
                    json.dumps(app.manifest.required_db_capabilities),
                    json.dumps(app.manifest.tenancy_compatibility), operation["id"], now, now,
                ),
            )
            self.conn.execute(
                'DELETE FROM "__Installed App Dependency" WHERE app_name = %s',
                (app.manifest.app_name,),
            )
            for dependency in app.manifest.dependencies:
                resolved = self._installed(dependency.app_name)
                snapshot = {
                    "app_name": dependency.app_name,
                    "constraint": dependency.version,
                    "resolved_version": resolved["installed_version"],
                }
                self.conn.execute(
                    'INSERT INTO "__Installed App Dependency" '
                    '(id, app_name, dependency_app, version_constraint, resolved_version, '
                    'dependency_hash, snapshot_json, status, operation_id) '
                    'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)',
                    (
                        str(uuid.uuid4()), app.manifest.app_name, dependency.app_name,
                        dependency.version, resolved["installed_version"],
                        canonical_hash(snapshot), json.dumps(snapshot, sort_keys=True),
                        "active", operation["id"],
                    ),
                )

    def _removed_warnings(
        self, app_name: str, candidate: CandidateMetadata
    ) -> list[str]:
        installed = self._installed(app_name)
        if installed is None:
            return []
        old = self.conn.execute(
            'SELECT name FROM "__DocType" WHERE application = %s ORDER BY name',
            (installed["application"],),
        ).fetchall()
        removed = sorted(
            {item["name"] for item in old} - {item.doctype for item in candidate.bundles}
        )
        return [
            f"removed standard DocType {name!r} retained as deprecated; explicit review required"
            for name in removed
        ]

    def _deactivate(self, app_name: str, now: datetime) -> None:
        self.conn.execute(
            'UPDATE "__Installed Metadata Generation" SET active = FALSE, status = %s, '
            'deactivated_at = %s WHERE app_name = %s AND active = TRUE',
            ("inactive", now, app_name),
        )
        for table in ('"__Asset Manifest"', '"__Website Route Registry"'):
            self.conn.execute(
                f"UPDATE {table} SET active = FALSE, status = 'inactive', "
                "deactivated_at = %s WHERE app_name = %s AND active = TRUE",
                (now, app_name),
            )

    def _ensure_validate_checkpoint(self, operation_id: str, expected_hash: str) -> None:
        row = self.conn.execute(
            'SELECT 1 FROM "__App Operation Phase" '
            'WHERE operation_id = %s AND phase = %s',
            (operation_id, "validate"),
        ).fetchone()
        if row:
            self.conn.commit()
            return
        now = datetime.now(UTC)
        self.conn.execute(
            'INSERT INTO "__App Operation Phase" '
            '(id, operation_id, phase, attempt, status, expected_hash, actual_hash, '
            'entered_at, finished_at, details_json) VALUES '
            '(%s, %s, %s, 1, %s, %s, %s, %s, %s, %s)',
            (
                str(uuid.uuid4()), operation_id, "validate", "succeeded",
                expected_hash, expected_hash, now, now,
                json.dumps({"site_fingerprint": self.identity.fingerprint}),
            ),
        )
        self.conn.commit()

    def _enter_phase(
        self, operation_id: str, phase: str, expected_hash: str | None
    ) -> None:
        now = datetime.now(UTC)
        lease_expires = now + timedelta(seconds=self.lease_seconds)
        attempt = self.conn.execute(
            'SELECT COALESCE(MAX(attempt), 0) + 1 AS attempt '
            'FROM "__App Operation Phase" WHERE operation_id = %s AND phase = %s',
            (operation_id, phase),
        ).fetchone()["attempt"]
        self.conn.execute(
            'INSERT INTO "__App Operation Phase" '
            '(id, operation_id, phase, attempt, status, expected_hash, entered_at, '
            'details_json) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)',
            (
                str(uuid.uuid4()), operation_id, phase, attempt, "running",
                expected_hash, now,
                json.dumps({"site_fingerprint": self.identity.fingerprint}),
            ),
        )
        self.conn.execute(
            'UPDATE "__App Operation" SET phase = %s, status = %s, '
            'started_at = COALESCE(started_at, %s), updated_at = %s, '
            'heartbeat_at = %s, lease_owner = requested_by, lease_expires_at = %s, '
            'attempt_count = attempt_count + %s, error_code = NULL, '
            'error_message = NULL WHERE id = %s',
            (
                phase, "running", now, now, now, lease_expires,
                1 if phase == "validate" else 0, operation_id,
            ),
        )
        self.conn.commit()

    def _succeed_phase(
        self,
        operation_id: str,
        phase: str,
        actual_hash: str | None,
        *,
        completed: bool = False,
    ) -> None:
        now = datetime.now(UTC)
        self.conn.execute(
            'UPDATE "__App Operation Phase" SET status = %s, actual_hash = %s, '
            'finished_at = %s, error_code = NULL, error_message = NULL '
            'WHERE operation_id = %s AND phase = %s AND attempt = '
            '(SELECT MAX(attempt) FROM "__App Operation Phase" '
            'WHERE operation_id = %s AND phase = %s)',
            ("succeeded", actual_hash, now, operation_id, phase, operation_id, phase),
        )
        self.conn.execute(
            'UPDATE "__App Operation" SET status = %s, phase = %s, '
            'actual_schema_hash = CASE WHEN %s = %s THEN %s ELSE actual_schema_hash END, '
            'heartbeat_at = %s, updated_at = %s, finished_at = %s, '
            'lease_owner = CASE WHEN %s THEN NULL ELSE lease_owner END, '
            'lease_expires_at = %s, error_code = NULL, '
            'error_message = NULL WHERE id = %s',
            (
                "completed" if completed else "running", phase,
                phase, "migration", actual_hash, now, now,
                now if completed else None, completed,
                None if completed else now + timedelta(seconds=self.lease_seconds),
                operation_id,
            ),
        )
        if completed:
            self.conn.execute(
                'UPDATE "__App Operation" SET phases_json = %s WHERE id = %s',
                (json.dumps(list((
                    "validate", "migration", "fixtures", "asset_stage",
                    "asset_publish", "route_stage", "activation", "completed",
                ))), operation_id),
            )
        self.conn.commit()

    def _fail_phase(self, operation_id: str, phase: str, error: Exception) -> None:
        now = datetime.now(UTC)
        self.conn.rollback()
        self.conn.execute(
            'UPDATE "__App Operation Phase" SET status = %s, finished_at = %s, '
            'error_code = %s, error_message = %s WHERE operation_id = %s '
            'AND phase = %s AND attempt = (SELECT MAX(attempt) '
            'FROM "__App Operation Phase" WHERE operation_id = %s AND phase = %s)',
            (
                "failed", now, type(error).__name__, str(error), operation_id,
                phase, operation_id, phase,
            ),
        )
        self.conn.execute(
            'UPDATE "__App Operation" SET phase = %s, status = %s, error_code = %s, '
            'error_message = %s, recovery_status = %s, finished_at = %s, '
            'heartbeat_at = %s, lease_owner = NULL, lease_expires_at = NULL, '
            'updated_at = %s WHERE id = %s',
            (
                phase, "failed", type(error).__name__, str(error),
                "reconcile_required", now, now, now, operation_id,
            ),
        )
        self.conn.commit()

    def _heartbeat(self, operation_id: str) -> None:
        now = datetime.now(UTC)
        self.conn.execute(
            'UPDATE "__App Operation" SET heartbeat_at = %s, lease_expires_at = %s, '
            'updated_at = %s WHERE id = %s',
            (now, now + timedelta(seconds=self.lease_seconds), now, operation_id),
        )
        self.conn.commit()

    def _inject(self, boundary: str, operation_id: str) -> None:
        if self.injection_hook is not None:
            self.injection_hook(boundary, operation_id)

    def _require_asset_roots(self) -> None:
        if self.asset_public_root is None or self.asset_staging_root is None:
            raise AppServiceError("asset publication roots are required for app assets")

    def _ensure_planned_inventory(
        self, operation_id: str, assets: AssetManifest
    ) -> None:
        if assets.entries:
            self._require_asset_roots()
        for entry in assets.entries:
            relative = Path(*entry.output_url.removeprefix("/").split("/"))
            paths = {
                "source": entry.source_path,
                "staged": self.asset_staging_root / relative,
                "published": self.asset_public_root / relative,
            }
            for kind, path in paths.items():
                self.conn.execute(
                    'INSERT INTO "__App Operation Artifact" '
                    '(id, operation_id, artifact_kind, logical_key, owned_path, '
                    'expected_hash, expected_size) VALUES '
                    '(%s, %s, %s, %s, %s, %s, %s) '
                    'ON CONFLICT (operation_id, artifact_kind, logical_key) DO NOTHING',
                    (
                        str(uuid.uuid4()), operation_id, kind, entry.logical_key,
                        str(path), entry.sha256, entry.size,
                    ),
                )
        self.conn.commit()

    def _verify_artifacts(self, operation_id: str, kind: str) -> None:
        rows = self.conn.execute(
            'SELECT * FROM "__App Operation Artifact" '
            'WHERE operation_id = %s AND artifact_kind = %s ORDER BY logical_key',
            (operation_id, kind),
        ).fetchall()
        for row in rows:
            path = Path(row["owned_path"])
            content = path.read_bytes()
            actual_hash = hashlib.sha256(content).hexdigest()
            if actual_hash != row["expected_hash"] or len(content) != row["expected_size"]:
                raise AppServiceError(f"asset verification failed: {row['logical_key']}")
            self.conn.execute(
                'UPDATE "__App Operation Artifact" SET status = %s, actual_hash = %s, '
                'actual_size = %s, updated_at = %s WHERE id = %s',
                ("verified", actual_hash, len(content), datetime.now(UTC), row["id"]),
            )
        self.conn.commit()

    def _record_immediate(self, operation_id, operation: str, installed, user: str, now) -> None:
        payload = {
            "site_fingerprint": self.identity.fingerprint,
            "operation": operation,
            "app_name": installed["app_name"],
            "at": str(now),
        }
        self.conn.execute(
            'INSERT INTO "__App Operation" '
            '(id, operation, app_name, from_version, to_version, status, phase, '
            'plan_hash, source_path, manifest_hash, metadata_hash, plan_json, '
            'requested_by, started_at, finished_at) VALUES '
            '(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                operation_id, operation, installed["app_name"],
                installed["installed_version"], installed["installed_version"],
                "completed", "completed", canonical_hash({**payload, "id": operation_id}),
                installed["source_path"], installed["manifest_hash"],
                installed["metadata_hash"], json.dumps(payload, sort_keys=True),
                user, now, now,
            ),
        )

    def _installed(self, app_name: str):
        return self.conn.execute(
            'SELECT * FROM "__Installed Application" WHERE app_name = %s',
            (app_name,),
        ).fetchone()

    def _assert_operation_identity(self, operation) -> None:
        try:
            fingerprint = json.loads(operation["plan_json"])["site_fingerprint"]
        except (KeyError, TypeError, json.JSONDecodeError):
            raise AppServiceError("application operation has no site identity") from None
        if fingerprint != self.identity.fingerprint:
            raise AppServiceError("application operation belongs to another site identity")

    def _discover_path(self, path: str | Path) -> DiscoveredApp:
        report = self.validate_app(path)
        if not report.valid or report.manifest is None:
            raise AppServiceError("; ".join(report.errors) or "invalid application")
        app_path = Path(path).resolve(strict=True)
        root = next(
            root for root in self.catalog.roots if AppCatalog._contained(app_path, root)
        )
        return DiscoveredApp(root, app_path, report.manifest)

    def _require_lifecycle(self) -> None:
        if self.conn is None or self.migration_service is None or self.identity is None:
            raise AppServiceError(
                "persistent lifecycle requires conn, migration_service, and identity"
            )

    def _bound_root(self, configured: str | Path | None, name: str) -> Path | None:
        if self.identity is None:
            if configured is not None:
                raise AppServiceError("asset roots require a site identity")
            return None
        expected = self.identity.site_root / name
        selected = Path(configured) if configured is not None else expected
        if selected.is_symlink() or selected.resolve(strict=False) != expected:
            raise AppServiceError(
                f"{name} root must resolve exactly to {expected} without symlinks"
            )
        return expected

    @staticmethod
    def _lifecycle_lock_key(app_name: str) -> int:
        digest = hashlib.sha256(f"galaxy:app:{app_name}".encode()).digest()
        return int.from_bytes(digest[:8], "big", signed=True)
