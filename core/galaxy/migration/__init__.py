"""Canonical F5 migration engine public API."""

from galaxy.migration.models import (
    DataPatchRecord,
    DesiredColumn,
    DesiredSchema,
    DriftReport,
    MigrationApproval,
    MigrationOperation,
    MigrationPlan,
    SchemaDiff,
)
from galaxy.migration.planner import build_plan, diff_schema
from galaxy.migration.service import (
    MigrationApprovalError,
    MigrationError,
    MigrationLockError,
    MigrationService,
    MigrationVerificationError,
    StaleMigrationPlanError,
)

__all__ = [
    "DataPatchRecord",
    "DesiredColumn",
    "DesiredSchema",
    "DriftReport",
    "MigrationApproval",
    "MigrationApprovalError",
    "MigrationError",
    "MigrationLockError",
    "MigrationOperation",
    "MigrationPlan",
    "MigrationService",
    "MigrationVerificationError",
    "SchemaDiff",
    "StaleMigrationPlanError",
    "build_plan",
    "diff_schema",
]
