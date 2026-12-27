"""Tests for v0.13.0: Query Report Runner, Feature Flags, and Deploy Templates."""

from __future__ import annotations

import pytest

from galaxy.bootstrap.site import bootstrap_site
from galaxy.core.feature_flags import FeatureFlagRegistry
from galaxy.core.query_report import (
    QueryReportError,
    format_report_export,
    run_query_report,
    validate_select_sql,
)
from galaxy.database import connect_site
from galaxy.deploy_templates import (
    render_nginx_site,
    render_supervisor_conf,
    render_systemd_unit,
    validate_domain,
)


def test_query_report_blocks_mutating_and_multi_statements():
    assert validate_select_sql('SELECT name FROM "__Role";') == 'SELECT name FROM "__Role"'
    for bad in (
        "",
        "DELETE FROM \"__Role\"",
        "DROP TABLE \"__Role\"",
        "SELECT 1; DROP TABLE \"__Role\"",
        "UPDATE \"__Role\" SET name = 'x'",
        "SELECT /* comment */ 1; SELECT 2",
    ):
        with pytest.raises(QueryReportError):
            validate_select_sql(bad)


def test_query_report_runs_on_live_pg_and_exports_csv_json(site_config):
    bootstrap_site(site_config)
    conn = connect_site(site_config)
    try:
        res = run_query_report(conn, 'SELECT name FROM "__DocType" ORDER BY name', max_rows=5)
        assert res["columns"] == ["name"]
        assert res["row_count"] == 5
        assert res["truncated"] is True

        mt_csv, csv_txt = format_report_export(res, "csv")
        assert "text/csv" in mt_csv
        assert "name" in csv_txt.splitlines()[0]

        mt_json, json_txt = format_report_export(res, "json")
        assert mt_json == "application/json"
        assert "[" in json_txt
    finally:
        conn.close()


def test_feature_flag_registry_global_and_site_override():
    flags = FeatureFlagRegistry()
    assert flags.is_enabled("studio.codegen_enabled") is True
    assert flags.is_enabled("views.kanban_enabled", site_key="s1") is False
    flags.set_override("views.kanban_enabled", True, site_key="s1")
    assert flags.is_enabled("views.kanban_enabled", site_key="s1") is True
    assert flags.is_enabled("views.kanban_enabled", site_key="s2") is False
    flags.clear_override("views.kanban_enabled", site_key="s1")
    assert flags.is_enabled("views.kanban_enabled", site_key="s1") is False


def test_deploy_templates_reject_injection_and_render_cleanly():
    with pytest.raises(ValueError):
        validate_domain("evil.com; rm -rf /")
    with pytest.raises(ValueError):
        validate_domain("not a domain")

    nginx = render_nginx_site("app.example.com", upstream_port=8020, enable_ssl=True)
    assert "server_name app.example.com;" in nginx
    assert "ssl_certificate /etc/letsencrypt/live/app.example.com/fullchain.pem;" in nginx
    assert "proxy_pass http://127.0.0.1:8020;" in nginx

    unit = render_systemd_unit("site-alpha", working_dir="/opt/galaxy", python_bin="/opt/venv/bin/python", port=8020)
    assert "NoNewPrivileges=true" in unit
    assert "--port 8020" in unit

    sup = render_supervisor_conf("galaxy-worker", working_dir="/opt/galaxy", command="python -m galaxy.cli worker")
    assert "[program:galaxy-worker]" in sup
