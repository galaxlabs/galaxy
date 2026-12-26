"""Public F6 phase-1 application runtime API."""

from typing import TYPE_CHECKING

from .catalog import AppCatalog, AppCatalogError
from .manifest import ManifestError, parse_manifest, parse_manifest_text
from .metadata_loader import AppMetadataLoader, CandidateMetadata
from .models import (
    LIFECYCLE_PHASES,
    AppCreateSpec,
    AppDependency,
    AppLifecyclePlan,
    AppManifest,
    DiscoveredApp,
    FrameworkCompatibility,
    OwnedArtifact,
    PhaseCheckpoint,
    ReconciliationReport,
    RecoveryActionPlan,
    RecoveryApproval,
    RecoveryResult,
    ResidueItem,
    ValidationReport,
)
from .resolver import DependencyError, DependencyResolver
from .semver import SemVer, VersionConstraint, VersionError

if TYPE_CHECKING:
    from .recovery import (
        DefaultRecoveryAuthorizer,
        LifecycleRecoveryService,
        RecoveryAuthorizer,
        RecoveryContext,
    )
    from .service import AppService, AppServiceError


def __getattr__(name: str):
    """Load lifecycle services lazily to avoid fixtures/app-runtime cycles."""
    if name in {"AppService", "AppServiceError"}:
        from .service import AppService, AppServiceError

        return {"AppService": AppService, "AppServiceError": AppServiceError}[name]
    if name in {
        "DefaultRecoveryAuthorizer",
        "LifecycleRecoveryService",
        "RecoveryAuthorizer",
        "RecoveryContext",
    }:
        from .recovery import (
            DefaultRecoveryAuthorizer,
            LifecycleRecoveryService,
            RecoveryAuthorizer,
            RecoveryContext,
        )

        return {
            "DefaultRecoveryAuthorizer": DefaultRecoveryAuthorizer,
            "LifecycleRecoveryService": LifecycleRecoveryService,
            "RecoveryAuthorizer": RecoveryAuthorizer,
            "RecoveryContext": RecoveryContext,
        }[name]
    raise AttributeError(name)

__all__ = [
    "LIFECYCLE_PHASES",
    "AppCatalog",
    "AppCatalogError",
    "AppCreateSpec",
    "AppDependency",
    "AppLifecyclePlan",
    "AppManifest",
    "AppMetadataLoader",
    "AppService",
    "AppServiceError",
    "CandidateMetadata",
    "DefaultRecoveryAuthorizer",
    "DependencyError",
    "DependencyResolver",
    "DiscoveredApp",
    "FrameworkCompatibility",
    "LifecycleRecoveryService",
    "ManifestError",
    "OwnedArtifact",
    "PhaseCheckpoint",
    "ReconciliationReport",
    "RecoveryActionPlan",
    "RecoveryApproval",
    "RecoveryAuthorizer",
    "RecoveryContext",
    "RecoveryResult",
    "ResidueItem",
    "SemVer",
    "ValidationReport",
    "VersionConstraint",
    "VersionError",
    "parse_manifest",
    "parse_manifest_text",
]
