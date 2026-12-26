# Galaxy Framework — Canonical Project Structure V4.1

**Target:** `E:\Projects\galaxy\Galaxy V1`  
**Purpose:** Define the final active documentation layout while preserving the current runtime source, tests and sites.

## Authority model

```text
docs/master/      = canonical target architecture
docs/reference/   = research/reference only
docs/audit/       = audit evidence only
docs/archive/     = superseded/history only
docs/incidents/   = solved issue and regression knowledge
project-state/    = verified implementation truth
galaxy/           = runtime source code
tests/            = executable evidence
```

## Recommended complete repository layout

```text
Galaxy V1/
|
|-- .commandcode/
|   \-- taste/
|       |-- debugging/
|       |   \-- taste.md
|       \-- taste.md
|
|-- galaxy/
|   |-- app_runtime/
|   |-- assets/
|   |-- bootstrap/
|   |-- commands/
|   |-- core/
|   |-- database/
|   |-- db/
|   |   \-- dialects/
|   |-- document/
|   |-- fixtures/
|   |-- migration/
|   |-- model/
|   |-- static/
|   |   \-- src/
|   |-- web/
|   |   \-- templates/
|   |       |-- console/
|   |       \-- desk/
|   |-- website/
|   |-- __init__.py
|   |-- cli.py
|   \-- config.py
|
|-- docs/
|   |-- README.md
|   |
|   |-- master/
|   |   |-- 00-MASTER-SPEC.md
|   |   |-- 01-PRODUCT-SCOPE-PRINCIPLES.md
|   |   |-- 02-ARCHITECTURE-RUNTIME-SURFACES.md
|   |   |-- 03-BOOTSTRAP-SITES-APPS-CAPABILITIES.md
|   |   |-- 04-METADATA-DOCTYPE-FIELD-ENGINE.md
|   |   |-- 05-COMPILER-CUSTOMIZATION-FIXTURES-SETTINGS.md
|   |   |-- 06-DATABASE-QUERY-TENANCY.md
|   |   |-- 07-MIGRATIONS-APP-LIFECYCLE-RECOVERY.md
|   |   |-- 08-DOCUMENT-RUNTIME-WORKFLOW.md
|   |   |-- 09-IDENTITY-AUTH-SECURITY-SECRETS.md
|   |   |-- 10-PERMISSIONS-POLICY-AUDIT-RATE-LIMITS.md
|   |   |-- 11-API-INTEGRATIONS-SDK-CODEGEN.md
|   |   |-- 12-UI-DESK-STUDIO-PORTAL-WEBSITE-THEMES.md
|   |   |-- 13-FILES-SEARCH-JOBS-EVENTS-REALTIME.md
|   |   |-- 14-REPORTS-PRINT-IMPORT-NOTIFICATIONS.md
|   |   |-- 15-AUTOMATION-BOTS-AI.md
|   |   |-- 16-MARKETPLACE-COMMERCE-PAYMENTS-BILLING.md
|   |   |-- 17-MOBILE-OFFLINE-I18N-COMPLIANCE-CMS.md
|   |   |-- 18-CLOUD-DEPLOYMENT-NETWORK-SYNC-DR.md
|   |   |-- 19-PERFORMANCE-CACHING-GO-FUTURE.md
|   |   |-- 20-TESTING-RELEASE-GOVERNANCE.md
|   |   |-- 21-BUILD-ORDER-ROADMAP.md
|   |   |-- 22-DECISION-REGISTER.md
|   |   |-- 23-GLOSSARY.md
|   |   |-- 24-AGENT-IMPLEMENTATION-RULES.md
|   |   \-- 25-SOURCE-CROSSWALK.md
|   |
|   |-- reference/
|   |   |-- 00-FRAMEWORK-LESSONS.md
|   |   \-- 01-FRAPPE-V16-DOCTYPE-REFERENCE.md
|   |
|   |-- audit/
|   |   \-- README.md
|   |
|   |-- archive/
|   |   \-- README.md
|   |
|   \-- incidents/
|       \-- README.md
|
|-- project-state/
|   |-- 00-README.md
|   |-- 01-CURRENT-STATE.md
|   |-- 02-SERVICE-MAP.md
|   |-- 03-CAPABILITIES.md
|   |-- 04-KNOWN-GAPS.md
|   |-- 05-VERIFICATION-BASELINE.md
|   |-- 06-NEXT-ACTIONS.md
|   |-- 07-TASK-BACKLOG.md
|   \-- 08-CHANGELOG.md
|
|-- sites/
|   \-- <site-name>/
|       |-- site_config.json
|       |-- .galaxy_secret
|       \-- runtime pid/state files as applicable
|
|-- tests/
|   |-- conftest.py
|   |-- test_bootstrap.py
|   |-- test_cli.py
|   |-- test_compiler.py
|   |-- test_conditions.py
|   |-- test_config.py
|   |-- test_db_*.py
|   |-- test_document_service_live.py
|   |-- test_field_type_registry.py
|   |-- test_fixtures_*.py
|   |-- test_loader.py
|   |-- test_meta_service_persistence.py
|   |-- test_migration_*.py
|   |-- test_resource_api_live.py
|   |-- test_web.py
|   \-- other conformance/regression tests
|
|-- .gitignore
|-- package.json
|-- package-lock.json
|-- pyproject.toml
|-- README.md
|-- SOLVED_ISSUES.md
|-- PROJECT-STRUCTURE.md          # optional root copy of this file
\-- other development helper scripts
```

## Files intentionally removed from the active architecture path

The following old structures should not remain active after V4.1 replacement:

```text
docs/archive/foundation-history/*        # keep only in historical backup/Git if desired
docs/archive/master-pack-v1/*            # historical only
galaxy-complete-new-world-master-pack-v2/ # old competing master
docs/master old 00-95 corpus              # replaced by compact V4.1 master
standalone old docs/document-service.md   # reconcile/archive, not active authority
```

If you want historical copies, keep them outside the active architecture search path, for example:

```text
history/docs-pre-v4.1-2026-08-10/
```

or rely on Git history.

## DocType UI projection rule in the structure

This rule is defined normatively in:

```text
docs/master/00-MASTER-SPEC.md
docs/master/04-METADATA-DOCTYPE-FIELD-ENGINE.md
docs/master/08-DOCUMENT-RUNTIME-WORKFLOW.md
docs/master/12-UI-DESK-STUDIO-PORTAL-WEBSITE-THEMES.md
docs/master/22-DECISION-REGISTER.md
docs/master/24-AGENT-IMPLEMENTATION-RULES.md
```

Contract:

```text
Normal document / Desk Form
    -> only selected effective view/layout fields
    -> FieldRule + permissions applied
    -> no builder-only metadata properties

Studio / DocType Editor / Builder
    -> complete DocType + DocField metadata property model
    -> system/meta properties available for inspection
    -> protected/immutable/source-owned properties remain read-only
```

Both modes use `MetaService -> CompiledMetaBundle`; they are two projections of one metadata source, not two metadata systems.
