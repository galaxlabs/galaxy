"""Parser and thin-adapter tests for the grouped F6 CLI."""

from __future__ import annotations

import inspect
from dataclasses import FrozenInstanceError
from types import MappingProxyType, SimpleNamespace

import pytest
from galaxy.app_runtime import RecoveryActionPlan, RecoveryApproval, RecoveryResult

from galaxy import cli


class _Connection:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def _plan(risk="A"):
    return SimpleNamespace(
        operation="install",
        app_name="demo_app",
        from_version=None,
        to_version="1.0.0",
        risk=risk,
        plan_hash="plan-hash",
        warnings=("review change",),
        payload=MappingProxyType({"migration_operations": [{"action": "create_table"}]}),
    )


def test_app_install_previews_by_default_without_apply(monkeypatch, capsys):
    connection = _Connection()

    class Service:
        def plan_install(self, path, *, requested_by):
            assert path == "apps/demo_app"
            assert requested_by == "Operator"
            return _plan()

        def install_app(self, *args, **kwargs):
            pytest.fail("preview must not apply")

    monkeypatch.setattr(cli, "_app_service", lambda args, site=False: (Service(), connection))
    result = cli.main(
        ["app", "install", "apps/demo_app", "--site", "demo.local", "--user", "Operator"]
    )

    assert result == 0
    assert connection.closed
    output = capsys.readouterr().out
    assert "preview install demo_app -->1.0.0 risk=A" in output
    assert "operations: 1" in output
    assert "SQL" not in output.upper()


def test_app_install_apply_passes_explicit_risk_b_approval(monkeypatch, capsys):
    connection = _Connection()
    captured = {}

    class Service:
        def plan_install(self, path, *, requested_by):
            return _plan("B")

        def install_app(self, plan_hash, *, executed_by, approval):
            captured.update(
                plan_hash=plan_hash, executed_by=executed_by, approval=approval
            )
            return {"status": "completed"}

    monkeypatch.setattr(cli, "_app_service", lambda args, site=False: (Service(), connection))
    result = cli.main(
        [
            "app",
            "install",
            "apps/demo_app",
            "--site",
            "demo.local",
            "--apply",
            "--approve-risk-b",
            "--user",
            "Operator",
        ]
    )

    assert result == 0
    assert captured["plan_hash"] == "plan-hash"
    assert captured["executed_by"] == "Operator"
    assert captured["approval"].risk_b_approved
    assert "applied install demo_app status=completed" in capsys.readouterr().out


def test_app_install_risk_b_without_approval_is_nonzero(monkeypatch, capsys):
    connection = _Connection()

    class Service:
        def plan_install(self, path, *, requested_by):
            return _plan("B")

    monkeypatch.setattr(cli, "_app_service", lambda args, site=False: (Service(), connection))
    result = cli.main(
        ["app", "install", "apps/demo_app", "--site", "demo.local", "--apply"]
    )

    assert result == 1
    assert "risk B apply requires --approve-risk-b" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("argv", "handler"),
    [
        (["app", "create", "demo", "--label", "Demo", "--publisher", "Tests"], "create"),
        (["app", "list"], "list"),
        (["app", "validate", "apps/demo"], "validate"),
        (["app", "upgrade", "apps/demo", "--site", "demo.local"], "upgrade"),
        (["app", "uninstall", "demo", "--site", "demo.local"], "uninstall"),
        (["app", "enable", "demo", "--site", "demo.local"], "enable"),
        (["app", "status", "--site", "demo.local"], "status"),
        (["app", "history", "--site", "demo.local"], "history"),
        (["app", "operation-status", "op-1", "--site", "demo.local"], "operation-status"),
        (["app", "reconcile", "op-1", "--site", "demo.local"], "reconcile"),
        (["app", "recover", "op-1", "--action", "resume", "--site", "demo.local"], "recover"),
        (["app", "recovery-history", "op-1", "--site", "demo.local"], "recovery-history"),
        (["fixtures", "validate", "base.json", "--site", "demo.local"], "fixtures"),
        (["fixtures", "preview", "Demo", "base.json", "--site", "demo.local"], "fixtures"),
        (["fixtures", "sync", "Demo", "base.json", "--site", "demo.local"], "fixtures"),
        (["fixtures", "export", "base.json", "--site", "demo.local"], "fixtures"),
        (["assets", "build"], "assets-build"),
        (["assets", "status", "--site", "demo.local"], "assets-status"),
        (["website", "routes"], "website-routes"),
        (["website", "validate", "/about"], "website-validate"),
    ],
)
def test_grouped_parser_routes_commands(monkeypatch, argv, handler):
    functions = {
        "create": "cmd_app_create",
        "list": "cmd_app_list",
        "validate": "cmd_app_validate",
        "upgrade": "cmd_app_lifecycle",
        "uninstall": "cmd_app_uninstall",
        "enable": "cmd_app_enable",
        "status": "cmd_app_status",
        "history": "cmd_app_history",
        "operation-status": "cmd_app_operation_status",
        "reconcile": "cmd_app_reconcile",
        "recover": "cmd_app_recover",
        "recovery-history": "cmd_app_recovery_history",
        "fixtures": "cmd_fixtures",
        "assets-build": "cmd_assets_build",
        "assets-status": "cmd_assets_status",
        "website-routes": "cmd_website_routes",
        "website-validate": "cmd_website_validate",
    }
    called = []

    def fake(args):
        called.append(args)
        return 0

    monkeypatch.setattr(cli, functions[handler], fake)
    assert cli.main(argv) == 0
    assert len(called) == 1


def test_old_top_level_meta_command_is_preserved(monkeypatch):
    called = []
    monkeypatch.setattr(cli, "cmd_meta_status", lambda args: called.append(args) or 0)
    assert cli.main(["meta", "--site", "demo.local"]) == 0
    assert len(called) == 1


def test_recovery_cli_preview_is_deterministic_and_never_accepts_sql(monkeypatch, capsys):
    connection = _Connection()

    class Recovery:
        def preview_action(self, operation_id, action, phase, *, context, reason):
            assert operation_id == "op-1"
            assert action == "resume"
            assert phase is None
            return SimpleNamespace(
                action="resume",
                operation_id="op-1",
                risk="A",
                blocked_reasons=(),
                reconcile_hash="reconcile-hash",
                action_plan_hash="action-plan-hash",
                phases=("fixtures", "activation", "completed"),
                guidance=(),
            )

    monkeypatch.setattr(
        cli, "_recovery_service", lambda args: (Recovery(), object(), connection)
    )
    assert cli.main([
        "app", "recover", "op-1", "--action", "resume", "--site", "demo.local"
    ]) == 0
    output = capsys.readouterr().out
    assert output.splitlines() == [
        "preview action=resume operation=op-1 risk=A blocked=0",
        "reconcile_hash=reconcile-hash",
        "action_plan_hash=action-plan-hash",
        "phases=fixtures,activation,completed",
    ]
    with pytest.raises(SystemExit):
        cli.main([
            "app", "recover", "op-1", "--action", "resume", "--sql", "DROP TABLE x"
        ])


def test_recovery_cli_apply_forwards_only_plan_identities(monkeypatch, capsys):
    connection = _Connection()
    captured = {}

    class Recovery:
        def apply_action(self, operation_id, action, action_plan_hash, reconcile_hash, **kwargs):
            captured.update(
                operation_id=operation_id,
                action=action,
                action_plan_hash=action_plan_hash,
                reconcile_hash=reconcile_hash,
                kwargs=kwargs,
            )
            return SimpleNamespace(
                action=action,
                operation_id=operation_id,
                status="executed",
                phases=("fixtures",),
                artifacts=(),
            )

    monkeypatch.setattr(
        cli, "_recovery_service", lambda args: (Recovery(), object(), connection)
    )
    assert cli.main([
        "app", "recover", "op-1", "--action", "resume", "--apply",
        "--reconcile-hash", "rh", "--action-plan-hash", "ah",
    ]) == 0
    assert captured == {
        "operation_id": "op-1",
        "action": "resume",
        "action_plan_hash": "ah",
        "reconcile_hash": "rh",
        "kwargs": {
            "context": captured["kwargs"]["context"],
            "approval": captured["kwargs"]["approval"],
        },
    }
    assert "status=executed" in capsys.readouterr().out


def test_recovery_contracts_are_immutable_and_apply_has_no_sql_input():
    plan = RecoveryActionPlan(
        "operation", "site-fingerprint", "demo", "resume", None,
        "reconcile", ("fixtures",), (), "A"
    )
    approval = RecoveryApproval("Administrator")
    result = RecoveryResult(
        "operation", "resume", "executed", "reconcile", plan.action_plan_hash
    )
    for value in (plan, approval, result):
        with pytest.raises(FrozenInstanceError):
            value.status = "changed"
    parameters = inspect.signature(
        __import__(
            "galaxy.app_runtime.recovery", fromlist=["LifecycleRecoveryService"]
        ).LifecycleRecoveryService.apply_action
    ).parameters
    assert "sql" not in parameters
    assert set(parameters) == {
        "self", "operation_id", "action", "action_plan_hash", "reconcile_hash",
        "context", "approval",
    }
