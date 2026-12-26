"""Read-only reconciliation for interrupted application lifecycle operations."""

from __future__ import annotations

import hashlib
import json
import stat
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

import psycopg

from galaxy.config import SiteIdentity
from galaxy.database import assert_connection_identity
from galaxy.fixtures import FixtureError, FixtureService
from galaxy.migration import MigrationService

from .metadata_loader import AppMetadataLoader
from .models import (
    LIFECYCLE_PHASES,
    PhaseCheckpoint,
    ReconciliationReport,
    RecoveryActionPlan,
    RecoveryApproval,
    RecoveryResult,
    ResidueItem,
)
from .service import AppService, AppServiceError


@dataclass(frozen=True)
class RecoveryContext:
    principal: str
    authenticated: bool
    system_operator: bool = False


class RecoveryAuthorizer(Protocol):
    def authorize(self, context: RecoveryContext, action: str) -> None: ...


class DefaultRecoveryAuthorizer:
    def authorize(self, context: RecoveryContext, action: str) -> None:
        if not context.authenticated or not (
            context.principal == "Administrator" or context.system_operator
        ):
            raise AppServiceError(f"unauthorized recovery action {action!r}")


_ACTIONS = {
    "resume",
    "retry-phase",
    "adopt",
    "cleanup-artifacts",
    "close",
    "schema-compensation",
}
_IDEMPOTENT_PHASES = {"fixtures", "asset_stage", "asset_publish", "route_stage"}


class LifecycleRecoveryService:
    """Inspect only state durably owned by one lifecycle operation."""

    def __init__(
        self,
        conn: psycopg.Connection,
        migration_service: MigrationService,
        *,
        identity: SiteIdentity | None = None,
        asset_public_root: str | Path | None = None,
        asset_staging_root: str | Path | None = None,
        clock=None,
        authorizer: RecoveryAuthorizer | None = None,
        injection_hook=None,
        lease_seconds: int = 300,
    ) -> None:
        self.conn = conn
        self.migration_service = migration_service
        if identity is not None and identity != migration_service.identity:
            raise AppServiceError(
                "LifecycleRecoveryService and MigrationService identities do not match"
            )
        self.identity = identity or migration_service.identity
        assert_connection_identity(conn, self.identity, require_kernel=True)
        root_validator = AppService(
            (),
            conn=conn,
            migration_service=migration_service,
            identity=self.identity,
            asset_public_root=asset_public_root,
            asset_staging_root=asset_staging_root,
        )
        self.asset_public_root = root_validator.asset_public_root
        self.asset_staging_root = root_validator.asset_staging_root
        self.clock = clock or (lambda: datetime.now(UTC))
        self.authorizer = authorizer or DefaultRecoveryAuthorizer()
        self.injection_hook = injection_hook
        self.lease_seconds = lease_seconds

    def preview_action(
        self,
        operation_id: str,
        action: str,
        phase: str | None = None,
        *,
        context: RecoveryContext,
        reason: str | None = None,
    ) -> RecoveryActionPlan:
        self.authorizer.authorize(context, action)
        plan = self._build_action_plan(operation_id, action, phase, reason)
        self._record_action(plan, context.principal, reason)
        return plan

    def apply_action(
        self,
        operation_id: str,
        action: str,
        action_plan_hash: str,
        reconcile_hash: str,
        *,
        context: RecoveryContext,
        approval: RecoveryApproval | None = None,
    ) -> RecoveryResult:
        self.authorizer.authorize(context, action)
        requested = self.conn.execute(
            'SELECT * FROM "__App Recovery Action" WHERE operation_id = %s '
            'AND action = %s AND action_plan_hash = %s AND reconcile_hash = %s '
            "AND status = 'requested' ORDER BY created_at DESC, id DESC LIMIT 1",
            (operation_id, action, action_plan_hash, reconcile_hash),
        ).fetchone()
        if requested is None:
            raise AppServiceError("unknown or unaudited recovery action plan")
        try:
            regenerated = self._build_action_plan(
                operation_id, action, requested["phase"], requested["reason"]
            )
        except Exception as exc:
            self._fail_action(requested, context.principal, str(exc), exc)
            raise
        if regenerated.reconcile_hash != reconcile_hash:
            self._fail_action(requested, context.principal, "stale reconciliation hash")
            raise AppServiceError("stale reconciliation hash")
        if regenerated.action_plan_hash != action_plan_hash:
            self._fail_action(requested, context.principal, "stale recovery action plan hash")
            raise AppServiceError("stale recovery action plan hash")
        if regenerated.blocked_reasons:
            detail = "; ".join(regenerated.blocked_reasons)
            self._fail_action(requested, context.principal, detail)
            raise AppServiceError(f"recovery action blocked: {detail}")
        try:
            self._validate_approval(regenerated, approval, context)
        except Exception as exc:
            self._fail_action(requested, context.principal, str(exc), exc)
            raise
        now = self.clock()
        self.conn.execute(
            'UPDATE "__App Recovery Action" SET status = %s, executed_by = %s, '
            'started_at = %s WHERE id = %s',
            ("executing", context.principal, now, requested["id"]),
        )
        self.conn.commit()
        try:
            if action in {"resume", "retry-phase"}:
                result = self._replay(regenerated, context, approval)
            elif action == "adopt":
                result = self._adopt(regenerated)
            elif action == "cleanup-artifacts":
                result = self._cleanup(regenerated)
            elif action == "close":
                result = self._close(regenerated)
            else:
                raise AppServiceError("schema compensation is preview-only")
        except Exception as exc:
            self._fail_action(requested, context.principal, str(exc), exc)
            raise
        self.conn.execute(
            'UPDATE "__App Recovery Action" SET status = %s, result_json = %s, '
            'finished_at = %s WHERE id = %s',
            ("executed", json.dumps(asdict(result), sort_keys=True), self.clock(), requested["id"]),
        )
        self.conn.commit()
        return result

    def recovery_history(self, operation_id: str) -> tuple[dict, ...]:
        self._operation(operation_id)
        rows = self.conn.execute(
            'SELECT * FROM "__App Recovery Action" WHERE operation_id = %s '
            'ORDER BY created_at, id',
            (operation_id,),
        ).fetchall()
        return tuple(dict(row) for row in rows)

    def reconcile(self, operation_id: str) -> ReconciliationReport:
        operation = self._operation(operation_id)
        plan = json.loads(operation["plan_json"])
        checkpoints = self._checkpoints(operation_id)
        residue: list[ResidueItem] = []

        source_status, candidate, _, _ = self._source_state(operation, plan)
        migration_rows = self.conn.execute(
            'SELECT * FROM "__Migration Record" WHERE operation_id = %s '
            'ORDER BY created_at, id',
            (operation_id,),
        ).fetchall()
        if candidate is not None:
            schema_plan = self.migration_service._regenerate_bundles(candidate.bundles)
            linked_applied = any(row["status"] == "applied" for row in migration_rows)
            for desired in schema_plan.desired:
                with self.migration_service.engine_handle.engine.connect() as connection:
                    exists = self.migration_service.engine_handle.dialect.table_exists(
                        connection, desired.table
                    )
                if exists and linked_applied:
                    residue.append(
                        ResidueItem(
                            "schema",
                            desired.table,
                            "drifted" if schema_plan.operations else "matches",
                            desired.schema_hash,
                            schema_plan.actual_hash,
                        )
                    )

        for row in migration_rows:
            residue.append(
                ResidueItem(
                    "migration_record",
                    str(row["id"]),
                    row["status"],
                    row["plan_hash"],
                    row["schema_hash_after"],
                )
            )
        self._fixture_residue(operation_id, residue)
        candidate_status, old_preserved = self._generation_residue(operation, residue)
        self._manifest_route_residue(operation_id, residue)
        self._artifact_residue(operation_id, residue)

        stale_running = bool(
            operation["status"] == "running"
            and operation["lease_expires_at"]
            and operation["lease_expires_at"] < self.clock()
        )
        severity = self._severity(
            operation["status"], source_status, residue, stale_running, old_preserved
        )
        allowed = ["reconcile"]
        blocked = [
            "resume",
            "retry-phase",
            "adopt",
            "cleanup-artifacts",
            "close",
            "schema-compensation",
        ]
        if operation["status"] == "failed" and source_status == "available" and old_preserved:
            allowed.extend(("resume", "retry-phase", "adopt", "cleanup-artifacts", "close"))
            blocked = [action for action in blocked if action not in allowed]
        return ReconciliationReport(
            operation_id=operation_id,
            site_fingerprint=self.identity.fingerprint,
            severity=severity,
            source_status=source_status,
            stale_running=stale_running,
            old_active_pointer_preserved=old_preserved,
            candidate_activation_status=candidate_status,
            checkpoints=checkpoints,
            residue=tuple(sorted(residue, key=lambda item: (item.kind, item.identity))),
            allowed_actions=tuple(allowed),
            blocked_actions=tuple(blocked),
        )

    def _build_action_plan(
        self, operation_id: str, action: str, phase: str | None, reason: str | None
    ) -> RecoveryActionPlan:
        if action not in _ACTIONS:
            raise AppServiceError(f"unsupported recovery action {action!r}")
        operation = self._operation(operation_id)
        report = self.reconcile(operation_id)
        plan_payload = json.loads(operation["plan_json"])
        source_status, candidate, service, app = self._source_state(operation, plan_payload)
        verified = self._verified_phases(operation, plan_payload, candidate, service, app)
        blocked: list[str] = []
        phases: tuple[str, ...] = ()
        artifacts: tuple[str, ...] = ()
        risk = "A"
        guidance: tuple[str, ...] = ()

        if operation["status"] == "completed":
            blocked.append("operation is already completed")
        if action == "resume":
            if phase is not None:
                blocked.append("resume does not accept a phase")
            if source_status != "available":
                blocked.append(f"source is {source_status}")
            if not report.old_active_pointer_preserved:
                blocked.append("old active generation is not preserved")
            first = next(
                (name for name in LIFECYCLE_PHASES[:-1] if not verified.get(name, False)),
                "completed",
            )
            phases = tuple(LIFECYCLE_PHASES[LIFECYCLE_PHASES.index(first) :])
            if candidate is not None and "migration" in phases:
                migration = self.migration_service.preview_bundles(candidate.bundles)
                risk = migration.risk
        elif action == "retry-phase":
            if phase not in _IDEMPOTENT_PHASES:
                blocked.append(
                    "retry-phase requires a declared idempotent phase: "
                    + ", ".join(sorted(_IDEMPOTENT_PHASES))
                )
            else:
                phases = (phase,)
            if source_status != "available":
                blocked.append(f"source is {source_status}")
        elif action == "adopt":
            adoptable, adopt_artifacts = self._adoptable_phases(
                operation, plan_payload, candidate, service, app
            )
            if phase is not None and phase not in adoptable:
                blocked.append(f"phase {phase!r} has no exact-hash adoptable state")
            phases = (phase,) if phase in adoptable else tuple(adoptable)
            artifacts = adopt_artifacts
            if not phases:
                blocked.append("no exact-hash candidate state is available to adopt")
        elif action == "cleanup-artifacts":
            if phase is not None:
                blocked.append("cleanup-artifacts does not accept a phase")
            risk = "B"
            artifacts, cleanup_blocked = self._cleanup_targets(operation)
            blocked.extend(cleanup_blocked)
            if not artifacts:
                blocked.append("no inactive exact-hash operation-owned artifacts")
            if not reason or not reason.strip():
                blocked.append("cleanup-artifacts requires a reason")
        elif action == "close":
            if phase is not None:
                blocked.append("close does not accept a phase")
            risk = "B"
            if not reason or not reason.strip():
                blocked.append("close requires a reason")
        else:
            risk = "C"
            blocked.append("schema compensation is preview-only and never reverses DDL")
            guidance = (
                "Regenerate desired metadata from the current source.",
                "Use a fresh MigrationService preview and its normal risk gates.",
                "Provide verified step-up and recovery evidence for any future Class C plan.",
            )
        return RecoveryActionPlan(
            operation_id=operation_id,
            site_fingerprint=self.identity.fingerprint,
            app_name=operation["app_name"],
            action=action,
            phase=phase,
            reconcile_hash=report.reconcile_hash,
            phases=phases,
            artifacts=artifacts,
            risk=risk,
            reason=reason,
            blocked_reasons=tuple(sorted(set(blocked))),
            guidance=guidance,
        )

    def _verified_phases(self, operation, plan, candidate, service, app) -> dict[str, bool]:
        result = {name: False for name in LIFECYCLE_PHASES}
        result["validate"] = candidate is not None
        if candidate is None:
            return result
        migration = self.migration_service._regenerate_bundles(candidate.bundles)
        linked = self.conn.execute(
            'SELECT 1 FROM "__Migration Record" WHERE operation_id = %s '
            "AND status = 'applied' LIMIT 1",
            (operation["id"],),
        ).fetchone()
        result["migration"] = linked is not None and not migration.operations
        fixture_hashes = set(plan["fixture_hashes"])
        applied_fixtures = {
            row["fixture_hash"]
            for row in self.conn.execute(
                'SELECT fixture_hash FROM "__Fixture Sync Record" '
                "WHERE operation_id = %s AND status = 'applied'",
                (operation["id"],),
            ).fetchall()
        }
        result["fixtures"] = fixture_hashes <= applied_fixtures
        artifact_state = self._artifact_states(str(operation["id"]))
        for phase, kind in (("asset_stage", "staged"), ("asset_publish", "published")):
            selected = [state for key, state in artifact_state.items() if key[0] == kind]
            result[phase] = all(selected) if selected else not plan["asset_manifest_hash"] or not self.conn.execute(
                'SELECT 1 FROM "__App Operation Artifact" WHERE operation_id = %s LIMIT 1',
                (operation["id"],),
            ).fetchone()
        exact_candidate = self._candidate_exact(operation, plan, candidate, service, app)
        result["route_stage"] = exact_candidate["routes"]
        generation = self.conn.execute(
            'SELECT active FROM "__Installed Metadata Generation" '
            'WHERE operation_id = %s AND generation_hash = %s',
            (operation["id"], plan["metadata_hash"]),
        ).fetchone()
        installed = self.conn.execute(
            'SELECT operation_id FROM "__Installed Application" WHERE app_name = %s',
            (operation["app_name"],),
        ).fetchone()
        result["activation"] = bool(
            generation and generation["active"] and installed
            and str(installed["operation_id"]) == str(operation["id"])
        )
        result["completed"] = operation["status"] == "completed" and result["activation"]
        return result

    def _candidate_exact(self, operation, plan, candidate, service, app) -> dict[str, bool]:
        if candidate is None or service is None or app is None:
            return {"generation": False, "manifest": False, "routes": False}
        generation = self.conn.execute(
            'SELECT metadata_json FROM "__Installed Metadata Generation" WHERE operation_id = %s '
            'AND generation_hash = %s AND app_version = %s',
            (operation["id"], candidate.metadata_hash, operation["to_version"]),
        ).fetchone()
        manifest = self.conn.execute(
            'SELECT manifest_json FROM "__Asset Manifest" WHERE operation_id = %s '
            'AND manifest_hash = %s AND app_version = %s',
            (operation["id"], plan["asset_manifest_hash"], operation["to_version"]),
        ).fetchone()
        expected_routes = {
            (entry.route.casefold(), entry.sha256) for entry in service._route_plan(app).entries
        }
        actual_routes = {
            (row["canonical_route"], row["content_hash"])
            for row in self.conn.execute(
                'SELECT canonical_route, content_hash FROM "__Website Route Registry" '
                'WHERE operation_id = %s',
                (operation["id"],),
            ).fetchall()
        }
        return {
            "generation": bool(
                generation and json.loads(generation["metadata_json"]) == candidate.payload
            ),
            "manifest": bool(
                manifest
                and self._hash(json.loads(manifest["manifest_json"]))
                == plan["asset_manifest_hash"]
            ),
            "routes": actual_routes == expected_routes,
        }

    def _adoptable_phases(self, operation, plan, candidate, service, app):
        exact = self._candidate_exact(operation, plan, candidate, service, app)
        states = self._artifact_states(str(operation["id"]))
        phases = []
        artifacts = []
        for phase, kind in (("asset_stage", "staged"), ("asset_publish", "published")):
            selected = [(key, ok) for key, ok in states.items() if key[0] == kind]
            if selected and all(ok for _, ok in selected):
                phases.append(phase)
                artifacts.extend(self._artifact_identity(key) for key, _ in selected)
        if exact["generation"] and exact["manifest"]:
            phases.append("candidate")
        if exact["routes"]:
            phases.append("route_stage")
        return tuple(phases), tuple(sorted(artifacts))

    def _artifact_states(self, operation_id: str) -> dict[tuple, bool]:
        states = {}
        rows = self.conn.execute(
            'SELECT * FROM "__App Operation Artifact" WHERE operation_id = %s '
            "AND artifact_kind IN ('staged', 'published') ORDER BY artifact_kind, logical_key",
            (operation_id,),
        ).fetchall()
        for row in rows:
            path = self._owned_artifact_path(row)
            try:
                content = path.read_bytes()
            except OSError:
                ok = False
            else:
                ok = hashlib.sha256(content).hexdigest() == row["expected_hash"] and len(content) == row["expected_size"]
            states[(row["artifact_kind"], row["logical_key"], row["expected_hash"], row["expected_size"], row["owned_path"])] = ok
        return states

    @staticmethod
    def _artifact_identity(key: tuple) -> str:
        kind, logical_key, digest, size, _ = key
        return f"{kind}:{logical_key}:{digest}:{size}"

    def _cleanup_targets(self, operation):
        blocked = []
        targets = []
        if operation["status"] in {"running", "completed"}:
            blocked.append(f"operation is {operation['status']}")
        active = self.conn.execute(
            'SELECT 1 FROM "__Installed Metadata Generation" WHERE operation_id = %s AND active = TRUE '
            'UNION ALL SELECT 1 FROM "__Asset Manifest" WHERE operation_id = %s AND active = TRUE '
            'UNION ALL SELECT 1 FROM "__Website Route Registry" WHERE operation_id = %s AND active = TRUE LIMIT 1',
            (operation["id"], operation["id"], operation["id"]),
        ).fetchone()
        if active:
            blocked.append("operation owns active candidate state")
        rows = self.conn.execute(
            'SELECT * FROM "__App Operation Artifact" WHERE operation_id = %s '
            "AND artifact_kind IN ('staged', 'published') ORDER BY artifact_kind, logical_key",
            (operation["id"],),
        ).fetchall()
        states = self._artifact_states(str(operation["id"]))
        for row in rows:
            key = (
                row["artifact_kind"], row["logical_key"], row["expected_hash"],
                row["expected_size"], row["owned_path"],
            )
            exact = states[key]
            kind, logical_key, _, _, _ = key
            try:
                path = self._owned_artifact_path(row)
            except AppServiceError:
                blocked.append(f"artifact path is outside configured {kind} root: {logical_key}")
            else:
                if not path.exists() and row["status"] == "cleaned":
                    targets.append(self._artifact_identity(key))
                elif not exact:
                    if path.exists():
                        blocked.append(
                            f"artifact changed and will not be removed: {logical_key}"
                        )
                else:
                    targets.append(self._artifact_identity(key))
        return tuple(sorted(targets)), blocked

    @staticmethod
    def _contained(path: Path, root: Path) -> bool:
        try:
            path.relative_to(root)
        except ValueError:
            return False
        return True

    def _replay(
        self,
        plan: RecoveryActionPlan,
        context: RecoveryContext,
        approval: RecoveryApproval | None,
    ) -> RecoveryResult:
        operation = self._operation(plan.operation_id)
        lock_key = AppService._lifecycle_lock_key(operation["app_name"])
        locked = self.conn.execute(
            "SELECT pg_try_advisory_lock(%s) AS locked", (lock_key,)
        ).fetchone()["locked"]
        self.conn.commit()
        if not locked:
            raise AppServiceError("another application lifecycle operation holds the lock")
        try:
            claimed = self.conn.execute(
                'UPDATE "__App Operation" SET recovery_status = %s, lease_owner = %s, '
                'lease_expires_at = %s, updated_at = %s WHERE id = %s '
                "AND status <> 'completed' AND recovery_status <> 'recovering' RETURNING id",
                (
                    "recovering",
                    context.principal,
                    self.clock().replace(microsecond=0) + timedelta(seconds=self.lease_seconds),
                    self.clock(),
                    plan.operation_id,
                ),
            ).fetchone()
            self.conn.commit()
            if claimed is None:
                raise AppServiceError("operation recovery lease changed concurrently")
            operation = self._operation(plan.operation_id)
            stored_plan = json.loads(operation["plan_json"])
            source_status, candidate, service, app = self._source_state(operation, stored_plan)
            if source_status != "available" or candidate is None or service is None or app is None:
                raise AppServiceError(f"recovery source is {source_status}")
            service.injection_hook = self.injection_hook
            completed = []
            for phase in plan.phases:
                if phase == "completed":
                    service._enter_phase(plan.operation_id, phase, operation["plan_hash"])
                    service._succeed_phase(
                        plan.operation_id, phase, operation["plan_hash"], completed=True
                    )
                    completed.append(phase)
                    continue
                self._run_phase(
                    service, operation, stored_plan, candidate, app, phase, context, approval
                )
                completed.append(phase)
            if plan.action == "retry-phase":
                self.conn.execute(
                    'UPDATE "__App Operation" SET status = %s, recovery_status = %s, '
                    'lease_owner = NULL, lease_expires_at = NULL, updated_at = %s WHERE id = %s',
                    ("failed", "reconcile_required", self.clock(), plan.operation_id),
                )
                self.conn.commit()
            return RecoveryResult(
                plan.operation_id,
                plan.action,
                "executed",
                plan.reconcile_hash,
                plan.action_plan_hash,
                tuple(completed),
                detail="replayed from durable operation state",
            )
        except Exception:
            self.conn.rollback()
            self.conn.execute(
                'UPDATE "__App Operation" SET recovery_status = %s, lease_owner = NULL, '
                'lease_expires_at = NULL, updated_at = %s WHERE id = %s',
                ("reconcile_required", self.clock(), plan.operation_id),
            )
            self.conn.commit()
            raise
        finally:
            self.conn.execute("SELECT pg_advisory_unlock(%s)", (lock_key,))
            self.conn.commit()

    def _run_phase(
        self, service, operation, stored_plan, candidate, app, phase, context, approval
    ) -> None:
        expected = {
            "validate": stored_plan["manifest_hash"],
            "migration": operation["expected_schema_hash"],
            "fixtures": self._hash(stored_plan["fixture_hashes"]),
            "asset_stage": stored_plan["asset_manifest_hash"],
            "asset_publish": stored_plan["asset_manifest_hash"],
            "route_stage": stored_plan["route_plan_hash"],
            "activation": stored_plan["metadata_hash"],
        }[phase]
        service._enter_phase(str(operation["id"]), phase, expected)
        try:
            if phase == "validate":
                actual = app.manifest.manifest_hash
            elif phase == "migration":
                migration = self.migration_service.preview_bundles(candidate.bundles)
                linked = self.conn.execute(
                    'SELECT 1 FROM "__Migration Record" WHERE operation_id = %s '
                    "AND status = 'applied' LIMIT 1",
                    (operation["id"],),
                ).fetchone()
                if linked and not migration.operations:
                    actual = migration.actual_hash
                else:
                    record = self.migration_service.apply_bundles(
                        migration.plan_hash,
                        approval=approval.migration_approval if approval else None,
                        executed_by=context.principal,
                        request_id=str(operation["id"]),
                        operation_id=str(operation["id"]),
                    )
                    actual = record["schema_hash_after"]
                service._inject("after_migration", str(operation["id"]))
            elif phase == "fixtures":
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
                        executed_by=context.principal,
                        operation_id=str(operation["id"]),
                    )
                    if result.status != "applied":
                        raise AppServiceError(f"fixture set {fixture_set.name} has conflicts")
                    service._inject(f"after_fixture:{fixture_set.name}", str(operation["id"]))
                actual = expected
                service._inject("after_fixtures", str(operation["id"]))
            else:
                assets = service._asset_manifest(app)
                if phase in {"asset_stage", "asset_publish", "route_stage", "activation"}:
                    service._stage_candidate_metadata(operation, app, candidate, assets)
                if phase == "asset_stage":
                    if assets.entries:
                        service._require_asset_roots()
                        service._asset_service(app).stage(assets, service.asset_staging_root)
                        service._verify_artifacts(str(operation["id"]), "staged")
                    actual = assets.manifest_hash
                    service._inject("after_asset_stage", str(operation["id"]))
                elif phase == "asset_publish":
                    if assets.entries:
                        service._require_asset_roots()
                        service._asset_service(app).publish(assets, service.asset_public_root)
                        service._verify_artifacts(str(operation["id"]), "published")
                    actual = assets.manifest_hash
                    service._inject("after_asset_publication", str(operation["id"]))
                elif phase == "route_stage":
                    routes = service._route_plan(app)
                    service._validate_route_collisions(app.manifest.app_name, routes)
                    service._stage_candidate_routes(operation, app, routes)
                    actual = routes.plan_hash
                    service._inject("after_route_stage", str(operation["id"]))
                else:
                    exact = self._candidate_exact(
                        operation, stored_plan, candidate, service, app
                    )
                    if not all(exact.values()):
                        raise AppServiceError("candidate state is incomplete or hash-mismatched")
                    generation = self.conn.execute(
                        'SELECT id FROM "__Installed Metadata Generation" '
                        'WHERE operation_id = %s AND generation_hash = %s',
                        (operation["id"], candidate.metadata_hash),
                    ).fetchone()
                    service._inject("pre_activation", str(operation["id"]))
                    service._activate_candidate(
                        operation, app, candidate, str(generation["id"]), context.principal
                    )
                    actual = candidate.metadata_hash
            service._succeed_phase(str(operation["id"]), phase, actual)
        except Exception as exc:
            service._fail_phase(str(operation["id"]), phase, exc)
            raise

    def _adopt(self, plan: RecoveryActionPlan) -> RecoveryResult:
        operation = self._operation(plan.operation_id)
        stored = json.loads(operation["plan_json"])
        for phase in plan.phases:
            if phase == "candidate":
                continue
            expected = (
                stored["route_plan_hash"]
                if phase == "route_stage"
                else stored["asset_manifest_hash"]
            )
            self._record_adopted_checkpoint(plan.operation_id, phase, expected)
        self.conn.execute(
            'UPDATE "__App Operation" SET recovery_status = %s, updated_at = %s WHERE id = %s',
            ("reconcile_required", self.clock(), plan.operation_id),
        )
        self.conn.commit()
        return RecoveryResult(
            plan.operation_id,
            plan.action,
            "executed",
            plan.reconcile_hash,
            plan.action_plan_hash,
            plan.phases,
            plan.artifacts,
            "adopted exact-hash inactive candidate state without activation",
        )

    def _record_adopted_checkpoint(self, operation_id: str, phase: str, digest: str) -> None:
        attempt = self.conn.execute(
            'SELECT COALESCE(MAX(attempt), 0) + 1 AS attempt FROM "__App Operation Phase" '
            'WHERE operation_id = %s AND phase = %s',
            (operation_id, phase),
        ).fetchone()["attempt"]
        now = self.clock()
        self.conn.execute(
            'INSERT INTO "__App Operation Phase" (id, operation_id, phase, attempt, '
            'status, expected_hash, actual_hash, entered_at, finished_at, details_json) '
            'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                str(uuid.uuid4()), operation_id, phase, attempt, "succeeded", digest,
                digest, now, now, json.dumps(
                    {
                        "adopted": True,
                        "site_fingerprint": self.identity.fingerprint,
                    },
                    sort_keys=True,
                ),
            ),
        )

    def _cleanup(self, plan: RecoveryActionPlan) -> RecoveryResult:
        identities = set(plan.artifacts)
        removed = []
        rows = self.conn.execute(
            'SELECT * FROM "__App Operation Artifact" WHERE operation_id = %s '
            "AND artifact_kind IN ('staged', 'published') ORDER BY artifact_kind, logical_key",
            (plan.operation_id,),
        ).fetchall()
        for row in rows:
            key = (
                row["artifact_kind"], row["logical_key"], row["expected_hash"],
                row["expected_size"], row["owned_path"],
            )
            identity = self._artifact_identity(key)
            if identity not in identities:
                continue
            path = self._owned_artifact_path(row)
            if not path.exists():
                continue
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() != row["expected_hash"] or len(content) != row["expected_size"]:
                raise AppServiceError(f"artifact changed during cleanup: {row['logical_key']}")
            try:
                path.chmod(stat.S_IWRITE | stat.S_IREAD)
                path.unlink()
            except OSError as exc:
                raise AppServiceError(f"cannot remove owned artifact {path}: {exc}") from exc
            removed.append(identity)
            self.conn.execute(
                'UPDATE "__App Operation Artifact" SET status = %s, updated_at = %s WHERE id = %s',
                ("cleaned", self.clock(), row["id"]),
            )
        self.conn.commit()
        return RecoveryResult(
            plan.operation_id, plan.action, "executed", plan.reconcile_hash,
            plan.action_plan_hash, artifacts=tuple(removed), detail="exact-hash artifacts removed",
        )

    def _close(self, plan: RecoveryActionPlan) -> RecoveryResult:
        self.conn.execute(
            'UPDATE "__App Operation" SET recovery_status = %s, lease_owner = NULL, '
            'lease_expires_at = NULL, updated_at = %s WHERE id = %s',
            ("closed_with_residue", self.clock(), plan.operation_id),
        )
        self.conn.commit()
        return RecoveryResult(
            plan.operation_id, plan.action, "executed", plan.reconcile_hash,
            plan.action_plan_hash, detail="unresolved residue accepted; candidate not activated",
        )

    def _validate_approval(self, plan, approval, context) -> None:
        if approval is not None and approval.approved_by != context.principal:
            raise AppServiceError("recovery approval identity does not match operator context")
        if plan.action in {"cleanup-artifacts", "close"}:
            if approval is None or not approval.reason or not approval.reason.strip():
                raise AppServiceError(f"{plan.action} requires an approval reason")
            if approval.reason != plan.reason:
                raise AppServiceError("approval reason does not match the recovery action plan")
        if plan.action == "cleanup-artifacts":
            expected = f"{plan.app_name}:{plan.operation_id}"
            if approval.typed_confirmation != expected:
                raise AppServiceError(f"cleanup confirmation must exactly equal {expected}")

    def _record_action(self, plan, requested_by, reason) -> None:
        self.conn.execute(
            'INSERT INTO "__App Recovery Action" (id, operation_id, action, status, '
            'reconcile_hash, action_plan_hash, phase, requested_by, reason, details_json, '
            'report_json) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (
                str(uuid.uuid4()), plan.operation_id, plan.action,
                "blocked" if plan.blocked_reasons else "requested",
                plan.reconcile_hash, plan.action_plan_hash, plan.phase, requested_by,
                reason, json.dumps(asdict(plan), sort_keys=True),
                json.dumps(asdict(self.reconcile(plan.operation_id)), sort_keys=True),
            ),
        )
        self.conn.commit()

    def _fail_action(self, requested, executed_by, message, error=None) -> None:
        self.conn.rollback()
        self.conn.execute(
            'UPDATE "__App Recovery Action" SET status = %s, executed_by = %s, '
            'finished_at = %s, error_code = %s, error_message = %s, result_json = %s '
            'WHERE id = %s',
            (
                "failed", executed_by, self.clock(),
                type(error).__name__ if error else "AppServiceError", message,
                json.dumps({"status": "failed", "error": message}, sort_keys=True),
                requested["id"],
            ),
        )
        self.conn.commit()

    def _operation(self, operation_id: str):
        row = self.conn.execute(
            'SELECT * FROM "__App Operation" WHERE id::text = %s', (operation_id,)
        ).fetchone()
        if row is None:
            raise AppServiceError("unknown application operation")
        try:
            fingerprint = json.loads(row["plan_json"])["site_fingerprint"]
        except (KeyError, TypeError, json.JSONDecodeError):
            raise AppServiceError("application operation has no site identity") from None
        if fingerprint != self.identity.fingerprint:
            raise AppServiceError("application operation belongs to another site identity")
        return row

    @staticmethod
    def _hash(value) -> str:
        from galaxy.migration.models import canonical_hash

        return canonical_hash(value)

    def _source_state(self, operation, plan):
        source = Path(operation["source_path"])
        if not source.is_dir() or not (source / "app.json").is_file():
            return "missing", None, None, None
        try:
            service = AppService(
                [source.parent],
                conn=self.conn,
                migration_service=self.migration_service,
                identity=self.identity,
                asset_public_root=self.asset_public_root,
                asset_staging_root=self.asset_staging_root,
            )
            app = service._discover_path(source)
            candidate = AppMetadataLoader(self.migration_service.meta_service).load(
                app.path, app.manifest
            )
            fixtures = FixtureService(
                self.conn,
                self.identity,
                self.migration_service.meta_service,
                {item.doctype: item for item in candidate.bundles},
            ).load_selected(app.path, app.manifest)
            assets = service._asset_manifest(app)
            routes = service._route_plan(app)
            current = {
                "manifest_hash": app.manifest.manifest_hash,
                "metadata_hash": candidate.metadata_hash,
                "fixture_hashes": [item.fixture_hash for item in fixtures],
                "asset_manifest_hash": assets.manifest_hash,
                "route_plan_hash": routes.plan_hash,
            }
            expected = {key: plan[key] for key in current}
            status = "available" if current == expected else "changed"
            return status, candidate, service, app
        except (OSError, ValueError, KeyError, FixtureError):
            return "changed", None, None, None

    def _checkpoints(self, operation_id: str) -> tuple[PhaseCheckpoint, ...]:
        rows = self.conn.execute(
            'SELECT * FROM "__App Operation Phase" WHERE operation_id = %s '
            'ORDER BY entered_at, phase, attempt',
            (operation_id,),
        ).fetchall()
        return tuple(
            PhaseCheckpoint(
                operation_id,
                row["phase"],
                row["attempt"],
                row["status"],
                row["expected_hash"],
                row["actual_hash"],
                row["error_code"],
                row["error_message"],
            )
            for row in rows
        )

    def _fixture_residue(self, operation_id: str, residue: list[ResidueItem]) -> None:
        rows = self.conn.execute(
            'SELECT r.*, (SELECT COUNT(*) FROM "__Fixture Item State" s '
            'WHERE s.last_sync_id = r.id) AS item_count '
            'FROM "__Fixture Sync Record" r WHERE r.operation_id = %s '
            'ORDER BY r.created_at, r.id',
            (operation_id,),
        ).fetchall()
        for row in rows:
            residue.append(
                ResidueItem(
                    "fixture",
                    f"{row['fixture_set']}:{row['id']}",
                    row["status"],
                    row["fixture_hash"],
                    detail=f"tracked_items={row['item_count']}",
                )
            )

    def _generation_residue(self, operation, residue: list[ResidueItem]) -> tuple[str, bool]:
        rows = self.conn.execute(
            'SELECT * FROM "__Installed Metadata Generation" WHERE operation_id = %s '
            'ORDER BY created_at, id',
            (operation["id"],),
        ).fetchall()
        for row in rows:
            residue.append(
                ResidueItem(
                    "generation",
                    str(row["id"]),
                    "active" if row["active"] else row["status"],
                    operation["metadata_hash"],
                    row["generation_hash"],
                )
            )
        candidate_active = any(row["active"] for row in rows)
        candidate_status = "active" if candidate_active else ("inactive" if rows else "missing")
        if operation["from_version"] is None or operation["status"] == "completed":
            return candidate_status, True
        old = self.conn.execute(
            'SELECT 1 FROM "__Installed Application" a '
            'JOIN "__Installed Metadata Generation" g ON g.id = a.active_generation '
            'WHERE a.app_name = %s AND g.app_version = %s AND g.active = TRUE',
            (operation["app_name"], operation["from_version"]),
        ).fetchone()
        return candidate_status, old is not None

    def _manifest_route_residue(
        self, operation_id: str, residue: list[ResidueItem]
    ) -> None:
        manifests = self.conn.execute(
            'SELECT * FROM "__Asset Manifest" WHERE operation_id = %s ORDER BY id',
            (operation_id,),
        ).fetchall()
        for row in manifests:
            residue.append(
                ResidueItem(
                    "asset_manifest",
                    str(row["id"]),
                    "active" if row["active"] else row["status"],
                    row["manifest_hash"],
                    row["manifest_hash"],
                )
            )
        routes = self.conn.execute(
            'SELECT * FROM "__Website Route Registry" WHERE operation_id = %s '
            'ORDER BY canonical_route, id',
            (operation_id,),
        ).fetchall()
        for row in routes:
            residue.append(
                ResidueItem(
                    "route",
                    row["canonical_route"],
                    "active" if row["active"] else row["status"],
                    row["content_hash"],
                    row["content_hash"],
                )
            )

    def _artifact_residue(self, operation_id: str, residue: list[ResidueItem]) -> None:
        rows = self.conn.execute(
            'SELECT * FROM "__App Operation Artifact" WHERE operation_id = %s '
            'ORDER BY artifact_kind, logical_key',
            (operation_id,),
        ).fetchall()
        for row in rows:
            path = Path(row["owned_path"]) if row["owned_path"] else None
            if path is not None and row["artifact_kind"] in {"staged", "published"}:
                path = self._owned_artifact_path(row)
            actual_hash = None
            actual_size = None
            state = "missing"
            if path is not None and path.is_file():
                content = path.read_bytes()
                actual_hash = hashlib.sha256(content).hexdigest()
                actual_size = len(content)
                state = (
                    "matches"
                    if actual_hash == row["expected_hash"]
                    and actual_size == row["expected_size"]
                    else "changed"
                )
            residue.append(
                ResidueItem(
                    f"asset_{row['artifact_kind']}",
                    row["logical_key"],
                    state,
                    row["expected_hash"],
                    actual_hash,
                    f"expected_size={row['expected_size']};actual_size={actual_size}",
                )
            )

    @staticmethod
    def _severity(status, source_status, residue, stale_running, old_preserved) -> str:
        if not old_preserved:
            return "critical"
        if source_status in {"missing", "changed"}:
            return "error"
        if stale_running:
            return "error"
        if status == "failed" or any(item.state in {"drifted", "changed"} for item in residue):
            return "warning"
        return "none" if status == "completed" else "info"

    def _owned_artifact_path(self, row) -> Path:
        roots = {
            "staged": self.asset_staging_root,
            "published": self.asset_public_root,
        }
        root = roots.get(row["artifact_kind"])
        path = Path(row["owned_path"])
        if root is None or path.is_symlink():
            raise AppServiceError("artifact path is outside this site identity")
        try:
            relative = path.relative_to(root)
        except ValueError:
            raise AppServiceError("artifact path is outside this site identity") from None
        current = Path(root)
        for part in relative.parts[:-1]:
            current /= part
            if current.is_symlink():
                raise AppServiceError("artifact path contains a symlink")
        resolved = path.resolve(strict=False)
        if not self._contained(resolved, Path(root)):
            raise AppServiceError("artifact path is outside this site identity")
        return resolved
