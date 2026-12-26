"""Focused CLI runtime metadata tests."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from galaxy.bootstrap.site import bootstrap_site
from galaxy.cli import cmd_meta_compile
from galaxy.model.meta_service import MetaService

from galaxy.database import connect_site


def test_meta_compile_uses_installed_metadata_overlays(
    site_config, conn, capsys, monkeypatch
):
    result = bootstrap_site(site_config)
    assert result.ok, result.error
    conn.execute(
        'INSERT INTO "__Custom Field" '
        '(id, name, target_doctype, fieldname, label, fieldtype, insert_after) '
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (str(uuid.uuid4()), "cli-overlay", "Application", "cli_overlay",
         "CLI Overlay", "Data", "app_name"),
    )
    conn.commit()

    calls = 0
    original_list_meta = MetaService.list_meta

    def tracked_list_meta(self, *args, **kwargs):
        nonlocal calls
        calls += 1
        return original_list_meta(self, *args, **kwargs)

    monkeypatch.setattr(MetaService, "list_meta", tracked_list_meta)
    args = SimpleNamespace(
        site=site_config.site_name, sites_dir=str(site_config.path.parent.parent)
    )
    assert cmd_meta_compile(args) == 0
    assert calls == 1

    verify_conn = connect_site(site_config)
    try:
        expected_fields = len(
            MetaService(verify_conn, site_config.identity)
            .get_meta("Application")
            .fields
        )
    finally:
        verify_conn.close()
    output = capsys.readouterr().out
    application_line = next(
        line for line in output.splitlines() if line.startswith("Application:")
    )
    assert f"fields={expected_fields}" in application_line
