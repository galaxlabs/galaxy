"""Tests for v0.10.0: Kernel v15 uniform Core DocTypes & seeded Core __DocPerm."""

from __future__ import annotations

from galaxy.bootstrap.kernel import KERNEL_MIGRATIONS
from galaxy.bootstrap.site import bootstrap_site
from galaxy.database import connect_site
from galaxy.model.meta_service import MetaService


def test_v0100_kernel_v15_uniform_core_doctypes_and_docperm(site_config):
    res = bootstrap_site(site_config)
    assert res.ok, res.error
    assert KERNEL_MIGRATIONS[-1][0] >= 15

    conn = connect_site(site_config)
    try:
        # All 5 tables must expose uniform `name` column
        for table in (
            "__Custom Field",
            "__Property Override",
            "__Installed Application",
            "__Metadata Draft",
            "__Session",
        ):
            col = conn.execute(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = %s AND column_name = 'name'",
                (table,),
            ).fetchone()
            assert col is not None, f"missing name column on {table}"

        meta = MetaService(conn, site_config.identity)
        names = {b.doctype for b in meta.list_meta()}
        expected = {
            "Custom Field",
            "Property Override",
            "Installed Application",
            "Metadata Draft",
            "Session",
        }
        assert expected.issubset(names)

        # Sensitive token_hash MUST NEVER be in readable_fields
        session_bundle = meta.get_meta("Session")
        assert "token_hash" not in session_bundle.readable_fields

        # Core __DocPerm MUST be seeded (non-empty) with System Manager rules
        count = conn.execute(
            'SELECT COUNT(*) AS c FROM "__DocPerm" WHERE role = %s',
            ("System Manager",),
        ).fetchone()["c"]
        assert count >= 20
    finally:
        conn.close()
