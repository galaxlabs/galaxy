"""Shared pytest fixtures for F1 kernel tests.

Requires a reachable PostgreSQL server.  Defaults: host localhost,
port 5432, user postgres, password postgres.  Override with env vars:

    GALAXY_TEST_DB_HOST
    GALAXY_TEST_DB_PORT
    GALAXY_TEST_DB_USER
    GALAXY_TEST_DB_PASSWORD
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

import psycopg
import pytest

from galaxy.config import SiteConfig, create_site_config
from galaxy.database import (
    connect_admin,
    connect_site,
    drop_database,
    drop_role,
    provision_site_database,
    site_role_name,
)

DB_HOST = os.environ.get("GALAXY_TEST_DB_HOST", "localhost")
DB_PORT = int(os.environ.get("GALAXY_TEST_DB_PORT", "5432"))
DB_USER = os.environ.get("GALAXY_TEST_DB_USER", "postgres")
DB_PASSWORD = os.environ.get("GALAXY_TEST_DB_PASSWORD", "postgres")


@pytest.fixture(scope="session")
def admin_conn():
    conn = connect_admin(host=DB_HOST, port=DB_PORT, user=DB_USER,
                         password=DB_PASSWORD)
    yield conn
    conn.close()


@pytest.fixture()
def site_config(tmp_path, admin_conn) -> SiteConfig:
    """Create a throwaway site + database, dropped after the test."""
    site_name = f"t{uuid.uuid4().hex[:8]}.local"
    db_name = f"galaxy_{site_name.replace('.', '_')}"
    password = uuid.uuid4().hex
    role = site_role_name(db_name)
    try:
        provision_site_database(admin_conn, db_name, password)
        cfg = create_site_config(
            sites_dir=str(tmp_path),
            site_name=site_name,
            db_name=db_name,
            db_host=DB_HOST,
            db_port=DB_PORT,
            db_user=role,
            db_password=password,
        )
        yield cfg
    finally:
        drop_database(admin_conn, db_name)
        drop_role(admin_conn, role)


@pytest.fixture()
def conn(site_config) -> psycopg.Connection:
    c = connect_site(site_config)
    yield c
    c.close()


def bootstrap(cfg: SiteConfig):
    from galaxy.bootstrap.site import bootstrap_site
    result = bootstrap_site(cfg)
    assert result.ok, f"bootstrap failed: {result.error} steps={result.steps}"
    return result


@dataclass
class LiveSite:
    config: SiteConfig
    conn: psycopg.Connection
    value: str
    operation_id: str
    migration_id: str
    fixture_id: str
    route_id: str
    asset_id: str
    asset_source: Path
    route_source: Path
    recovery_file: Path


@dataclass
class LiveSitePair:
    a: LiveSite
    b: LiveSite


def _seed_overlap(cfg: SiteConfig, conn: psycopg.Connection, value: str) -> LiveSite:
    from galaxy.fixtures.parser import canonical_hash

    doctype_id = str(uuid.uuid4())
    conn.execute(
        'CREATE TABLE tabisolation_record ('
        "id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE, owner TEXT, "
        "created_at TIMESTAMPTZ, created_by TEXT, modified_at TIMESTAMPTZ, "
        "modified_by TEXT, revision INTEGER NOT NULL DEFAULT 1, "
        "lifecycle_state TEXT, docstatus INTEGER, is_archived BOOLEAN, "
        "site_value TEXT NOT NULL)"
    )
    conn.execute(
        'INSERT INTO "__DocType" '
        "(id, name, label, application, module, storage_mode, table_name, api_exposure) "
        "VALUES (%s, 'Isolation Record', 'Isolation Record', 'Galaxy Core', 'Core', "
        "'table', 'tabisolation_record', 'authenticated')",
        (doctype_id,),
    )
    conn.execute(
        'INSERT INTO "__DocField" '
        "(id, name, parent_id, parent_doctype, parent_field, fieldname, label, "
        "fieldtype, idx, required, nullable, in_list_view) VALUES "
        "(%s, 'Isolation Record-site_value', %s, 'DocType', 'fields', "
        "'site_value', 'Site Value', 'Data', 1, TRUE, FALSE, TRUE)",
        (str(uuid.uuid4()), doctype_id),
    )
    conn.execute(
        'INSERT INTO "__Metadata Version" '
        "(id, doctype, metadata_version, metadata_hash, customization_version) "
        "VALUES (%s, 'Isolation Record', 1, %s, 0)",
        (str(uuid.uuid4()), uuid.uuid4().hex),
    )
    conn.execute(
        'INSERT INTO tabisolation_record '
        "(id, name, owner, created_at, created_by, modified_at, modified_by, "
        "site_value, lifecycle_state, docstatus, is_archived) VALUES "
        "(%s, 'shared-document', 'Administrator', now(), 'Administrator', now(), "
        "'Administrator', %s, 'active', 0, FALSE)",
        (str(uuid.uuid4()), value),
    )

    operation_id = str(uuid.uuid4())
    migration_id = f"shared-migration-{value}"
    fixture_id = str(uuid.uuid4())
    route_id = str(uuid.uuid4())
    asset_id = str(uuid.uuid4())
    plan = json.dumps({"site_fingerprint": cfg.identity.fingerprint})
    conn.execute(
        'INSERT INTO "__App Operation" '
        "(id, operation, app_name, status, phase, plan_hash, source_path, "
        "manifest_hash, metadata_hash, plan_json, requested_by) VALUES "
        "(%s, 'install', 'shared_app', 'completed', 'completed', %s, %s, %s, %s, %s, "
        "'Administrator')",
        (operation_id, f"app-plan-{value}", str(cfg.path.parent / "apps/shared_app"),
         f"manifest-{value}", f"metadata-{value}", plan),
    )
    conn.execute(
        'INSERT INTO "__Migration Record" '
        "(id, migration_id, site, application, plan_hash, operations_json, status, "
        "executed_by, executed_at) VALUES (%s, %s, %s, 'shared_app', %s, '[]', "
        "'applied', 'Administrator', now())",
        (str(uuid.uuid4()), migration_id, cfg.site_key, f"migration-plan-{value}"),
    )
    conn.execute(
        'INSERT INTO "__Fixture Sync Record" '
        "(id, application, fixture_set, fixture_version, fixture_hash, plan_hash, "
        "status, operations_json, executed_by, started_at, finished_at) VALUES "
        "(%s, 'Shared App', 'shared', '1.0.0', %s, %s, 'applied', '[]', "
        "'Administrator', now(), now())",
        (fixture_id, f"fixture-{value}", f"fixture-plan-{value}"),
    )
    manifest_json = "[]"
    conn.execute(
        'INSERT INTO "__Asset Manifest" '
        "(id, app_name, app_version, manifest_hash, manifest_json, status, active, "
        "operation_id) VALUES (%s, 'shared_app', '1.0.0', %s, %s, 'active', TRUE, %s)",
        (asset_id, canonical_hash([]), manifest_json, operation_id),
    )
    conn.execute(
        'INSERT INTO "__Website Route Registry" '
        "(id, route, canonical_route, app_name, app_version, source_path, content_hash, "
        "route_json, status, active, operation_id) VALUES "
        "(%s, '/shared', '/shared', 'shared_app', '1.0.0', 'shared.html', %s, %s, "
        "'active', TRUE, %s)",
        (route_id, f"route-{value}", json.dumps({"route": "/shared"}), operation_id),
    )
    conn.commit()

    source_root = cfg.path.parent / "sources" / "shared_app"
    asset_source = source_root / "public"
    route_source = source_root / "www"
    asset_source.mkdir(parents=True)
    route_source.mkdir(parents=True)
    (asset_source / "shared.js").write_bytes(f"asset-{value}".encode())
    (route_source / "shared.html").write_text(f"route-{value}", encoding="utf-8")
    recovery_file = cfg.path.parent / ".asset-staging" / f"recovery-{value}.bin"
    recovery_file.parent.mkdir(exist_ok=True)
    recovery_file.write_bytes(f"recovery-{value}".encode())
    return LiveSite(
        cfg, conn, value, operation_id, migration_id, fixture_id, route_id,
        asset_id, asset_source, route_source, recovery_file,
    )


@pytest.fixture()
def live_site_pair(tmp_path, admin_conn) -> LiveSitePair:
    """Provision two bootstrapped, restricted, overlapping PostgreSQL sites."""
    from galaxy.bootstrap.site import bootstrap_site
    from galaxy.web.auth import seed_administrator

    sites: list[LiveSite] = []
    resources: list[tuple[str, str]] = []
    try:
        for suffix, value in (("a", "SITE-A"), ("b", "SITE-B")):
            site_name = f"{suffix}-{uuid.uuid4().hex[:8]}.local"
            db_name = f"galaxy_{site_name.replace('.', '_').replace('-', '_')}"
            password = uuid.uuid4().hex
            role = site_role_name(db_name)
            resources.append((db_name, role))
            provision_site_database(admin_conn, db_name, password)
            cfg = create_site_config(
                tmp_path, site_name, db_name=db_name, db_host=DB_HOST,
                db_port=DB_PORT, db_user=role, db_password=password,
            )
            result = bootstrap_site(cfg)
            assert result.ok, result.error
            seed_administrator(cfg, password="Admin!12345")
            sites.append(_seed_overlap(cfg, connect_site(cfg), value))
        yield LiveSitePair(sites[0], sites[1])
    finally:
        for site in sites:
            site.conn.close()
        for db_name, role in reversed(resources):
            drop_database(admin_conn, db_name)
            drop_role(admin_conn, role)
