# Galaxy Framework: Technical Specification

Nov 13, 2026 · @Abdul

## 1. Purpose and current status

Galaxy is a metadata-driven, local-first, multi-tenant application engine. The kernel stores metadata (DocTypes and fields), compiles it into database schema, serves CRUD and workflow APIs, renders a server-side Desk for users and Studio for builders, and enforces permissions and audit on every write. Business apps, portals and platforms are apps built on the kernel.

Current state, 2026-11-13:

- Kernel V1 exists in core/ (Python 3.11 or newer, tested on 3.12, PostgreSQL). About 480 tests passed on 2026-11-09.
- A /health endpoint exists and has tests. It is not deployed.
- deploy/galaxy-core/ holds prepared server files. Nothing is applied on any server.
- Studio has a property inspector only. Missing: visual form layout designer, list and report designer, permission matrix editor, workflow designer.
- No installer exists. No Windows support exists.
- Not built: parts registry, sync, shared tenancy, app install runtime, full permission model.

Owner decisions, 2026-11-13: kernel language is Python. Go is an optional helper for tools and services, not the kernel. Mobile target is Flutter (D-19). Scope is every application shape except operating systems, compilers, device firmware and games. Targets are Linux and Windows, installed by an installer. PostgreSQL is the first database.

## 2. Glossary

- Site: one isolated unit with its own database (isolated mode), installed apps, users, roles, permissions and settings.
- Tenancy mode: isolated (one database per site, implemented in V1) or shared (one database, tenant\_id on every tenant row, PostgreSQL row-level security; not implemented).
- DocType: metadata definition of a record type: fields, permissions, workflow, list and form layout, hooks.
- Record: one instance of a DocType, stored in its generated table.
- App: an installable package for a site with a manifest, DocTypes, permissions, migrations and UI assets (section 8.3).
- Part: any registered, versioned, tested unit: kernel part, app, widget, adapter, connector or skill (section 7).
- Installer: OS-specific package that provisions the machine, database, service and first site (section 3).
- Portal user: external user (customer, vendor, contractor) with record-scoped access on the same site (section 5).
- Control plane: component that creates sites and installs apps across sites (phase 2).

## 3. Installer, platforms and database selection

The product ships as an installer for Linux and for Windows. Linux is not the only target.

Targets:

- Linux server, Ubuntu 22.04 and 24.04 first. Service managed by systemd. Reverse proxy by nginx with TLS from certbot.
- Windows 10, 11 and Windows Server. Service registered with the Windows Service Control Manager through a service wrapper (NSSM or a native service host). Default local listener on 127.0.0.1:8080. Reverse proxy optional.
- macOS: developer and local use, later.

Installer steps, in order:

1. Find or bundle Python 3.11 or newer. On Windows, bundle the runtime so the user does not install Python.
2. Create an isolated virtual environment and install the pinned kernel package.
3. Ask for the database backend (below) and show its limits.
4. Provision the database: create the role and database and apply grants (CREATE and USAGE on schema public, default privileges). Print the exact SQL and run it only with superuser rights the user has approved.
5. Write configuration: site name, database connection, listen address and port, tenancy mode, data directory. Generate secrets during install. Store them in the OS keystore, or in a file readable only by the service account (Linux mode 0600; Windows ACL for SYSTEM and the administrators group). Never write secrets into the repository or logs.
6. Register and start the service.
7. Run the doctor command: database reachable, role can CREATE in schema, port free, /health returns ok. On failure print the cause and the next command.
8. Create the first site and first System Administrator, interactively or from a file.

Uninstall keeps data. Purge is a separate explicit command that asks for confirmation.

Database backends:

- PostgreSQL 14 or newer, 16 tested. First and default. The installer connects to an existing server, or installs PostgreSQL only after the owner approves that step (EnterpriseDB silent installer on Windows, distribution packages on Linux).
- MySQL or MariaDB: only after the storage conformance suite passes (D-03).
- SQLite: local offline mode with sync, phase 3. Not a server backend.
- The backend is recorded in site configuration. Changing it later is a migration project, not a setting.

## 4. Tenancy modes

The mode is chosen at install time for the deployment and recorded per site. Both modes must be supported by the design; only the first is implemented.

Isolated mode (database per site; D-01 default; implemented in V1):

- One PostgreSQL database per site. Users, roles, records, audit chain and settings live in that database.
- Strongest separation. Backup, restore and migration are per site.
- Cost: one database and one connection pool per site.

Shared mode (one database for many tenants; not implemented):

- One database. Every tenant table has a tenant\_id column, NOT NULL, indexed.
- PostgreSQL row-level security policies filter rows by a tenant setting that the application sets on each connection. PermissionService also checks tenant\_id. Both layers must agree.
- Required test: a cross-tenant read through the API and through direct SQL under the application role must fail.
- Intended for large numbers of small sites, for example a WordPress-like network of hundreds of sites.
- Needs a tenant-aware MetaService. A schema change is one migration that applies to all tenants.

Mixed deployments, with some sites isolated and some shared, are a later phase. Do not write code that makes the two modes impossible to combine later.

Portal users and staff users are not a tenancy concept. They are user types inside one site (section 5).

## 5. Users, roles and the full permission model

Authorization is implemented only in PermissionService (section 6). The UI, the API and background jobs all call that same service.

### 5.1 Identity

- Users belong to a site (D-13). A central account is optional and later.
- Login: email and password, hashed with Argon2id. Two-factor authentication and OIDC later.
- Password reset: signed, expiring, single-use token.
- Sessions: server-side, stored in the site database. Expire on idle timeout and on absolute lifetime. Logout deletes the session row.
- API tokens: bound to one site and one user. Carry a scope list that is a subset of the user's permissions. Expire, can be revoked, stored hashed.

### 5.2 User types

- System Administrator: installs apps and manages sites. Any bypass of record rules happens only through an audited break-glass action.
- Site Administrator: manages users, roles, DocTypes and permissions of one site.
- Staff: internal user with assigned roles.
- Portal user: external user (customer, vendor, contractor, tenant). Sees only records linked to their party (layer 6 below).
- Guest: unauthenticated. Sees only pages marked public.
- Service account: API or automation identity with no login screen.
- Digital agent: AI service account. Produces drafts only; a human approves each action (D-17).

### 5.3 Roles

- A role is a named set of permission rules. A user has zero or more roles.
- Built-in roles: Administrator, All (every logged-in user), Guest, Portal User. Built-in roles cannot be deleted in the UI.

### 5.4 Permission layers

Evaluated in this order for every request. Default decision is deny.

1. DocType level: read, create, write, delete, submit, cancel, amend, export, print, share, report, import.
2. Field level: read, write or hidden, per role and per field. Hidden fields are removed from API responses, not only from the UI.
3. Record level: a rule per role with a condition on the record, for example owner equals current user, or company is in the user's companies. Conditions use a safe expression language with no arbitrary code. Compile to SQL where possible.
4. Action level: visibility and execution of buttons, bulk actions and row actions, per role and per workflow state.
5. Workflow gating: a transition is allowed only if the role is allowed for it from the current state and the record passes its condition.
6. Portal scope: a portal user gets record access through a link field to their party (for example customer equals their customer), not through DocType grants alone.

Combination: a deny overrides any allow. Allows from several roles are unioned, then matching denies are removed. Administrator bypasses layers 1 to 5 but never bypasses the audit log.

### 5.5 Permission matrix

Stored as rows: site, role, DocType, layer, field or condition, effect, created\_by, created\_at, version. Studio shows a matrix (roles by DocTypes) with drill-down to field and record rules. Every change is versioned and audited. A removed permission applies on the user's next request.

### 5.6 Audit of decisions

Every allow for a sensitive action (export, share, delete, submit, permission change) and every denial is logged with user, role set, rule id, record id and time. Denials are logged at lower severity. Logging is not optional.

### 5.7 Required tests

- Generated matrix tests: for every DocType and role, the expected allow and deny set is computed from stored rules and compared with the API result.
- Negative tests: a user without a right gets 403 and the field does not appear in the payload.
- Portal tests: a portal user sees only linked records through list, form, search, export and reports.
- Cross-tenant tests in shared mode (section 4).
- No permission test may rely on the UI alone.

## 6. Kernel components and invariants

Components, all in the Python package under core/:

- MetaService: the only gateway to DocType and field metadata. Loads, validates and compiles metadata into a CompiledMetaBundle.
- MigrationService: the only component that issues DDL (create, alter, index, constraint). Produces a plan preview before any change. Dev mode may apply automatically; production requires explicit approval.
- DocumentService: the only writer for records. Validation, defaults, naming, hooks, versioning, audit entry.
- PermissionService: the only authorization decision point (section 5).
- Storage adapters: capability interfaces (section 8).
- Audit: append-only log with a hash chain per site (section 8).
- Workflow engine: states and transitions executed through DocumentService.
- Jobs and events: DB outbox table first, worker process in phase 2. No Celery and no Redis in the first stage.
- Web layer: Starlette routes, Jinja2 templates, vanilla JavaScript. Desk for users, Studio for builders. No React runtime.

Invariants. Tests must enforce each one:

1. Apps never run raw SQL. Only the storage adapter and MigrationService touch SQL.
2. Only MigrationService runs DDL.
3. Only DocumentService writes records.
4. Only PermissionService decides access. UI code never decides access.
5. No automatic DROP of tables or columns. Destructive changes need explicit approval and are shown as SQL first.
6. Metadata identifiers (table and column names) match a strict pattern and are quoted. All values are bound parameters.
7. Every write produces an audit entry in the same transaction.
8. Developer Mode and Server Scripts are off by default (AGENTS.md).

These invariants come from earlier project notes. Check them against PROJECT-MAP.md in the repository before implementing.

## 7. Parts registry (D-16)

Status: designed in this note only. Not built.

A parts registry records every versioned, tested unit the kernel can install or the factory can build with.

Part kinds: kernel\_part, app, doctype\_pack, widget, storage\_adapter, connector, skill. Agent identities use a separate registry (section 7.3).

Each record has:

- id: kind-prefixed slug, for example app.crm or adapter.postgres.
- version: semantic version MAJOR.MINOR.PATCH.
- dependencies: part id plus version range. The loader refuses unresolved, conflicting or cyclic dependencies.
- license: SPDX identifier. Copyleft code is never copied into the repository (clean-room rule, AGENTS.md).
- owner and maintainer.
- tests: test command, required pass rate, last result, date, environment.
- status: draft, tested, certified, deprecated, retired. Retired parts are kept, never deleted.
- artifact: SHA-256 of the package, optional signature.

Certification rule: a part is certified only when its required tests pass at 100 percent. The owner stated this for agent skills. It applies to all parts unless the owner changes it.

Operations: register (validate manifest, licence, acyclic dependencies), test (run declared tests and store the result), certify (status change only when the rule holds), install and uninstall (through the app install contract, section 8.3).

### 7.1 Storage

- Source of truth: one manifest per part in the repository, at parts/\<kind>/\<id>/manifest.toml, with its tests next to it.
- Runtime copy: table installed\_parts in each site database (version, status, hash).
- A central catalogue across sites is a later control-plane feature.

### 7.3 Relation to other registries

- Agent registry: identities, birth date, education, certifications, career level. Owned by the agent factory, not by the kernel.
- Skill registry: the skill is a part of kind skill. Agents reference skills by part id and version.
- Knowledge registry: verified facts about technologies. Separate store; it does not install anything.
- All registries share the same id format and the same status vocabulary.

## 8. Storage adapters, audit, and install contract

### 8.1 Storage adapters (D-02)

The kernel depends on capability interfaces, not on one database product. Capabilities: relational transactional (first: PostgreSQL), document (JSONB on PostgreSQL), time series (later), cache (later), search (later), file storage (local disk first, S3-compatible later), event stream (DB outbox first, D-07).

Rules:

- An adapter is used only after it passes the shared conformance suite for its capability: transactions, isolation, unique constraints, migrations, backup and restore, error mapping.
- Only the storage adapter and MigrationService contain SQL.
- MySQL or MariaDB starts only after its conformance suite passes (D-03).

### 8.2 Audit (D-06)

- Append-only audit table per site. The application role has INSERT and SELECT on it only, with no UPDATE or DELETE.
- Each entry stores previous\_hash and entry\_hash (SHA-256 over the canonical JSON of the entry plus previous\_hash). The chain is per site.
- A verification job walks the chain and reports the first broken link.
- Daily anchor: the chain head is published to an external anchor adapter (D-15, later).
- Chat audit stores metadata only. Message content is end-to-end encrypted (D-05, deferred).

### 8.3 App install contract (D-12)

An app is a package with a manifest: name, version, kernel version range, required parts, DocTypes, permissions, workflows, migrations, UI assets, hooks, declared capabilities, licence.

- Install: a System Administrator approves the declared capabilities. Migrations run through MigrationService after a plan preview.
- Enable and disable per site. Disabling hides the app; data stays.
- Uninstall keeps data. Purge is a separate explicit command.

### 8.4 Sync (phase 3)

- The site is the unit of sync.
- The server is authoritative. Each synced record carries version, updated\_at, device\_id.
- Conflict rules are defined per DocType. Accounting records are server-only and never merged on a device.
- The local store is SQLite. The sync protocol is not designed yet.

## 9. User interface: Desk and Studio

Desk (end users):

- List view: columns chosen and reordered by drag and drop, any number of columns, same behaviour for child tables. Checkbox selection, bulk actions with permission checks, row actions, status indicator.
- Form view: sections, columns and tabs from layout metadata. Link fields with search and preview. Child tables.
- Report view, dashboard, Kanban, calendar (later), pivot and spreadsheet-style views generated from the same DocType metadata by a view factory.
- Quick Create from any Link field.
- Rendering: Jinja2 on the server, vanilla JavaScript on the client, Tailwind for styling. Right-to-left layout for Urdu and Arabic.

Studio (builders):

- DocType builder: fields, options, required, unique, read-only, hidden, list-view flag, default, sort order. Field types for the MVP: Data, Text, Int, Float, Currency, Date, Datetime, Check, Select, Link, Table.
- Missing and required: form layout designer (drag and drop sections and columns), list and report designer, permission matrix editor (section 5.5), workflow and state designer, page and dashboard designer built from components.
- Each Studio change is a draft until it is previewed (migration plan) and activated. Source-owned DocTypes shipped by an app are read-only in Studio.

Mobile: Flutter (D-19), later. The mobile app calls the same REST API. It does not add server logic.

Spec file for the UI already in the repository: core/docs/master/12-UI-DESK-STUDIO-PORTAL-WEBSITE-THEMES.md.

## 10. Phases and exit tests

Each phase closes only when its exit test passes. Work outside the current phase needs owner approval.

| Phase | Goal | Exit test | State |
| --- | --- | --- | --- |
| 0. Foundation | Kernel V1 on PostgreSQL | About 480 tests pass; /health tested | Done (local) |
| 1. Core, Studio, installer | Build a DocType in Studio, create and list records, enforce roles and field rules; installer on Linux and Windows with PostgreSQL | Install on a clean Windows VM and a clean Ubuntu VM with one command; doctor passes; create DocType in Studio; create record; role without right gets 403; matrix tests pass | Current priority |
| 2. Control plane and isolation | Create sites from a control plane; isolated mode per site; storage conformance for PostgreSQL; audit hash chain | Two sites on one server with separate databases; cross-site access fails; verify job passes on untouched chain and fails on tampered row | Designed |
| 3. Apps and sync | App install contract; enable and disable; SQLite local store; server-authoritative sync | Install a sample app on a site, disable it, reinstall with data kept; offline edit syncs back without loss | Designed |
| 4. Industrial base | Hierarchies, units of measure, batch and serial traceability, versioned documents, change approval | Sample maintenance app passes a traceability test (batch in, batch out) | Idea |
| 5. AI assist and anchor | AI drafts only; audit anchor adapter | Every AI action has a human approval record; anchor verification passes | Idea |
| 6. Platforms | Commerce, marketplace, CMS and multi-site (shared mode), social later | One reference app per platform type; shared-mode cross-tenant tests pass | Designed for commerce and CMS |
| 7. Mobile | Flutter client on the REST API | Same test scenarios pass on Android and iOS | Approved target (D-19) |

Notes:

- Shared tenancy (section 4) is needed by phase 6 at the latest. Its design can start in phase 1.
- Video platforms need a separate infrastructure plan (transcoding workers, object storage, CDN). They are not part of phase 6.

## 11. Testing and quality gates

Existing suite: core/tests, run with PostgreSQL started locally. Python 3.11 or newer; 3.12 is the tested version. Declared dependencies in pyproject.toml are incomplete: pydantic, python-multipart and httpx are used by the code and the tests but not declared. Fix this first.

Required gates before a phase closes:

1. Full core/tests run passes on Python 3.11 and 3.12.
2. Storage conformance suite passes for every adapter in use (D-02).
3. Architecture rules pass: an import-linter configuration enforces the invariants in section 6 (for example, apps may not import MigrationService internals).
4. Permission matrix tests pass (section 5.7).
5. Installer test: install, doctor and uninstall run on a clean Windows VM and a clean Ubuntu VM. Run in a throwaway environment, never on the owner's servers.
6. Smoke test on a running instance: /health returns ok, one login, one record create and read.
7. Security review by a separate reviewer or agent that did not write the code. The reviewer reports; it does not change code.
8. Docs status updated: each feature is marked Designed, In V1, Prototype or Built in docs/README.md.

Certification of parts: 100 percent of the part's required tests (section 7).

Coverage of browser UI: Playwright tests, added when the Desk and Studio screens exist (phase 1).

## 12. Deployment and servers

Target: any Linux server with PostgreSQL and systemd (D-18), and Windows through the installer (section 3). No single-cloud dependency.

Server rules, from AGENTS.md. Each applies to every agent:

- Do not connect to any server, read SSH configuration or keys, install packages, change nginx or DNS, or start or stop services without the owner's explicit approval for that specific step. Approval for one step is not approval for the next.
- The agent sandbox usually cannot reach the servers. Ask the owner to run read-only commands and paste the output.
- Touch only Galaxy resources on a server: /opt/galaxy-core, services named galaxy-core-\*, the galaxy.galaxydigilabs.com nginx site, and the galaxy\_core database.
- Never touch /opt/platform-engine, Frappe or Bench, or other sites on the same machine.
- Never write passwords, keys, tokens or database secrets into any repository file. Never copy host addresses, ports or usernames into pushed files.

Prepared, not applied: deploy/galaxy-core/ (runbook README.md, systemd unit, nginx site with basic auth gate for testing, env example, health check script, deploy script that defaults to dry run).

Not yet verified: the galaxy site creation command, the secret handling flow, and the PostgreSQL installation on the server, which needs owner approval.

## 13. Open decisions (owner)

- [ ] D-14 scope, D-18 deploy target, D-15 blockchain adapter, D-16 parts registry, D-17 AI drafts only. Proposed; need approval.
- [ ] Record the kernel-language decision (Python kernel, Go as helper) in the decisions register. Register D-09 still reads Proposed.
- [ ] Record Windows installer as a requirement; register entry needed.
- [ ] Installer packaging: MSI or EXE on Windows; Python bundled or not.
- [ ] Default tenancy for new deployments: isolated (recommended for phase 1) or shared.
- [ ] Name of the parts registry, and whether it is separate from the Galaxy Registry for agent identities.
- [ ] Order of the first industrial app: maintenance (CMMS) or production (MES).
- [ ] Compliance targets for industrial apps (ISO standards, country rules).
- [ ] Whether a domain expert in manufacturing or maintenance reviews app designs.
- [ ] Whether the MySQL or MariaDB adapter is needed before phase 6.
- [ ] Whether a PostgreSQL installation on the production server is approved (section 12).

## 14. Instructions for the next agent

Read first, in this order. Every file is in the repository at E:/Projects/galaxy-framework unless stated.

1. AGENTS.md: working rules and server rules.
2. PROJECT-MAP.md: kernel invariants and module map (check section 6 against it).
3. docs/decisions/register.md: all decisions and their states.
4. docs/vision/direction-scope-and-resources.md: scope tiers, product classes, reference lists.
5. docs/reviews/2026-11-09-v1-baseline.md: V1 test state and builder gaps.
6. docs/concepts/\*.md: sites, tenancy, storage, audit, identity, app install contract.
7. core/docs/master/12-UI-DESK-STUDIO-PORTAL-WEBSITE-THEMES.md: UI spec.
8. deploy/galaxy-core/README.md: runbook, not applied.
9. Owner chats, read for intent only: Gogal Platform Vision (April 2026) for DocType and Desk requirements; Agent Creation Factory (August 2026) for agent identity; Galaxy Code Phase 16 registry sections.

Do, in this order:

1. Study the files above and compare with the phase table (section 10).
2. Propose the smallest change that closes the current phase exit test. Wait for owner approval.
3. Implement only approved scope, in core/. Run the test gates (section 11).
4. Update docs/ status labels and the decisions register when a decision changes.

Do not:

- Touch any server, or read SSH keys or configuration, without explicit approval for that step.
- Copy code from reference repositories (references/, archive/). Write a pattern card instead.
- Add React or Node as a runtime requirement of the kernel.
- Put secrets, host addresses or tokens in any repository file.
- Change a decision in section 13 without the owner.
- Add chat, social, mobile or video work before phase 1 is closed.
- Make changes to the Frappe or Bench installations or to platform-engine.

When unsure, write the question in the doc and stop.
