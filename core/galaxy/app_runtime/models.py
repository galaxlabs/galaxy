"""Immutable contracts for application package discovery and validation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from galaxy.migration.models import canonical_hash

LIFECYCLE_PHASES = (
    "validate",
    "migration",
    "fixtures",
    "asset_stage",
    "asset_publish",
    "route_stage",
    "activation",
    "completed",
)


@dataclass(frozen=True)
class FrameworkCompatibility:
    min: str
    max: str


@dataclass(frozen=True)
class AppDependency:
    app_name: str
    version: str


@dataclass(frozen=True)
class AppManifest:
    schema_version: int
    app_name: str
    label: str
    version: str
    publisher: str
    framework: FrameworkCompatibility
    dependencies: tuple[AppDependency, ...]
    required_db_capabilities: tuple[str, ...]
    tenancy_compatibility: tuple[str, ...]
    modules: tuple[str, ...]
    fixture_sets: tuple[str, ...]
    public_assets: tuple[str, ...]
    www_pages: tuple[str, ...]
    trusted_hooks: tuple[str, ...]
    manifest_hash: str


@dataclass(frozen=True)
class DiscoveredApp:
    root: Path
    path: Path
    manifest: AppManifest


@dataclass(frozen=True)
class AppCreateSpec:
    app_name: str
    label: str
    publisher: str
    version: str = "0.1.0"
    framework: FrameworkCompatibility = FrameworkCompatibility("0.1.0", "0.1.0")


@dataclass(frozen=True)
class ValidationReport:
    path: Path
    manifest: AppManifest | None = None
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def valid(self) -> bool:
        return not self.errors


@dataclass(frozen=True)
class AppLifecyclePlan:
    operation_id: str
    operation: str
    app_name: str
    from_version: str | None
    to_version: str
    plan_hash: str
    migration_plan_hash: str
    risk: str
    warnings: tuple[str, ...]
    payload: Any

    def __post_init__(self) -> None:
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))


@dataclass(frozen=True)
class PhaseCheckpoint:
    operation_id: str
    phase: str
    attempt: int
    status: str
    expected_hash: str | None = None
    actual_hash: str | None = None
    error_code: str | None = None
    error_message: str | None = None

    def __post_init__(self) -> None:
        if self.phase not in LIFECYCLE_PHASES:
            raise ValueError(f"unknown lifecycle phase {self.phase!r}")
        if self.attempt < 1:
            raise ValueError("phase attempt must be positive")
        if self.status not in {"running", "succeeded", "failed"}:
            raise ValueError(f"unknown phase checkpoint status {self.status!r}")


@dataclass(frozen=True)
class OwnedArtifact:
    operation_id: str
    artifact_kind: str
    logical_key: str
    owned_path: str | None
    expected_hash: str
    expected_size: int
    status: str = "expected"
    actual_hash: str | None = None
    actual_size: int | None = None

    def __post_init__(self) -> None:
        if self.artifact_kind not in {"source", "staged", "published"}:
            raise ValueError(f"unknown artifact kind {self.artifact_kind!r}")
        if self.expected_size < 0 or (self.actual_size is not None and self.actual_size < 0):
            raise ValueError("artifact size cannot be negative")


@dataclass(frozen=True)
class ResidueItem:
    kind: str
    identity: str
    state: str
    expected_hash: str | None = None
    actual_hash: str | None = None
    detail: str | None = None


@dataclass(frozen=True)
class ReconciliationReport:
    operation_id: str
    site_fingerprint: str
    severity: str
    source_status: str
    stale_running: bool
    old_active_pointer_preserved: bool
    candidate_activation_status: str
    checkpoints: tuple[PhaseCheckpoint, ...]
    residue: tuple[ResidueItem, ...]
    allowed_actions: tuple[str, ...]
    blocked_actions: tuple[str, ...]
    reconcile_hash: str = ""

    def __post_init__(self) -> None:
        if self.severity not in {"none", "info", "warning", "error", "critical"}:
            raise ValueError(f"unknown reconciliation severity {self.severity!r}")
        payload = {
            "operation_id": self.operation_id,
            "site_fingerprint": self.site_fingerprint,
            "severity": self.severity,
            "source_status": self.source_status,
            "stale_running": self.stale_running,
            "old_active_pointer_preserved": self.old_active_pointer_preserved,
            "candidate_activation_status": self.candidate_activation_status,
            "checkpoints": [item.__dict__ for item in self.checkpoints],
            "residue": [item.__dict__ for item in self.residue],
            "allowed_actions": list(self.allowed_actions),
            "blocked_actions": list(self.blocked_actions),
        }
        calculated = canonical_hash(payload)
        if self.reconcile_hash and self.reconcile_hash != calculated:
            raise ValueError("reconcile_hash does not match report content")
        object.__setattr__(self, "reconcile_hash", calculated)


@dataclass(frozen=True)
class RecoveryActionPlan:
    operation_id: str
    site_fingerprint: str
    app_name: str
    action: str
    phase: str | None
    reconcile_hash: str
    phases: tuple[str, ...]
    artifacts: tuple[str, ...]
    risk: str
    reason: str | None = None
    blocked_reasons: tuple[str, ...] = ()
    guidance: tuple[str, ...] = ()
    action_plan_hash: str = ""

    def __post_init__(self) -> None:
        payload = {
            "operation_id": self.operation_id,
            "site_fingerprint": self.site_fingerprint,
            "app_name": self.app_name,
            "action": self.action,
            "phase": self.phase,
            "reconcile_hash": self.reconcile_hash,
            "phases": list(self.phases),
            "artifacts": list(self.artifacts),
            "risk": self.risk,
            "reason": self.reason,
            "blocked_reasons": list(self.blocked_reasons),
            "guidance": list(self.guidance),
        }
        calculated = canonical_hash(payload)
        if self.action_plan_hash and self.action_plan_hash != calculated:
            raise ValueError("action_plan_hash does not match action plan content")
        object.__setattr__(self, "action_plan_hash", calculated)


@dataclass(frozen=True)
class RecoveryApproval:
    approved_by: str
    reason: str | None = None
    typed_confirmation: str | None = None
    migration_approval: Any = None
    step_up_evidence: str | None = None


@dataclass(frozen=True)
class RecoveryResult:
    operation_id: str
    action: str
    status: str
    reconcile_hash: str
    action_plan_hash: str
    phases: tuple[str, ...] = ()
    artifacts: tuple[str, ...] = ()
    detail: str = ""
