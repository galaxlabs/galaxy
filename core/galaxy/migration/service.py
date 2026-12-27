"""Preview, apply, history, status, and drift services for F5 migrations."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa

from galaxy.config import SiteIdentity
from galaxy.database import assert_connection_identity
from galaxy.db.engine import EngineHandle
from galaxy.db.introspection import ActualSchema
from galaxy.migration.models import (
    DesiredSchema,
    DriftReport,
    MigrationApproval,
    MigrationPlan,
)
from galaxy.migration.planner import build_plan, diff_schema
from galaxy.model.compiler import CompiledMetaBundle
from galaxy.model.meta_service import MetaService


class MigrationError(RuntimeError):
    """Base controlled migration failure."""


class StaleMigrationPlanError(MigrationError):
    """The submitted identity no longer describes current metadata/schema."""


class MigrationApprovalError(MigrationError):
    """Required review or destructive-change approval is absent."""


class MigrationLockError(MigrationError):
    """Another migration owns the site lock."""


class MigrationVerificationError(MigrationError):
    """Physical schema does not match metadata after execution."""


@dataclass
class MigrationService:
    meta_service: MetaService
    engine_handle: EngineHandle
    identity: SiteIdentity
    plan_ttl_seconds: int = 900
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    _plans: dict[tuple[str, str], MigrationPlan] = field(
        default_factory=dict, init=False, repr=False
    )
    _bundle_plans: dict[tuple[str, str], tuple[CompiledMetaBundle, ...]] = field(
        default_factory=dict, init=False, repr=False
    )

    def __post_init__(self) -> None:
        if self.meta_service.identity != self.identity:
            raise MigrationError("MigrationService and MetaService identities do not match")
        if (
            self.engine_handle.identity != self.identity
            or self.engine_handle.fingerprint != self.identity.fingerprint
        ):
            raise MigrationError("MigrationService and EngineHandle identities do not match")
        assert_connection_identity(
            self.meta_service.conn, self.identity, require_kernel=True
        )

    @property
    def site(self) -> str:
        return self.identity.site_key

    def preview(self, doctype: str | None = None) -> MigrationPlan:
        plan = self._regenerate(doctype)
        self._plans[(self.identity.fingerprint, plan.plan_hash)] = plan
        return plan

    def preview_bundles(self, bundles: tuple[CompiledMetaBundle, ...]) -> MigrationPlan:
        """Plan DDL directly from validated candidate metadata."""
        ordered = tuple(sorted(bundles, key=lambda item: item.doctype))
        if len({item.doctype for item in ordered}) != len(ordered):
            raise MigrationError("candidate bundles contain duplicate DocTypes")
        plan = self._regenerate_bundles(ordered)
        key = (self.identity.fingerprint, plan.plan_hash)
        self._plans[key] = plan
        self._bundle_plans[key] = ordered
        return plan

    def apply(
        self,
        plan_hash: str,
        *,
        approval: MigrationApproval | None = None,
        executed_by: str,
        request_id: str | None = None,
        doctype: str | None = None,
    ) -> dict[str, Any]:
        """Apply only a server-regenerated logical plan; SQL is never input."""
        return self._apply(
            plan_hash,
            approval=approval,
            executed_by=executed_by,
            request_id=request_id,
            operation_id=None,
            doctype=doctype,
            bundles=None,
        )

    def apply_bundles(
        self,
        plan_hash: str,
        *,
        approval: MigrationApproval | None = None,
        executed_by: str,
        request_id: str | None = None,
        operation_id: str | None,
    ) -> dict[str, Any]:
        key = (self.identity.fingerprint, plan_hash)
        bundles = self._bundle_plans.get(key)
        if bundles is None:
            raise StaleMigrationPlanError("unknown or expired candidate migration plan hash")
        return self._apply(
            plan_hash,
            approval=approval,
            executed_by=executed_by,
            request_id=request_id,
            operation_id=operation_id,
            doctype=None,
            bundles=bundles,
        )

    def _apply(
        self,
        plan_hash: str,
        *,
        approval: MigrationApproval | None,
        executed_by: str,
        request_id: str | None,
        operation_id: str | None = None,
        doctype: str | None,
        bundles: tuple[CompiledMetaBundle, ...] | None,
    ) -> dict[str, Any]:
        key = (self.identity.fingerprint, plan_hash)
        original = self._plans.get(key)
        if original is None:
            raise StaleMigrationPlanError("unknown or expired migration plan hash")
        if self.clock() >= original.expires_at:
            self._plans.pop(key, None)
            raise StaleMigrationPlanError("migration plan has expired")

        current = self._regenerate_bundles(bundles) if bundles is not None else self._regenerate(doctype)
        if current.plan_hash != plan_hash:
            raise StaleMigrationPlanError("metadata or physical schema changed after preview")

        migration_id = f"migration-{uuid.uuid4()}"
        started_at = self.clock()
        lock_key = self._lock_key()
        approved_at: datetime | None = None
        try:
            self._validate_approval(current, approval)
            approved_at = self.clock() if approval is not None else None
            with self.engine_handle.engine.connect() as connection:
                locked = self.engine_handle.dialect.acquire_migration_lock(connection, lock_key)
                connection.commit()
                if not locked:
                    raise MigrationLockError("another migration holds the site lock")
                try:
                    locked_plan = (
                        self._regenerate_bundles(bundles, connection=connection)
                        if bundles is not None
                        else self._regenerate(doctype, connection=connection)
                    )
                    if locked_plan.plan_hash != plan_hash:
                        raise StaleMigrationPlanError(
                            "metadata or physical schema changed while acquiring lock"
                        )
                    connection.commit()
                    if self.engine_handle.dialect.supports("transactional_ddl"):
                        with connection.begin():
                            self._execute(connection, locked_plan)
                            verified = self._verify(connection, doctype, bundles=bundles)
                            record = self._record(
                                connection,
                                migration_id=migration_id,
                                plan=locked_plan,
                                status="applied",
                                started_at=started_at,
                                finished_at=self.clock(),
                                executed_by=executed_by,
                                request_id=request_id,
                                operation_id=operation_id,
                                approval=approval,
                                approved_at=approved_at,
                                schema_hash_after=verified.actual_hash,
                            )
                    else:
                        self._execute(connection, locked_plan)
                        connection.commit()
                        verified = self._verify(connection, doctype, bundles=bundles)
                        with connection.begin():
                            record = self._record(
                                connection,
                                migration_id=migration_id,
                                plan=locked_plan,
                                status="applied",
                                started_at=started_at,
                                finished_at=self.clock(),
                                executed_by=executed_by,
                                request_id=request_id,
                                operation_id=operation_id,
                                approval=approval,
                                approved_at=approved_at,
                                schema_hash_after=verified.actual_hash,
                            )
                finally:
                    self.engine_handle.dialect.release_migration_lock(connection, lock_key)
                    connection.commit()
        except Exception as exc:
            self._write_failure(
                migration_id=migration_id,
                plan=current,
                started_at=started_at,
                executed_by=executed_by,
                request_id=request_id,
                operation_id=operation_id,
                approval=approval,
                approved_at=approved_at,
                error=exc,
            )
            self.meta_service.invalidate()
            if isinstance(exc, MigrationError):
                raise
            raise MigrationError(f"migration apply failed: {exc}") from exc

        self._plans.pop(key, None)
        self._bundle_plans.pop(key, None)
        self.meta_service.invalidate()
        return record

    def detect_drift(self, doctype: str | None = None) -> DriftReport:
        plan = self._regenerate(doctype)
        return DriftReport(bool(plan.operations), plan.plan_hash, plan.operations)

    def status(self, plan_hash: str | None = None) -> dict[str, Any]:
        if plan_hash is not None:
            plan = self._plans.get((self.identity.fingerprint, plan_hash))
            if plan is None:
                return {"plan_hash": plan_hash, "status": "unknown_or_expired"}
            state = "expired" if self.clock() >= plan.expires_at else "pending"
            return {
                "plan_hash": plan_hash,
                "status": state,
                "risk": plan.risk,
                "expires_at": plan.expires_at,
            }
        rows = self.history(limit=1)
        return rows[0] if rows else {"status": "never_applied"}

    def history(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if limit < 1 or limit > 1000:
            raise ValueError("history limit must be between 1 and 1000")
        statement = sa.text('SELECT * FROM "__Migration Record" ORDER BY created_at DESC LIMIT :limit')
        with self.engine_handle.engine.connect() as connection:
            return [dict(row) for row in connection.execute(statement, {"limit": limit}).mappings()]

    def _regenerate(
        self,
        doctype: str | None,
        *,
        connection: sa.Connection | None = None,
    ) -> MigrationPlan:
        self.meta_service.invalidate()
        bundles = (
            [self.meta_service.get_meta(doctype)] if doctype is not None else self.meta_service.list_meta()
        )
        return self._regenerate_bundles(tuple(bundles), connection=connection)

    def _regenerate_bundles(
        self,
        bundles: tuple[CompiledMetaBundle, ...],
        *,
        connection: sa.Connection | None = None,
    ) -> MigrationPlan:
        desired = tuple(
            sorted(
                (
                    DesiredSchema.from_bundle(bundle, self.identity.fingerprint)
                    for bundle in bundles
                    if bundle.storage_mode == "table" and bundle.table_name
                ),
                key=lambda schema: (schema.table, schema.doctype),
            )
        )
        owns_connection = connection is None
        db_connection = connection or self.engine_handle.engine.connect()
        try:
            diffs = []
            for schema in desired:
                exists = self.engine_handle.dialect.table_exists(db_connection, schema.table)
                actual = (
                    self.engine_handle.dialect.inspect_schema(db_connection, schema.table)["schema"]
                    if exists
                    else ActualSchema(table=schema.table)
                )
                identity_safe = False
                if exists and {"id", "name"}.issubset(actual.column_map().keys()):
                    try:
                        from galaxy.migration.identity_guard import inspect_identity_column_readiness

                        readiness = inspect_identity_column_readiness(db_connection, schema.table)
                        identity_safe = bool(readiness.get("safe_to_enforce"))
                    except Exception:
                        identity_safe = False
                diffs.append(
                    diff_schema(
                        schema,
                        actual,
                        self.engine_handle.dialect,
                        table_exists=exists,
                        identity_safe=identity_safe,
                    )
                )
        finally:
            if owns_connection:
                db_connection.close()
        return build_plan(
            self.site,
            self.identity.fingerprint,
            self.engine_handle.dialect,
            desired,
            tuple(diffs),
            ttl_seconds=self.plan_ttl_seconds,
            now=self.clock(),
        )

    def _execute(self, connection: sa.Connection, plan: MigrationPlan) -> None:
        for statements in plan.sql_preview:
            for statement in statements:
                connection.execute(sa.text(statement))

    def _verify(
        self,
        connection: sa.Connection,
        doctype: str | None,
        *,
        bundles: tuple[CompiledMetaBundle, ...] | None = None,
    ) -> MigrationPlan:
        verified = (
            self._regenerate_bundles(bundles, connection=connection)
            if bundles is not None
            else self._regenerate(doctype, connection=connection)
        )
        if verified.operations:
            remaining = ", ".join(
                f"{operation.kind}:"
                f"{operation.column_name or operation.name or operation.table}"
                f"({operation.from_type or ''})"
                for operation in verified.operations
            )
            raise MigrationVerificationError(
                f"schema verification found remaining logical operations: {remaining}"
            )
        return verified

    @staticmethod
    def _validate_approval(plan: MigrationPlan, approval: MigrationApproval | None) -> None:
        if any(not operation.supported for operation in plan.operations):
            raise MigrationApprovalError("plan contains unsupported Class C operations and cannot be applied")
        if plan.risk == "A":
            return
        if plan.risk == "B":
            if approval is None or not approval.risk_b_approved:
                raise MigrationApprovalError("risk B requires explicit approval")
            return
        if approval is None:
            raise MigrationApprovalError("risk C requires elevated approval")
        required = (
            approval.elevated_approved,
            approval.step_up_authenticated,
            bool(approval.reason and approval.reason.strip()),
            bool(approval.recovery_plan and approval.recovery_plan.strip()),
            approval.recovery_acknowledged,
            approval.explicit_confirmation,
        )
        if not all(required):
            raise MigrationApprovalError(
                "risk C requires elevated approval, fresh step-up, reason, recovery "
                "plan, recovery acknowledgement, and explicit confirmation"
            )

    def _record(
        self,
        connection: sa.Connection,
        *,
        migration_id: str,
        plan: MigrationPlan,
        status: str,
        started_at: datetime,
        finished_at: datetime,
        executed_by: str,
        request_id: str | None,
        operation_id: str | None,
        approval: MigrationApproval | None,
        approved_at: datetime | None,
        schema_hash_after: str | None,
        error: Exception | None = None,
    ) -> dict[str, Any]:
        doctypes = ",".join(schema.doctype for schema in plan.desired)
        applications = sorted({schema.application for schema in plan.desired})
        values = {
            "id": str(uuid.uuid4()),
            "migration_id": migration_id,
            "site": self.site,
            "application": ",".join(applications),
            "doctype": doctypes,
            "metadata_hash_before": plan.metadata_hash,
            "metadata_hash_after": plan.metadata_hash,
            "schema_hash_before": plan.actual_hash,
            "schema_hash_after": schema_hash_after,
            "plan_hash": plan.plan_hash,
            "operations_json": json.dumps(
                {
                    "site_fingerprint": self.identity.fingerprint,
                    "operations": [
                        operation.to_dict() for operation in plan.operations
                    ],
                },
                sort_keys=True,
                separators=(",", ":"),
                default=str,
            ),
            "risk_level": plan.risk,
            "approval_required": plan.approval_required,
            "approved_by": approval.approved_by if approval else None,
            "approved_at": approved_at,
            "executed_by": executed_by,
            "executed_at": finished_at,
            "status": status,
            "started_at": started_at,
            "finished_at": finished_at,
            "error_code": type(error).__name__ if error else None,
            "error_message": str(error) if error else None,
            "request_id": request_id,
            "operation_id": operation_id,
        }
        connection.execute(
            sa.text(
                'INSERT INTO "__Migration Record" '
                "(id, migration_id, site, application, doctype, "
                "metadata_hash_before, metadata_hash_after, schema_hash_before, "
                "schema_hash_after, plan_hash, operations_json, risk_level, "
                "approval_required, approved_by, approved_at, executed_by, "
                "executed_at, status, started_at, finished_at, error_code, "
                "error_message, request_id, operation_id) VALUES "
                "(:id, :migration_id, :site, :application, :doctype, "
                ":metadata_hash_before, :metadata_hash_after, :schema_hash_before, "
                ":schema_hash_after, :plan_hash, :operations_json, :risk_level, "
                ":approval_required, :approved_by, :approved_at, :executed_by, "
                ":executed_at, :status, :started_at, :finished_at, :error_code, "
                ":error_message, :request_id, :operation_id)"
            ),
            values,
        )
        return values

    def _write_failure(
        self,
        *,
        migration_id: str,
        plan: MigrationPlan,
        started_at: datetime,
        executed_by: str,
        request_id: str | None,
        operation_id: str | None,
        approval: MigrationApproval | None,
        approved_at: datetime | None,
        error: Exception,
    ) -> None:
        try:
            with self.engine_handle.engine.begin() as connection:
                self._record(
                    connection,
                    migration_id=migration_id,
                    plan=plan,
                    status="failed",
                    started_at=started_at,
                    finished_at=self.clock(),
                    executed_by=executed_by,
                    request_id=request_id,
                    operation_id=operation_id,
                    approval=approval,
                    approved_at=approved_at,
                    schema_hash_after=None,
                    error=error,
                )
        except Exception as record_error:
            raise MigrationError(
                f"migration failed ({error}); failed to persist Migration Record: {record_error}"
            ) from error

    def _lock_key(self) -> int:
        digest = hashlib.sha256(
            f"galaxy:migration:{self.identity.fingerprint}".encode()
        ).digest()
        return int.from_bytes(digest[:8], "big", signed=True)
