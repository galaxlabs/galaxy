"""Pure-filesystem tests for deterministic install-time www route plans."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest
from galaxy.website import (
    WebsiteRoot,
    WebsiteRouteError,
    WebsiteRouteService,
    normalize_route,
)


def www_root(tmp_path, name: str):
    root = tmp_path / name / "www"
    root.mkdir(parents=True)
    return root


def test_www_mapping_order_hash_source_and_immutability(tmp_path):
    root = www_root(tmp_path, "demo")
    (root / "docs").mkdir()
    (root / "index.html").write_text("home", encoding="utf-8")
    (root / "about.html").write_text("about", encoding="utf-8")
    (root / "docs" / "index.html").write_text("docs", encoding="utf-8")
    configured = WebsiteRoot("demo_app", root, priority=410, source_identity="demo@1:www")
    first = WebsiteRouteService([configured]).build_plan()
    second = WebsiteRouteService([configured]).build_plan()
    assert first.plan_hash == second.plan_hash
    assert [entry.route for entry in first.entries] == ["/", "/about", "/docs"]
    assert all(entry.priority == 410 for entry in first.entries)
    assert all(entry.source_identity == "demo@1:www" for entry in first.entries)
    with pytest.raises(FrozenInstanceError):
        first.entries[0].route = "/changed"


def test_plan_is_deterministic_across_root_and_creation_order(tmp_path):
    alpha = www_root(tmp_path, "alpha")
    zeta = www_root(tmp_path, "zeta")
    (zeta / "zeta.html").write_text("z", encoding="utf-8")
    (alpha / "alpha.html").write_text("a", encoding="utf-8")
    roots = [
        WebsiteRoot("zeta_app", zeta, source_identity="zeta@1"),
        WebsiteRoot("alpha_app", alpha, source_identity="alpha@1"),
    ]
    first = WebsiteRouteService(roots).build_plan()
    second = WebsiteRouteService(list(reversed(roots))).build_plan()
    assert first.plan_hash == second.plan_hash
    assert [entry.route for entry in first.entries] == ["/alpha", "/zeta"]


def test_page_content_changes_route_plan_hash(tmp_path):
    root = www_root(tmp_path, "demo")
    page = root / "about.html"
    page.write_text("one", encoding="utf-8")
    service = WebsiteRouteService([WebsiteRoot("demo_app", root)])
    first = service.build_plan()
    page.write_text("two", encoding="utf-8")
    second = service.build_plan()
    assert first.plan_hash != second.plan_hash
    assert first.entries[0].sha256 != second.entries[0].sha256


def test_docs_file_and_index_are_ambiguous(tmp_path):
    root = www_root(tmp_path, "demo")
    (root / "docs").mkdir()
    (root / "docs.html").write_text("file", encoding="utf-8")
    (root / "docs" / "index.html").write_text("index", encoding="utf-8")
    with pytest.raises(WebsiteRouteError, match="ambiguous"):
        WebsiteRouteService([WebsiteRoot("demo_app", root)]).build_plan()


def test_cross_app_and_case_collisions_are_deterministic(tmp_path):
    alpha = www_root(tmp_path, "alpha")
    zeta = www_root(tmp_path, "zeta")
    (alpha / "about.html").write_text("a", encoding="utf-8")
    (zeta / "ABOUT.html").write_text("z", encoding="utf-8")
    with pytest.raises(WebsiteRouteError) as error:
        WebsiteRouteService(
            [WebsiteRoot("zeta_app", zeta), WebsiteRoot("alpha_app", alpha)]
        ).build_plan()
    assert "alpha_app:about.html" in str(error.value)
    assert "zeta_app:ABOUT.html" in str(error.value)


@pytest.mark.parametrize(
    "route",
    [
        "/api",
        "/API/users",
        "/desk/page",
        "/Studio",
        "/platform/x",
        "/assets/x",
        "/PRIVATE/x",
        "/%61pi",
        "/docs%2f..%2fprivate",
        "/docs\\../private",
        "/docs/../private",
        "/docs//page",
        "/docs\x00page",
    ],
)
def test_route_normalization_rejects_protected_encoded_and_unsafe_paths(route):
    with pytest.raises(WebsiteRouteError):
        normalize_route(route)


def test_discovery_rejects_protected_filesystem_route(tmp_path):
    root = www_root(tmp_path, "demo")
    (root / "Api").mkdir()
    (root / "Api" / "index.html").write_text("bad", encoding="utf-8")
    with pytest.raises(WebsiteRouteError, match="protected"):
        WebsiteRouteService([WebsiteRoot("demo_app", root)]).build_plan()


def test_resolve_uses_registry_only_and_cache_can_be_invalidated(tmp_path):
    root = www_root(tmp_path, "demo")
    (root / "about.html").write_text("about", encoding="utf-8")
    service = WebsiteRouteService([WebsiteRoot("demo_app", root)])
    plan = service.build_plan()
    entry = service.resolve("/about/")
    assert entry is plan.entries[0]
    (root / "new.html").write_text("new", encoding="utf-8")
    with pytest.raises(WebsiteRouteError, match="not registered"):
        service.resolve("/new")
    assert service.resolve("/about", plan) is entry
    service.invalidate()
    with pytest.raises(WebsiteRouteError, match="no active"):
        service.resolve("/about")


def test_symlink_escape_is_rejected_where_supported(tmp_path):
    root = www_root(tmp_path, "demo")
    outside = tmp_path / "outside.html"
    outside.write_text("outside", encoding="utf-8")
    try:
        (root / "escaped.html").symlink_to(outside)
    except OSError:
        pytest.skip("file symlinks are unavailable")
    with pytest.raises(WebsiteRouteError, match="escapes"):
        WebsiteRouteService([WebsiteRoot("demo_app", root)]).build_plan()
