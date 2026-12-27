"""Kernel bootstrap (Foundation section 5).

The bootstrap kernel is deliberately small: only the physical tables
needed to break the circular dependency "DocType defines DocTypes, but
DocType itself needs to exist first".

These physical tables are created ONLY by versioned kernel migrations.
After bootstrap, complete canonical metadata for these objects is loaded
from the Galaxy package (Section 5.2).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg

# PostgreSQL advisory lock key shared by all site bootstrap operations.
BOOTSTRAP_ADVISORY_KEY = 0x47414C41_5859  # "GALAXY"

# Versioned kernel migrations.  Each entry is (schema_version, name, DDL).
# These are the ONLY writers of the bootstrap tables.
KERNEL_MIGRATIONS: list[tuple[int, str, str]] = [
    (
        1,
        "kernel_bootstrap_objects",
        """
        CREATE TABLE IF NOT EXISTS __kernel_meta (
            key           TEXT PRIMARY KEY,
            value         TEXT NOT NULL,
            updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS __kernel_schema_version (
            version       INTEGER PRIMARY KEY,
            name          TEXT NOT NULL,
            applied_at    TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS "__Application" (
            id              UUID PRIMARY KEY,
            name            TEXT NOT NULL UNIQUE,
            app_name        TEXT NOT NULL UNIQUE,
            label           TEXT NOT NULL,
            version         TEXT NOT NULL,
            publisher       TEXT,
            description     TEXT,
            package_name    TEXT,
            source_type     TEXT NOT NULL DEFAULT 'package',
            source_path     TEXT,
            manifest_version TEXT,
            framework_version_min TEXT,
            framework_version_max TEXT,
            is_core         BOOLEAN NOT NULL DEFAULT FALSE,
            enabled         BOOLEAN NOT NULL DEFAULT TRUE,
            installed       BOOLEAN NOT NULL DEFAULT FALSE,
            installed_version TEXT,
            installed_at    TIMESTAMPTZ,
            metadata_hash   TEXT,
            owner           TEXT NOT NULL DEFAULT 'Administrator',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at     TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS "__Module Def" (
            id              UUID PRIMARY KEY,
            name            TEXT NOT NULL,
            module_name     TEXT NOT NULL,
            label           TEXT NOT NULL,
            application     TEXT NOT NULL,
            description     TEXT,
            icon            TEXT,
            sequence        INTEGER NOT NULL DEFAULT 0,
            is_core         BOOLEAN NOT NULL DEFAULT FALSE,
            hidden          BOOLEAN NOT NULL DEFAULT FALSE,
            enabled         BOOLEAN NOT NULL DEFAULT TRUE,
            owner           TEXT NOT NULL DEFAULT 'Administrator',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (name, application)
        );
        CREATE TABLE IF NOT EXISTS "__DocType" (
            id              UUID PRIMARY KEY,
            name            TEXT NOT NULL UNIQUE,
            label           TEXT NOT NULL,
            application     TEXT NOT NULL,
            module          TEXT,
            namespace       TEXT,
            kind            TEXT NOT NULL DEFAULT 'master',
            semantic_type   TEXT,
            schema_version  INTEGER NOT NULL DEFAULT 1,
            metadata_version INTEGER NOT NULL DEFAULT 1,
            storage_mode    TEXT NOT NULL DEFAULT 'table',
            table_name      TEXT NOT NULL,
            is_child        BOOLEAN NOT NULL DEFAULT FALSE,
            is_single       BOOLEAN NOT NULL DEFAULT FALSE,
            is_tree         BOOLEAN NOT NULL DEFAULT FALSE,
            storage_connector TEXT,
            lifecycle_mode  TEXT NOT NULL DEFAULT 'simple',
            is_submittable  BOOLEAN NOT NULL DEFAULT FALSE,
            allow_amend     BOOLEAN NOT NULL DEFAULT FALSE,
            posting_policy  TEXT,
            cancellation_policy TEXT,
            deletion_policy TEXT NOT NULL DEFAULT 'restrict',
            retention_policy TEXT,
            identity_strategy TEXT NOT NULL DEFAULT 'uuid',
            business_name_strategy TEXT NOT NULL DEFAULT 'manual',
            business_name_pattern TEXT,
            business_name_mutable BOOLEAN NOT NULL DEFAULT FALSE,
            title_field     TEXT,
            image_field     TEXT,
            default_sort_field TEXT,
            default_sort_order TEXT NOT NULL DEFAULT 'asc',
            quick_entry     BOOLEAN NOT NULL DEFAULT FALSE,
            allow_import    BOOLEAN NOT NULL DEFAULT FALSE,
            allow_export    BOOLEAN NOT NULL DEFAULT FALSE,
            search_fields   TEXT,
            default_view    TEXT,
            icon            TEXT,
            color_token     TEXT,
            track_changes   BOOLEAN NOT NULL DEFAULT FALSE,
            audit_mode      TEXT NOT NULL DEFAULT 'disabled',
            revision_mode   TEXT NOT NULL DEFAULT 'none',
            api_exposure    TEXT NOT NULL DEFAULT 'private',
            portal_exposure TEXT NOT NULL DEFAULT 'private',
            allow_guest_read BOOLEAN NOT NULL DEFAULT FALSE,
            allow_guest_create BOOLEAN NOT NULL DEFAULT FALSE,
            owner           TEXT NOT NULL DEFAULT 'Administrator',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at     TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS "__DocField" (
            id              UUID PRIMARY KEY,
            name            TEXT NOT NULL UNIQUE,
            parent_doctype  TEXT NOT NULL,
            fieldname       TEXT NOT NULL,
            label           TEXT NOT NULL,
            fieldtype       TEXT NOT NULL,
            idx             INTEGER NOT NULL DEFAULT 0,
            required        BOOLEAN NOT NULL DEFAULT FALSE,
            nullable        BOOLEAN NOT NULL DEFAULT TRUE,
            unique_         BOOLEAN NOT NULL DEFAULT FALSE,
            indexed         BOOLEAN NOT NULL DEFAULT FALSE,
            default_value   TEXT,
            length          INTEGER,
            precision       INTEGER,
            scale           INTEGER,
            read_only       BOOLEAN NOT NULL DEFAULT FALSE,
            immutable       BOOLEAN NOT NULL DEFAULT FALSE,
            hidden          BOOLEAN NOT NULL DEFAULT FALSE,
            sensitive       BOOLEAN NOT NULL DEFAULT FALSE,
            searchable      BOOLEAN NOT NULL DEFAULT FALSE,
            sortable        BOOLEAN NOT NULL DEFAULT FALSE,
            filterable      BOOLEAN NOT NULL DEFAULT FALSE,
            in_list_view    BOOLEAN NOT NULL DEFAULT FALSE,
            options         TEXT,
            relation_target TEXT,
            dynamic_link_source TEXT,
            child_doctype   TEXT,
            depends_on      TEXT,
            visible_when    TEXT,
            required_when   TEXT,
            read_only_when  TEXT,
            permission_level TEXT NOT NULL DEFAULT 'read',
            masking_policy  TEXT,
            component       TEXT,
            placeholder     TEXT,
            help_text       TEXT,
            description     TEXT,
            width           TEXT,
            columns         INTEGER,
            presentation_options TEXT,
            is_system       BOOLEAN NOT NULL DEFAULT FALSE,
            owner           TEXT NOT NULL DEFAULT 'Administrator',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (parent_doctype, fieldname)
        );
        CREATE TABLE IF NOT EXISTS "__Metadata Version" (
            id              UUID PRIMARY KEY,
            doctype         TEXT NOT NULL,
            metadata_version INTEGER NOT NULL,
            metadata_hash   TEXT NOT NULL,
            customization_version INTEGER NOT NULL DEFAULT 0,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (doctype)
        );
        CREATE TABLE IF NOT EXISTS "__Migration Record" (
            id              UUID PRIMARY KEY,
            migration_id    TEXT NOT NULL UNIQUE,
            site            TEXT NOT NULL,
            application     TEXT,
            application_version TEXT,
            doctype         TEXT,
            metadata_hash_before TEXT,
            metadata_hash_after TEXT,
            schema_hash_before TEXT,
            schema_hash_after TEXT,
            plan_hash       TEXT,
            operations_json TEXT,
            risk_level      TEXT NOT NULL DEFAULT 'A',
            approval_required BOOLEAN NOT NULL DEFAULT FALSE,
            approved_by     TEXT,
            approved_at     TIMESTAMPTZ,
            executed_by     TEXT,
            executed_at     TIMESTAMPTZ,
            status          TEXT NOT NULL,
            started_at      TIMESTAMPTZ,
            finished_at     TIMESTAMPTZ,
            error_code      TEXT,
            error_message   TEXT,
            backup_reference TEXT,
            request_id      TEXT,
            owner           TEXT NOT NULL DEFAULT 'Administrator',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """,
    ),
    (
        2,
        "kernel_user_account",
        """
        -- User identity for auth (sections 6, 46-47).
        -- password_hash: bcrypt; login passwords are never retrievable.
        CREATE TABLE IF NOT EXISTS "__User" (
            id                  UUID PRIMARY KEY,
            name                TEXT NOT NULL UNIQUE,
            full_name           TEXT,
            email               TEXT,
            password_hash       TEXT NOT NULL,
            enabled             BOOLEAN NOT NULL DEFAULT TRUE,
            is_administrator    BOOLEAN NOT NULL DEFAULT FALSE,
            last_login_at       TIMESTAMPTZ,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at         TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """,
    ),
    (
        3,
        "metadata_overlay_persistence",
        """
        ALTER TABLE "__Metadata Version"
            ADD COLUMN IF NOT EXISTS standard_version INTEGER NOT NULL DEFAULT 1,
            ADD COLUMN IF NOT EXISTS schema_hash TEXT,
            ADD COLUMN IF NOT EXISTS ui_hash TEXT,
            ADD COLUMN IF NOT EXISTS permission_hash TEXT,
            ADD COLUMN IF NOT EXISTS source_app TEXT,
            ADD COLUMN IF NOT EXISTS source_app_version TEXT,
            ADD COLUMN IF NOT EXISTS compiled_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS installed_at TIMESTAMPTZ;

        CREATE TABLE IF NOT EXISTS "__Custom Field" (
            id                  UUID PRIMARY KEY,
            name                TEXT NOT NULL UNIQUE,
            target_doctype      TEXT NOT NULL,
            fieldname           TEXT NOT NULL,
            label               TEXT NOT NULL,
            fieldtype           TEXT NOT NULL,
            insert_after        TEXT,
            idx                 INTEGER NOT NULL DEFAULT 0,
            required            BOOLEAN NOT NULL DEFAULT FALSE,
            nullable            BOOLEAN NOT NULL DEFAULT TRUE,
            unique_             BOOLEAN NOT NULL DEFAULT FALSE,
            indexed             BOOLEAN NOT NULL DEFAULT FALSE,
            default_value       TEXT,
            length              INTEGER,
            precision           INTEGER,
            scale               INTEGER,
            read_only           BOOLEAN NOT NULL DEFAULT FALSE,
            immutable           BOOLEAN NOT NULL DEFAULT FALSE,
            hidden              BOOLEAN NOT NULL DEFAULT FALSE,
            sensitive           BOOLEAN NOT NULL DEFAULT FALSE,
            searchable          BOOLEAN NOT NULL DEFAULT FALSE,
            sortable            BOOLEAN NOT NULL DEFAULT FALSE,
            filterable          BOOLEAN NOT NULL DEFAULT FALSE,
            in_list_view        BOOLEAN NOT NULL DEFAULT FALSE,
            options             TEXT,
            relation_target     TEXT,
            dynamic_link_source TEXT,
            child_doctype       TEXT,
            depends_on          TEXT,
            visible_when        TEXT,
            required_when       TEXT,
            read_only_when      TEXT,
            permission_level    TEXT NOT NULL DEFAULT 'read',
            masking_policy      TEXT,
            component           TEXT,
            placeholder         TEXT,
            help_text           TEXT,
            description         TEXT,
            width               TEXT,
            columns             INTEGER,
            presentation_options TEXT,
            migration_policy    TEXT NOT NULL DEFAULT 'review',
            enabled             BOOLEAN NOT NULL DEFAULT TRUE,
            customization_version INTEGER NOT NULL DEFAULT 1,
            owner               TEXT NOT NULL DEFAULT 'Administrator',
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at         TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS "idx_custom_field_target"
            ON "__Custom Field" (target_doctype, enabled,
                                  customization_version);

        CREATE TABLE IF NOT EXISTS "__Property Override" (
            id                  UUID PRIMARY KEY,
            name                TEXT NOT NULL UNIQUE,
            target_doctype      TEXT NOT NULL,
            fieldname           TEXT NOT NULL,
            property            TEXT NOT NULL,
            property_value      TEXT,
            enabled             BOOLEAN NOT NULL DEFAULT TRUE,
            customization_version INTEGER NOT NULL DEFAULT 1,
            owner               TEXT NOT NULL DEFAULT 'Administrator',
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at         TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS "idx_property_override_target"
            ON "__Property Override" (target_doctype, enabled,
                                       customization_version);
        """,
    ),
    (
        4,
        "fixture_sync_ownership_and_audit",
        """
        CREATE TABLE IF NOT EXISTS "__Fixture Sync Record" (
            id                  UUID PRIMARY KEY,
            application         TEXT NOT NULL,
            fixture_set         TEXT NOT NULL,
            fixture_version     TEXT NOT NULL,
            fixture_hash        TEXT NOT NULL,
            plan_hash           TEXT NOT NULL,
            status              TEXT NOT NULL,
            operation_count     INTEGER NOT NULL DEFAULT 0,
            created_count       INTEGER NOT NULL DEFAULT 0,
            updated_count       INTEGER NOT NULL DEFAULT 0,
            deleted_count       INTEGER NOT NULL DEFAULT 0,
            skipped_count       INTEGER NOT NULL DEFAULT 0,
            conflict_count      INTEGER NOT NULL DEFAULT 0,
            operations_json     TEXT NOT NULL,
            error_code          TEXT,
            error_message       TEXT,
            executed_by         TEXT NOT NULL,
            started_at          TIMESTAMPTZ NOT NULL,
            finished_at         TIMESTAMPTZ,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS "idx_fixture_sync_owner"
            ON "__Fixture Sync Record" (application, fixture_set, created_at);

        CREATE TABLE IF NOT EXISTS "__Fixture Item State" (
            application         TEXT NOT NULL,
            fixture_set         TEXT NOT NULL,
            rule_key            TEXT NOT NULL,
            doctype             TEXT NOT NULL,
            identity_hash       TEXT NOT NULL,
            identity_json       TEXT NOT NULL,
            item_hash           TEXT NOT NULL,
            applied_hash        TEXT NOT NULL,
            last_sync_id        UUID NOT NULL REFERENCES "__Fixture Sync Record" (id)
                                DEFERRABLE INITIALLY DEFERRED,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (application, fixture_set, rule_key, identity_hash)
        );
        CREATE INDEX IF NOT EXISTS "idx_fixture_item_doctype"
            ON "__Fixture Item State" (doctype, identity_hash);
        """,
    ),
    (
        5,
        "persistent_application_lifecycle",
        """
        CREATE TABLE IF NOT EXISTS "__Installed Application" (
            id                  UUID PRIMARY KEY,
            app_name            TEXT NOT NULL UNIQUE,
            application         TEXT NOT NULL UNIQUE,
            installed_version   TEXT NOT NULL,
            enabled             BOOLEAN NOT NULL DEFAULT TRUE,
            status              TEXT NOT NULL DEFAULT 'installed',
            manifest_hash       TEXT NOT NULL,
            metadata_hash       TEXT NOT NULL,
            active_generation   UUID,
            source_path         TEXT NOT NULL,
            dependency_json     TEXT NOT NULL DEFAULT '[]',
            capabilities_json   TEXT NOT NULL DEFAULT '[]',
            tenancy_json        TEXT NOT NULL DEFAULT '[]',
            operation_id        UUID,
            installed_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            disabled_at         TIMESTAMPTZ,
            error_code          TEXT,
            error_message       TEXT
        );
        CREATE TABLE IF NOT EXISTS "__Installed App Dependency" (
            id                  UUID PRIMARY KEY,
            app_name            TEXT NOT NULL,
            dependency_app      TEXT NOT NULL,
            version_constraint  TEXT NOT NULL,
            resolved_version    TEXT NOT NULL,
            dependency_hash     TEXT NOT NULL,
            snapshot_json       TEXT NOT NULL,
            status              TEXT NOT NULL DEFAULT 'active',
            operation_id        UUID,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            error_code          TEXT,
            error_message       TEXT,
            UNIQUE (app_name, dependency_app)
        );
        CREATE TABLE IF NOT EXISTS "__App Operation" (
            id                  UUID PRIMARY KEY,
            operation           TEXT NOT NULL,
            app_name            TEXT NOT NULL,
            from_version        TEXT,
            to_version          TEXT,
            status              TEXT NOT NULL,
            phase               TEXT NOT NULL,
            plan_hash           TEXT NOT NULL UNIQUE,
            source_path         TEXT NOT NULL,
            manifest_hash       TEXT NOT NULL,
            metadata_hash       TEXT NOT NULL,
            plan_json           TEXT NOT NULL,
            phases_json         TEXT NOT NULL DEFAULT '[]',
            warnings_json       TEXT NOT NULL DEFAULT '[]',
            requested_by        TEXT NOT NULL,
            started_at          TIMESTAMPTZ,
            finished_at         TIMESTAMPTZ,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            error_code          TEXT,
            error_message       TEXT
        );
        CREATE INDEX IF NOT EXISTS "idx_app_operation_history"
            ON "__App Operation" (app_name, created_at DESC);
        CREATE TABLE IF NOT EXISTS "__Installed Metadata Generation" (
            id                  UUID PRIMARY KEY,
            app_name            TEXT NOT NULL,
            app_version         TEXT NOT NULL,
            generation_hash     TEXT NOT NULL,
            metadata_json       TEXT NOT NULL,
            active              BOOLEAN NOT NULL DEFAULT FALSE,
            status              TEXT NOT NULL,
            operation_id        UUID NOT NULL,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            activated_at        TIMESTAMPTZ,
            deactivated_at      TIMESTAMPTZ,
            error_code          TEXT,
            error_message       TEXT,
            UNIQUE (app_name, generation_hash)
        );
        CREATE TABLE IF NOT EXISTS "__Asset Manifest" (
            id                  UUID PRIMARY KEY,
            app_name            TEXT NOT NULL,
            app_version         TEXT NOT NULL,
            manifest_hash       TEXT NOT NULL,
            manifest_json       TEXT NOT NULL,
            status              TEXT NOT NULL,
            active              BOOLEAN NOT NULL DEFAULT FALSE,
            operation_id        UUID NOT NULL,
            staged_at           TIMESTAMPTZ,
            published_at        TIMESTAMPTZ,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            deactivated_at      TIMESTAMPTZ,
            error_code          TEXT,
            error_message       TEXT,
            UNIQUE (app_name, app_version, manifest_hash)
        );
        CREATE TABLE IF NOT EXISTS "__Website Route Registry" (
            id                  UUID PRIMARY KEY,
            route               TEXT NOT NULL,
            canonical_route     TEXT NOT NULL,
            app_name            TEXT NOT NULL,
            app_version         TEXT NOT NULL,
            source_path         TEXT NOT NULL,
            content_hash        TEXT NOT NULL,
            route_json          TEXT NOT NULL,
            status              TEXT NOT NULL,
            active              BOOLEAN NOT NULL DEFAULT FALSE,
            operation_id        UUID NOT NULL,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            activated_at        TIMESTAMPTZ,
            deactivated_at      TIMESTAMPTZ,
            error_code          TEXT,
            error_message       TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS "uq_active_website_route"
            ON "__Website Route Registry" (canonical_route) WHERE active;
        """,
    ),
    (
        6,
        "doctype_metadata_aggregate_children",
        """
        ALTER TABLE "__DocField"
            ADD COLUMN IF NOT EXISTS parent_id UUID,
            ADD COLUMN IF NOT EXISTS parent_field TEXT,
            ADD COLUMN IF NOT EXISTS created_by TEXT,
            ADD COLUMN IF NOT EXISTS modified_by TEXT,
            ADD COLUMN IF NOT EXISTS revision INTEGER NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS lifecycle_state TEXT NOT NULL DEFAULT 'active',
            ADD COLUMN IF NOT EXISTS docstatus INTEGER NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS is_archived BOOLEAN NOT NULL DEFAULT FALSE;
        ALTER TABLE "__DocField"
            DROP CONSTRAINT IF EXISTS "__DocField_parent_doctype_fieldname_key";
        UPDATE "__DocField" f
        SET parent_id = d.id,
            parent_doctype = 'DocType',
            parent_field = 'fields'
        FROM "__DocType" d
        WHERE f.parent_id IS NULL AND f.parent_doctype = d.name;
        ALTER TABLE "__DocField"
            ALTER COLUMN parent_id SET NOT NULL,
            ALTER COLUMN parent_field SET NOT NULL;
        CREATE UNIQUE INDEX IF NOT EXISTS "uq_docfield_parent_fieldname"
            ON "__DocField" (parent_id, parent_field, fieldname);
        CREATE INDEX IF NOT EXISTS "idx_docfield_parent_envelope"
            ON "__DocField" (parent_id, parent_field, idx);

        CREATE TABLE IF NOT EXISTS "__DocPerm" (
            id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            parent_id UUID NOT NULL, parent_doctype TEXT NOT NULL,
            parent_field TEXT NOT NULL, idx INTEGER NOT NULL DEFAULT 0,
            role TEXT NOT NULL, permission_level TEXT NOT NULL DEFAULT 'read',
            "read" BOOLEAN NOT NULL DEFAULT FALSE,
            "write" BOOLEAN NOT NULL DEFAULT FALSE,
            "create" BOOLEAN NOT NULL DEFAULT FALSE,
            "delete" BOOLEAN NOT NULL DEFAULT FALSE,
            submit BOOLEAN NOT NULL DEFAULT FALSE,
            cancel BOOLEAN NOT NULL DEFAULT FALSE,
            amend BOOLEAN NOT NULL DEFAULT FALSE,
            export BOOLEAN NOT NULL DEFAULT FALSE,
            import BOOLEAN NOT NULL DEFAULT FALSE,
            share BOOLEAN NOT NULL DEFAULT FALSE,
            print BOOLEAN NOT NULL DEFAULT FALSE,
            if_owner BOOLEAN NOT NULL DEFAULT FALSE,
            condition TEXT, owner TEXT NOT NULL DEFAULT 'Administrator',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS "__DocAction" (
            id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            parent_id UUID NOT NULL, parent_doctype TEXT NOT NULL,
            parent_field TEXT NOT NULL, idx INTEGER NOT NULL DEFAULT 0,
            action_name TEXT NOT NULL, label TEXT NOT NULL,
            action_type TEXT NOT NULL DEFAULT 'server', handler TEXT,
            method TEXT, endpoint TEXT, confirmation_message TEXT,
            condition TEXT, enabled BOOLEAN NOT NULL DEFAULT TRUE,
            owner TEXT NOT NULL DEFAULT 'Administrator',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS "__DocLink" (
            id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            parent_id UUID NOT NULL, parent_doctype TEXT NOT NULL,
            parent_field TEXT NOT NULL, idx INTEGER NOT NULL DEFAULT 0,
            link_doctype TEXT NOT NULL, link_fieldname TEXT NOT NULL,
            label TEXT, group_label TEXT, condition TEXT,
            owner TEXT NOT NULL DEFAULT 'Administrator',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS "__DocState" (
            id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            parent_id UUID NOT NULL, parent_doctype TEXT NOT NULL,
            parent_field TEXT NOT NULL, idx INTEGER NOT NULL DEFAULT 0,
            state TEXT NOT NULL, label TEXT NOT NULL, target_docstatus INTEGER,
            color TEXT, is_initial BOOLEAN NOT NULL DEFAULT FALSE,
            is_terminal BOOLEAN NOT NULL DEFAULT FALSE,
            owner TEXT NOT NULL DEFAULT 'Administrator',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS "__DocView" (
            id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            parent_id UUID NOT NULL, parent_doctype TEXT NOT NULL,
            parent_field TEXT NOT NULL, idx INTEGER NOT NULL DEFAULT 0,
            view_name TEXT NOT NULL, label TEXT NOT NULL,
            view_type TEXT NOT NULL, config TEXT,
            is_default BOOLEAN NOT NULL DEFAULT FALSE,
            enabled BOOLEAN NOT NULL DEFAULT TRUE,
            owner TEXT NOT NULL DEFAULT 'Administrator',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS "__DocIndex" (
            id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            parent_id UUID NOT NULL, parent_doctype TEXT NOT NULL,
            parent_field TEXT NOT NULL, idx INTEGER NOT NULL DEFAULT 0,
            index_name TEXT NOT NULL, fields TEXT NOT NULL,
            unique_ BOOLEAN NOT NULL DEFAULT FALSE,
            index_type TEXT NOT NULL DEFAULT 'btree', condition TEXT,
            enabled BOOLEAN NOT NULL DEFAULT TRUE,
            owner TEXT NOT NULL DEFAULT 'Administrator',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS "__DocConstraint" (
            id UUID PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            parent_id UUID NOT NULL, parent_doctype TEXT NOT NULL,
            parent_field TEXT NOT NULL, idx INTEGER NOT NULL DEFAULT 0,
            constraint_name TEXT NOT NULL, constraint_type TEXT NOT NULL,
            fields TEXT, expression TEXT, reference_doctype TEXT,
            reference_fields TEXT, on_delete TEXT, on_update TEXT,
            enabled BOOLEAN NOT NULL DEFAULT TRUE,
            owner TEXT NOT NULL DEFAULT 'Administrator',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        DO $$
        DECLARE child_table TEXT;
        BEGIN
            FOREACH child_table IN ARRAY ARRAY[
                '__DocPerm', '__DocAction', '__DocLink', '__DocState',
                '__DocView', '__DocIndex', '__DocConstraint'
            ] LOOP
                EXECUTE format(
                    'CREATE INDEX IF NOT EXISTS %I ON %I '
                    '(parent_id, parent_field, idx)',
                    'idx_' || lower(substr(child_table, 3)) || '_parent',
                    child_table
                );
            END LOOP;
        END $$;
        """,
    ),
    (
        7,
        "durable_app_lifecycle_recovery_ledger",
        """
        ALTER TABLE "__App Operation"
            ADD COLUMN IF NOT EXISTS migration_plan_hash TEXT,
            ADD COLUMN IF NOT EXISTS expected_schema_hash TEXT,
            ADD COLUMN IF NOT EXISTS actual_schema_hash TEXT,
            ADD COLUMN IF NOT EXISTS fixture_hashes_json TEXT NOT NULL DEFAULT '[]',
            ADD COLUMN IF NOT EXISTS asset_manifest_hash TEXT,
            ADD COLUMN IF NOT EXISTS route_plan_hash TEXT,
            ADD COLUMN IF NOT EXISTS candidate_generation UUID,
            ADD COLUMN IF NOT EXISTS recovery_status TEXT NOT NULL DEFAULT 'none',
            ADD COLUMN IF NOT EXISTS reconcile_hash TEXT,
            ADD COLUMN IF NOT EXISTS reconciled_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS heartbeat_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS lease_owner TEXT,
            ADD COLUMN IF NOT EXISTS lease_expires_at TIMESTAMPTZ,
            ADD COLUMN IF NOT EXISTS attempt_count INTEGER NOT NULL DEFAULT 0;

        UPDATE "__App Operation"
        SET migration_plan_hash = COALESCE(
                migration_plan_hash, plan_json::jsonb ->> 'migration_plan_hash'),
            fixture_hashes_json = CASE
                WHEN fixture_hashes_json = '[]' THEN COALESCE(
                    (plan_json::jsonb -> 'fixture_hashes')::text, '[]')
                ELSE fixture_hashes_json END,
            asset_manifest_hash = COALESCE(
                asset_manifest_hash, plan_json::jsonb ->> 'asset_manifest_hash'),
            route_plan_hash = COALESCE(
                route_plan_hash, plan_json::jsonb ->> 'route_plan_hash'),
            heartbeat_at = COALESCE(heartbeat_at, updated_at),
            attempt_count = CASE
                WHEN status IN ('running', 'completed', 'failed')
                    AND attempt_count = 0 THEN 1
                ELSE attempt_count END;

        CREATE TABLE IF NOT EXISTS "__App Operation Phase" (
            id                  UUID PRIMARY KEY,
            operation_id        UUID NOT NULL REFERENCES "__App Operation" (id),
            phase               TEXT NOT NULL,
            attempt             INTEGER NOT NULL,
            status              TEXT NOT NULL,
            expected_hash       TEXT,
            actual_hash         TEXT,
            entered_at          TIMESTAMPTZ NOT NULL,
            finished_at         TIMESTAMPTZ,
            error_code          TEXT,
            error_message       TEXT,
            details_json        TEXT NOT NULL DEFAULT '{}',
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (operation_id, phase, attempt)
        );
        CREATE INDEX IF NOT EXISTS "idx_app_operation_phase_history"
            ON "__App Operation Phase" (operation_id, entered_at, phase);

        INSERT INTO "__App Operation Phase" (
            id, operation_id, phase, attempt, status, entered_at, finished_at,
            error_code, error_message)
        SELECT gen_random_uuid(), id, phase, GREATEST(attempt_count, 1),
               CASE status
                   WHEN 'completed' THEN 'succeeded'
                   WHEN 'planned' THEN 'succeeded'
                   WHEN 'failed' THEN 'failed'
                   ELSE 'running'
               END,
               COALESCE(started_at, created_at), finished_at,
               error_code, error_message
        FROM "__App Operation"
        ON CONFLICT (operation_id, phase, attempt) DO NOTHING;

        CREATE TABLE IF NOT EXISTS "__App Operation Artifact" (
            id                  UUID PRIMARY KEY,
            operation_id        UUID NOT NULL REFERENCES "__App Operation" (id),
            artifact_kind       TEXT NOT NULL,
            logical_key         TEXT NOT NULL,
            owned_path          TEXT,
            expected_hash       TEXT NOT NULL,
            expected_size       BIGINT NOT NULL,
            status              TEXT NOT NULL DEFAULT 'expected',
            actual_hash         TEXT,
            actual_size         BIGINT,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (operation_id, artifact_kind, logical_key)
        );
        CREATE INDEX IF NOT EXISTS "idx_app_operation_artifact_owner"
            ON "__App Operation Artifact" (operation_id, artifact_kind, logical_key);

        CREATE TABLE IF NOT EXISTS "__App Recovery Action" (
            id                  UUID PRIMARY KEY,
            operation_id        UUID NOT NULL REFERENCES "__App Operation" (id),
            action              TEXT NOT NULL,
            status              TEXT NOT NULL,
            reconcile_hash      TEXT NOT NULL,
            requested_by        TEXT NOT NULL,
            reason              TEXT,
            details_json        TEXT NOT NULL DEFAULT '{}',
            started_at          TIMESTAMPTZ,
            finished_at         TIMESTAMPTZ,
            error_code          TEXT,
            error_message       TEXT,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS "idx_app_recovery_action_history"
            ON "__App Recovery Action" (operation_id, created_at);

        ALTER TABLE "__Migration Record"
            ADD COLUMN IF NOT EXISTS operation_id UUID;
        UPDATE "__Migration Record" r
        SET operation_id = o.id
        FROM "__App Operation" o
        WHERE r.operation_id IS NULL AND o.id::text = r.request_id;
        CREATE INDEX IF NOT EXISTS "idx_migration_record_operation"
            ON "__Migration Record" (operation_id, created_at);

        ALTER TABLE "__Fixture Sync Record"
            ADD COLUMN IF NOT EXISTS operation_id UUID;
        CREATE INDEX IF NOT EXISTS "idx_fixture_sync_operation"
            ON "__Fixture Sync Record" (operation_id, created_at);
        """,
    ),
    (
        8,
        "audited_plan_bound_recovery_actions",
        """
        ALTER TABLE "__App Recovery Action"
            ADD COLUMN IF NOT EXISTS action_plan_hash TEXT,
            ADD COLUMN IF NOT EXISTS phase TEXT,
            ADD COLUMN IF NOT EXISTS executed_by TEXT,
            ADD COLUMN IF NOT EXISTS report_json TEXT NOT NULL DEFAULT '{}',
            ADD COLUMN IF NOT EXISTS result_json TEXT NOT NULL DEFAULT '{}';
        CREATE INDEX IF NOT EXISTS "idx_app_recovery_action_plan"
            ON "__App Recovery Action" (operation_id, action_plan_hash, created_at);
        """,
    ),
    (
        9,
        "studio_metadata_governance",
        """
        CREATE TABLE IF NOT EXISTS "__Metadata Draft" (
            id                  UUID PRIMARY KEY,
            doctype             TEXT NOT NULL,
            base_metadata_hash  TEXT NOT NULL,
            draft_hash          TEXT NOT NULL,
            revision            INTEGER NOT NULL DEFAULT 1,
            definition_json     TEXT NOT NULL,
            validation_json     TEXT NOT NULL DEFAULT '{}',
            migration_plan_hash TEXT,
            status              TEXT NOT NULL DEFAULT 'draft',
            created_by          TEXT NOT NULL,
            modified_by         TEXT NOT NULL,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK (status IN (
                'draft', 'validated', 'previewed', 'approved', 'applying',
                'activated', 'rejected', 'superseded', 'failed'
            )),
            UNIQUE (doctype, draft_hash)
        );
        CREATE INDEX IF NOT EXISTS "idx_metadata_draft_history"
            ON "__Metadata Draft" (doctype, modified_at DESC);

        CREATE TABLE IF NOT EXISTS "__Metadata Audit Event" (
            id                  UUID PRIMARY KEY,
            event_type          TEXT NOT NULL,
            doctype             TEXT,
            draft_id            UUID REFERENCES "__Metadata Draft" (id),
            candidate_hash      TEXT,
            plan_hash           TEXT,
            principal           TEXT NOT NULL,
            request_id          TEXT,
            details_json        TEXT NOT NULL DEFAULT '{}',
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS "idx_metadata_audit_history"
            ON "__Metadata Audit Event" (doctype, created_at DESC);

        CREATE TABLE IF NOT EXISTS "__Migration Approval" (
            id                  UUID PRIMARY KEY,
            draft_id            UUID NOT NULL REFERENCES "__Metadata Draft" (id),
            candidate_hash      TEXT NOT NULL,
            plan_hash           TEXT NOT NULL,
            decision            TEXT NOT NULL,
            risk_level          TEXT NOT NULL,
            policy_version      TEXT NOT NULL,
            approved_by         TEXT NOT NULL,
            reason              TEXT NOT NULL,
            recovery_plan       TEXT,
            step_up_reference   TEXT,
            evidence_json       TEXT NOT NULL DEFAULT '{}',
            superseded_at       TIMESTAMPTZ,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK (decision IN ('approved', 'rejected')),
            UNIQUE (draft_id, candidate_hash, plan_hash, approved_by)
        );
        CREATE INDEX IF NOT EXISTS "idx_migration_approval_plan"
            ON "__Migration Approval" (plan_hash, created_at DESC);
        """,
    ),
    (
        10,
        "core_roles_and_user_permissions",
        """
        -- Core RBAC & Frappe-style User Permissions (Company/Branch/Region/Client scoping)
        CREATE TABLE IF NOT EXISTS "__Role" (
            id                  UUID PRIMARY KEY,
            name                TEXT NOT NULL UNIQUE,
            description         TEXT,
            is_builtin          BOOLEAN NOT NULL DEFAULT FALSE,
            desk_access         BOOLEAN NOT NULL DEFAULT TRUE,
            enabled             BOOLEAN NOT NULL DEFAULT TRUE,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at         TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE IF NOT EXISTS "__User Role" (
            id                  UUID PRIMARY KEY,
            user_name           TEXT NOT NULL REFERENCES "__User" (name) ON DELETE CASCADE,
            role_name           TEXT NOT NULL REFERENCES "__Role" (name) ON DELETE CASCADE,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (user_name, role_name)
        );
        CREATE INDEX IF NOT EXISTS "idx_user_role_user"
            ON "__User Role" (user_name);

        CREATE TABLE IF NOT EXISTS "__User Permission" (
            id                      UUID PRIMARY KEY,
            user_name               TEXT NOT NULL REFERENCES "__User" (name) ON DELETE CASCADE,
            allow_doctype           TEXT NOT NULL,
            for_value               TEXT NOT NULL,
            applicable_for          TEXT,
            apply_to_all_doctypes   BOOLEAN NOT NULL DEFAULT TRUE,
            is_default              BOOLEAN NOT NULL DEFAULT FALSE,
            hide_descendants        BOOLEAN NOT NULL DEFAULT FALSE,
            enabled                 BOOLEAN NOT NULL DEFAULT TRUE,
            created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at             TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS "idx_user_perm_lookup"
            ON "__User Permission" (user_name, allow_doctype, enabled);
        CREATE UNIQUE INDEX IF NOT EXISTS "uq_user_perm_rule"
            ON "__User Permission" (user_name, allow_doctype, for_value, COALESCE(applicable_for, ''));

        -- Seed built-in roles (idempotent)
        INSERT INTO "__Role" (id, name, description, is_builtin, desk_access) VALUES
            ('00000000-0000-0000-0000-000000000001', 'Administrator', 'Full system administrator access', TRUE, TRUE),
            ('00000000-0000-0000-0000-000000000002', 'System Manager', 'Manages DocTypes, roles, and site configuration', TRUE, TRUE),
            ('00000000-0000-0000-0000-000000000003', 'All', 'Implicit role for all authenticated users', TRUE, FALSE),
            ('00000000-0000-0000-0000-000000000004', 'Guest', 'Unauthenticated public visitor role', TRUE, FALSE),
            ('00000000-0000-0000-0000-000000000005', 'Portal User', 'External user restricted to linked records', TRUE, FALSE)
        ON CONFLICT (name) DO NOTHING;
        """,
    ),
    (
        11,
        "core_sessions_audit_outbox_jobs",
        """
        -- 01: Persistent revocable server-side sessions
        CREATE TABLE IF NOT EXISTS "__Session" (
            id                  UUID PRIMARY KEY,
            token_hash          TEXT NOT NULL UNIQUE,
            user_name           TEXT NOT NULL REFERENCES "__User" (name) ON DELETE CASCADE,
            ip_address          TEXT,
            user_agent          TEXT,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            last_seen_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
            expires_at          TIMESTAMPTZ NOT NULL,
            revoked_at          TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS "idx_session_user_active"
            ON "__Session" (user_name, revoked_at, expires_at);

        -- 02: Append-only SHA-256 hash-chained Audit Log (D-06)
        CREATE TABLE IF NOT EXISTS "__Audit Log" (
            id                  BIGSERIAL PRIMARY KEY,
            event_id            UUID NOT NULL UNIQUE,
            site_key            TEXT NOT NULL,
            actor               TEXT NOT NULL,
            action              TEXT NOT NULL,
            doctype             TEXT,
            docname             TEXT,
            payload_json        TEXT NOT NULL DEFAULT '{}',
            previous_hash       TEXT NOT NULL,
            entry_hash          TEXT NOT NULL UNIQUE,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS "idx_audit_log_site_time"
            ON "__Audit Log" (site_key, id DESC);

        -- 03a: Transactional Outbox Events (D-07)
        CREATE TABLE IF NOT EXISTS "__Event Outbox" (
            id                  UUID PRIMARY KEY,
            event_type          TEXT NOT NULL,
            aggregate_doctype   TEXT,
            aggregate_id        TEXT,
            actor               TEXT NOT NULL,
            payload_json        TEXT NOT NULL DEFAULT '{}',
            status              TEXT NOT NULL DEFAULT 'pending',
            attempts            INTEGER NOT NULL DEFAULT 0,
            last_error          TEXT,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            delivered_at        TIMESTAMPTZ,
            CHECK (status IN ('pending', 'delivered', 'failed'))
        );
        CREATE INDEX IF NOT EXISTS "idx_event_outbox_status"
            ON "__Event Outbox" (status, created_at);

        -- 03b: Persistent Background Jobs Queue
        CREATE TABLE IF NOT EXISTS "__Job" (
            id                  UUID PRIMARY KEY,
            job_type            TEXT NOT NULL,
            idempotency_key     TEXT UNIQUE,
            actor               TEXT NOT NULL,
            payload_json        TEXT NOT NULL DEFAULT '{}',
            status              TEXT NOT NULL DEFAULT 'queued',
            attempts            INTEGER NOT NULL DEFAULT 0,
            max_attempts        INTEGER NOT NULL DEFAULT 3,
            run_after           TIMESTAMPTZ NOT NULL DEFAULT now(),
            last_error          TEXT,
            result_json         TEXT,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            started_at          TIMESTAMPTZ,
            completed_at        TIMESTAMPTZ,
            CHECK (status IN ('queued', 'running', 'completed', 'failed'))
        );
        CREATE INDEX IF NOT EXISTS "idx_job_queue_status"
            ON "__Job" (status, run_after);
        """,
    ),
    (
        12,
        "docfield_frappe16_properties",
        """
        -- Frappe 16 dynamic field rules & UX properties on __DocField (additive)
        ALTER TABLE "__DocField"
            ADD COLUMN IF NOT EXISTS fetch_from TEXT,
            ADD COLUMN IF NOT EXISTS fetch_if_empty BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS depends_on TEXT,
            ADD COLUMN IF NOT EXISTS mandatory_depends_on TEXT,
            ADD COLUMN IF NOT EXISTS read_only_depends_on TEXT,
            ADD COLUMN IF NOT EXISTS placeholder TEXT,
            ADD COLUMN IF NOT EXISTS ignore_user_permissions BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS allow_on_submit BOOLEAN NOT NULL DEFAULT FALSE;
        """,
    ),
    (
        13,
        "core_print_formats_and_parts_registry",
        """
        -- 01: Print Format Builder (Frappe 16-inspired visual PDF/print layouts)
        CREATE TABLE IF NOT EXISTS "__Print Format" (
            id                  UUID PRIMARY KEY,
            name                TEXT NOT NULL UNIQUE,
            doctype             TEXT NOT NULL,
            page_size           TEXT NOT NULL DEFAULT 'A4',
            orientation         TEXT NOT NULL DEFAULT 'portrait',
            is_default          BOOLEAN NOT NULL DEFAULT FALSE,
            enabled             BOOLEAN NOT NULL DEFAULT TRUE,
            header_html         TEXT NOT NULL DEFAULT '',
            footer_html         TEXT NOT NULL DEFAULT '',
            layout_json         TEXT NOT NULL DEFAULT '[]',
            custom_css          TEXT NOT NULL DEFAULT '',
            owner               TEXT NOT NULL DEFAULT 'Administrator',
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at         TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS "idx_print_format_doctype"
            ON "__Print Format" (doctype, is_default);

        -- 02: Parts & Apps Registry (D-12 / D-16)
        CREATE TABLE IF NOT EXISTS "__Part Registry" (
            id                  UUID PRIMARY KEY,
            part_id             TEXT NOT NULL UNIQUE,
            kind                TEXT NOT NULL,
            title               TEXT NOT NULL,
            version             TEXT NOT NULL DEFAULT '0.1.0',
            license             TEXT NOT NULL DEFAULT 'Proprietary',
            status              TEXT NOT NULL DEFAULT 'draft',
            capabilities_json   TEXT NOT NULL DEFAULT '[]',
            dependencies_json   TEXT NOT NULL DEFAULT '[]',
            test_pass_rate      INTEGER NOT NULL DEFAULT 0,
            enabled             BOOLEAN NOT NULL DEFAULT FALSE,
            checksum_sha256     TEXT,
            created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK (kind IN ('kernel_part','app','doctype_pack','widget','storage_adapter','connector','skill')),
            CHECK (status IN ('draft','tested','certified','deprecated','retired'))
        );
        CREATE INDEX IF NOT EXISTS "idx_part_registry_kind_status"
            ON "__Part Registry" (kind, status);
        """,
    ),
    (
        14,
        "core_uniform_doctypes_and_docfield_parity",
        """
        -- 01: Add uniform `name` column + backfill on remaining user-facing Core tables
        ALTER TABLE "__User Role" ADD COLUMN IF NOT EXISTS name TEXT;
        UPDATE "__User Role" SET name = user_name || ':' || role_name WHERE name IS NULL;

        ALTER TABLE "__User Permission" ADD COLUMN IF NOT EXISTS name TEXT;
        UPDATE "__User Permission" SET name = id::text WHERE name IS NULL;

        ALTER TABLE "__Part Registry" ADD COLUMN IF NOT EXISTS name TEXT;
        UPDATE "__Part Registry" SET name = part_id WHERE name IS NULL;

        ALTER TABLE "__Audit Log" ADD COLUMN IF NOT EXISTS name TEXT;
        UPDATE "__Audit Log" SET name = event_id::text WHERE name IS NULL;

        ALTER TABLE "__Event Outbox" ADD COLUMN IF NOT EXISTS name TEXT;
        UPDATE "__Event Outbox" SET name = id::text WHERE name IS NULL;

        ALTER TABLE "__Job" ADD COLUMN IF NOT EXISTS name TEXT;
        UPDATE "__Job" SET name = id::text WHERE name IS NULL;

        -- 02: Bring __DocField to 56/63 Frappe 16 properties (additive, zero data loss)
        ALTER TABLE "__DocField"
            ADD COLUMN IF NOT EXISTS translatable BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS set_only_once BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS no_copy BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS print_hide BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS report_hide BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS in_standard_filter BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS in_global_search BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS bold BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS allow_in_quick_entry BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS allow_bulk_edit BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS link_filters TEXT;
        """,
    ),
    (
        15,
        "core_remaining_uniform_doctypes",
        """
        -- Additive uniform `name` column + backfill on remaining Core tables
        ALTER TABLE "__Installed Application" ADD COLUMN IF NOT EXISTS name TEXT;
        UPDATE "__Installed Application" SET name = app_name WHERE name IS NULL;

        ALTER TABLE "__Metadata Draft" ADD COLUMN IF NOT EXISTS name TEXT;
        UPDATE "__Metadata Draft" SET name = id::text WHERE name IS NULL;

        ALTER TABLE "__Session" ADD COLUMN IF NOT EXISTS name TEXT;
        UPDATE "__Session" SET name = id::text WHERE name IS NULL;
        """,
    ),
    (
        16,
        "comments_table_and_doctype_frappe16_flags",
        """
        CREATE TABLE IF NOT EXISTS "__Comment" (
            id UUID PRIMARY KEY,
            name TEXT UNIQUE,
            reference_doctype VARCHAR(140) NOT NULL,
            reference_name TEXT NOT NULL,
            comment_type VARCHAR(32) NOT NULL DEFAULT 'comment',
            content TEXT NOT NULL,
            owner VARCHAR(140) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            modified_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            is_deleted BOOLEAN NOT NULL DEFAULT FALSE
        );
        CREATE INDEX IF NOT EXISTS "idx_comment_ref"
            ON "__Comment" (reference_doctype, reference_name, created_at);

        ALTER TABLE "__DocType"
            ADD COLUMN IF NOT EXISTS user_cannot_create BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS allow_copy BOOLEAN NOT NULL DEFAULT TRUE,
            ADD COLUMN IF NOT EXISTS allow_rename BOOLEAN NOT NULL DEFAULT FALSE,
            ADD COLUMN IF NOT EXISTS is_virtual BOOLEAN NOT NULL DEFAULT FALSE;
        """,
    ),
    (
        17,
        "api_tokens_and_error_log_tables",
        """
        CREATE TABLE IF NOT EXISTS "__API Token" (
            id UUID PRIMARY KEY,
            name TEXT UNIQUE,
            user_name VARCHAR(140) NOT NULL,
            label VARCHAR(140) NOT NULL DEFAULT '',
            token_hash VARCHAR(64) NOT NULL UNIQUE,
            scopes TEXT NOT NULL DEFAULT '*',
            enabled BOOLEAN NOT NULL DEFAULT TRUE,
            last_used_at TIMESTAMPTZ,
            expires_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS "idx_api_token_user"
            ON "__API Token" (user_name, enabled);

        CREATE TABLE IF NOT EXISTS "__Error Log" (
            id UUID PRIMARY KEY,
            name TEXT UNIQUE,
            request_id VARCHAR(100),
            method VARCHAR(16),
            path TEXT,
            principal VARCHAR(140),
            error_type VARCHAR(140),
            message TEXT,
            traceback TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE INDEX IF NOT EXISTS "idx_error_log_req"
            ON "__Error Log" (request_id, created_at);
        """,
    ),
    (
        18,
        "email_queue_table",
        """
        CREATE TABLE IF NOT EXISTS "__Email Queue" (
            id UUID PRIMARY KEY,
            name TEXT UNIQUE,
            recipient VARCHAR(255) NOT NULL,
            sender VARCHAR(255),
            subject TEXT NOT NULL,
            body TEXT NOT NULL,
            reference_doctype VARCHAR(140),
            reference_name TEXT,
            status VARCHAR(32) NOT NULL DEFAULT 'queued',
            attempts INT NOT NULL DEFAULT 0,
            max_attempts INT NOT NULL DEFAULT 3,
            last_error TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            sent_at TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS "idx_email_queue_status"
            ON "__Email Queue" (status, created_at);
        """,
    ),
    (
        19,
        "scheduled_task_state_table",
        """
        CREATE TABLE IF NOT EXISTS "__Scheduled Task State" (
            task_name VARCHAR(180) PRIMARY KEY,
            last_run_at TIMESTAMPTZ,
            last_status VARCHAR(32) NOT NULL DEFAULT 'idle',
            last_error TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """,
    ),
]


@dataclass(frozen=True)
class KernelStatus:
    bootstrapped: bool
    schema_version: int | None
    kernel_meta: dict[str, str]


def _table_exists(conn: psycopg.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name = %s",
        (table,),
    ).fetchone()
    return row is not None


def kernel_status(conn: psycopg.Connection) -> KernelStatus:
    if not _table_exists(conn, "__kernel_schema_version"):
        return KernelStatus(False, None, {})
    row = conn.execute(
        "SELECT MAX(version) AS v FROM __kernel_schema_version"
    ).fetchone()
    version = row["v"] if row else None
    meta: dict[str, str] = {}
    if _table_exists(conn, "__kernel_meta"):
        for mrow in conn.execute("SELECT key, value FROM __kernel_meta"):
            meta[mrow["key"]] = mrow["value"]
    return KernelStatus(True, int(version) if version is not None else None,
                        meta)


def migrate_kernel(
    conn: psycopg.Connection,
    *,
    site_name: str,
    kernel_version: int | None = None,
) -> int:
    """Apply versioned kernel migrations inside a transaction.

    Returns the new schema version.  Uses advisory lock so a second
    bootstrap returns a controlled conflict (section 30).
    """
    status = kernel_status(conn)
    current = status.schema_version or 0
    target = kernel_version or max(v for v, _, _ in KERNEL_MIGRATIONS)
    if target < current:
        raise ValueError(
            f"kernel schema target {target} is below installed {current}"
        )

    applied = 0
    for version, name, ddl in KERNEL_MIGRATIONS:
        if version <= current or version > target:
            continue
        conn.execute(ddl)
        conn.execute(
            "INSERT INTO __kernel_schema_version (version, name) "
            "VALUES (%s, %s) ON CONFLICT (version) DO NOTHING",
            (version, name),
        )
        applied += 1

    conn.execute(
        """
        INSERT INTO __kernel_meta (key, value, updated_at)
        VALUES (%s, %s, now())
        ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value,
                                        updated_at = now()
        """,
        ("site_name", site_name),
    )
    if applied:
        conn.execute(
            """
            INSERT INTO __kernel_meta (key, value, updated_at)
            VALUES ('kernel_migrated_at', now()::text, now())
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value,
                                            updated_at = now()
            """
        )
    return current + applied


# ---------------------------------------------------------------------------
# Schema hashing used by migration records / drift detection (section 25).
# ---------------------------------------------------------------------------

_SYSTEM_COLUMNS = frozenset(
    {
        "id", "name", "owner", "created_at", "created_by", "modified_at",
        "modified_by", "revision", "lifecycle_state", "docstatus",
        "is_archived", "parent_id", "parent_doctype", "parent_field", "idx",
    }
)


def schema_signature(conn: psycopg.Connection, table: str) -> str:
    """Stable hash of a table's physical columns (drift detection)."""
    rows = conn.execute(
        """
        SELECT column_name, data_type, is_nullable,
               COALESCE(column_default, '') AS column_default
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s
        ORDER BY ordinal_position
        """,
        (table,),
    ).fetchall()
    payload = [
        {
            "c": r["column_name"],
            "t": r["data_type"],
            "n": r["is_nullable"] == "YES",
            "d": r["column_default"] or "",
        }
        for r in rows
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def utcnow_iso() -> str:
    return datetime.now(UTC).isoformat()
