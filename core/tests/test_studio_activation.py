"""Focused contracts for governed Studio metadata activation."""

from __future__ import annotations

from types import SimpleNamespace

from galaxy.model.meta_authoring_service import MetadataAuthoringService


def test_activation_can_resume_metadata_after_recorded_class_a_ddl(monkeypatch):
    draft = {
        "id": "draft-1",
        "doctype": "Resume Type",
        "base_metadata_hash": "absent:fingerprint",
        "draft_hash": "candidate",
        "migration_plan_hash": "original-plan",
        "status": "failed",
        "definition": {"name": "Resume Type"},
    }
    applied = {
        "migration_id": "migration-1",
        "plan_hash": "original-plan",
        "status": "applied",
    }

    class Result:
        def fetchone(self):
            return applied

    class Connection:
        def execute(self, statement, params=None):
            del params
            if "__Migration Record" in statement:
                return Result()
            return SimpleNamespace(fetchone=lambda: None)

        def commit(self):
            return None

        def rollback(self):
            return None

    migration = SimpleNamespace(
        preview_bundles=lambda bundles: SimpleNamespace(
            plan_hash="empty-plan", operations=(), risk="A"
        ),
        apply_bundles=lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("DDL must not be reapplied")
        ),
        meta_service=SimpleNamespace(
            invalidate=lambda: None,
            get_meta=lambda doctype: doctype,
        ),
    )
    service = object.__new__(MetadataAuthoringService)
    service.conn = Connection()
    service.identity = SimpleNamespace(fingerprint="fingerprint")
    service.migration = migration
    monkeypatch.setattr(service, "get_draft", lambda draft_id: draft)
    monkeypatch.setattr(service, "_installed", lambda doctype: False)
    monkeypatch.setattr(service, "_validate_candidate", lambda definition: object())
    monkeypatch.setattr(service, "_install_site_definition", lambda definition: None)
    monkeypatch.setattr(service, "_audit", lambda *args, **kwargs: None)

    result = service.activate_new(
        "draft-1",
        expected_plan_hash="original-plan",
        principal="Administrator",
        request_id="request-1",
    )

    assert result["activation"]["migration_id"] == "migration-1"
    assert result["activation"]["plan_hash"] == "original-plan"
