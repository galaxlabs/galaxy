"""Pure lifecycle recovery contract tests."""

import pytest
from galaxy.app_runtime import PhaseCheckpoint, ReconciliationReport, ResidueItem


def test_phase_checkpoint_rejects_unknown_phase_and_attempt():
    with pytest.raises(ValueError, match="unknown lifecycle phase"):
        PhaseCheckpoint("operation", "unknown", 1, "running")
    with pytest.raises(ValueError, match="positive"):
        PhaseCheckpoint("operation", "migration", 0, "running")


def test_reconciliation_hash_is_deterministic_and_content_bound():
    checkpoint = PhaseCheckpoint(
        "operation", "migration", 1, "failed", "expected", "actual"
    )
    residue = ResidueItem("schema", "tabExample", "drifted", "expected", "actual")
    values = {
        "operation_id": "operation",
        "site_fingerprint": "site-fingerprint",
        "severity": "warning",
        "source_status": "available",
        "stale_running": False,
        "old_active_pointer_preserved": True,
        "candidate_activation_status": "inactive",
        "checkpoints": (checkpoint,),
        "residue": (residue,),
        "allowed_actions": ("reconcile",),
        "blocked_actions": ("adopt", "delete", "resume"),
    }
    first = ReconciliationReport(**values)
    second = ReconciliationReport(**values)
    assert first.reconcile_hash == second.reconcile_hash
    with pytest.raises(ValueError, match="does not match"):
        ReconciliationReport(**values, reconcile_hash="incorrect")
