"""Pure F6 deterministic dependency resolver tests."""

from __future__ import annotations

import json

import pytest
from galaxy.app_runtime import DependencyError, DependencyResolver, parse_manifest_text
from test_app_runtime_manifest import manifest_data


def app(name: str, version: str = "1.0.0", dependencies: list[dict] | None = None):
    data = manifest_data(name, version)
    data["dependencies"] = dependencies or []
    return parse_manifest_text(json.dumps(data))


def dependency(name: str, constraint: str = ">=1.0.0") -> dict:
    return {"app_name": name, "version": constraint}


def test_resolver_returns_deterministic_dependency_first_order():
    core = app("core_app")
    sales = app("sales_app", dependencies=[dependency("core_app")])
    reports = app("reports_app", dependencies=[dependency("sales_app")])
    resolver = DependencyResolver()
    first = resolver.resolve([reports, sales, core])
    second = resolver.resolve([sales, core, reports])
    assert [item.app_name for item in first] == ["core_app", "sales_app", "reports_app"]
    assert first == second


def test_resolver_reports_missing_and_version_conflicts():
    consumer = app("consumer", dependencies=[dependency("provider", ">=2.0.0")])
    with pytest.raises(DependencyError, match="missing"):
        DependencyResolver().resolve([consumer])
    with pytest.raises(DependencyError, match=r"found 1\.0\.0"):
        DependencyResolver().resolve([consumer, app("provider")])


def test_resolver_reports_transitive_cycle_chain():
    first = app("first", dependencies=[dependency("second")])
    second = app("second", dependencies=[dependency("third")])
    third = app("third", dependencies=[dependency("first")])
    with pytest.raises(DependencyError, match="first -> second -> third -> first"):
        DependencyResolver().resolve([third, first, second])


def test_reverse_dependency_checks_block_incompatible_upgrade_and_uninstall():
    provider = app("provider", "1.5.0")
    consumer = app("consumer", dependencies=[dependency("provider", ">=1.0.0,<2.0.0")])
    resolver = DependencyResolver()
    resolver.check_upgrade("provider", "1.9.0", [provider, consumer])
    with pytest.raises(DependencyError, match="reverse dependencies"):
        resolver.check_upgrade("provider", "2.0.0", [provider, consumer])
    with pytest.raises(DependencyError, match="consumer"):
        resolver.check_uninstall("provider", [provider, consumer])
    resolver.check_uninstall("consumer", [provider, consumer])
