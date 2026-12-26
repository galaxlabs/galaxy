# Master Decision Register

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  

## DEC-001

Python is the initial framework core.

## DEC-002

Metadata is the source of truth.

## DEC-003

SQLAlchemy Core is infrastructure, not schema authority.

## DEC-004

PostgreSQL is the reference/live-conformance database.

## DEC-005

MariaDB/MySQL is the second SQL dialect target and is not production-supported until live conformance passes.

## DEC-006

One site = one database is the default isolation model.

## DEC-007

Shared-tenant mode is explicit and framework-enforced.

## DEC-008

There is one MetaService/Metadata Compiler path.

## DEC-009

MigrationService alone owns DDL.

## DEC-010

Developer Mode defaults OFF, including local.

## DEC-011

Server Scripts default OFF independently.

## DEC-012

User passwords are one-way hashed and never viewable.

## DEC-013

Retrievable integration credentials use Managed Secret.

## DEC-014

Core Desk is HTML-first and progressively enhanced.

## DEC-015

React/Vue/other SPA frameworks are optional/generated clients, not Core runtime requirements.

## DEC-016

Standard app metadata is immutable to normal site runtime.

## DEC-017

Site customizations are overlays.

## DEC-018

Platform/Bench administration and Site administration are distinct permission domains.

## DEC-019

Business domains stay outside the kernel.

## DEC-020

Automation, bots and AI cannot bypass framework services.

## DEC-021

Go is a later measured performance/conformance option.

## DEC-022

`public/` means public static assets; `www/` means website pages/routes.

## DEC-023

All major query paths enforce permission and tenant scope server-side.

## DEC-024

Apps declare database capability and tenancy compatibility.

## DEC-025

Framework state is inspectable through doctor/meta/migration tooling.

## DEC-026

`galaxy start` supports zero-database Bootstrap Mode when no site exists.

## DEC-027

Bootstrap UI is separate from Desk/Studio and does not require site metadata tables.

## DEC-028

Managed multi-site servers use a Platform Site Registry.

## DEC-029

Managed multi-site defaults to database-per-site with a restricted runtime DB identity.

## DEC-030

Site key, domain/hostname and database name are separate identities.

## DEC-031

Galaxy generates site runtime DB credentials by default.

## DEC-032

Reverse proxy and TLS are provider-based infrastructure capabilities.

## DEC-033

Traefik is recommended for dynamic multi-site; Nginx remains supported.

## DEC-034

Galaxy orchestrates TLS/ACME providers; it does not implement TLS/ACME itself.

## DEC-035

Galaxy installs through normal Python packaging and exposes one `galaxy` CLI.

## DEC-036

A Galaxy app is normally a standard Python package plus `app.json`.

## DEC-037

Supported app sources may include Registry, PyPI, Git, local and private sources.

## DEC-038

Galaxy Registry is catalog/compatibility/security, not a replacement package manager.

## DEC-039

Node is not a Galaxy Core requirement.

## DEC-040

Apps distinguish Python runtime, Node build and Node runtime requirements.

## DEC-041

Python dependencies live in `pyproject.toml`; JS/TS dependencies in `package.json`; Galaxy requirements in `app.json`.

## DEC-042

Optional technologies resolve through a Capability Registry/provider system.

## DEC-043

Application Profiles recommend capabilities but do not force unnecessary dependencies.

## DEC-044

Post-site first run offers Install Apps, Create an App or Start with Core.

## DEC-045

Web Installer, CLI, Desk/Studio administration and cloud provisioning share service implementations.

## DEC-046

DocType is aggregate root for fields, permissions, actions, links, states, views, indexes and constraints.

## DEC-047

Metadata Compiler alone owns the immutable form layout tree.

## DEC-048

Multi Select, Dynamic Link, Table and Table MultiSelect have distinct contracts.

## DEC-049

All document/resource writes pass through aggregate DocumentService transactions.

## DEC-050

FieldDependency evolves into a constrained FieldRule engine; untrusted metadata cannot execute arbitrary Python/JavaScript.

## DEC-051

Core UI uses Galaxy-owned reusable components and design tokens inspired by copy-owned/shadcn-style philosophy without a React dependency.

## DEC-052

Framework icon metadata is provider-neutral and resolved through an icon adapter.

## DEC-053

Identity worlds are explicitly System User, Portal User and Guest/Website Visitor with separate policy boundaries.

## DEC-054

Galaxy Planet is a UX/product metaphor, not a tenancy or database identifier.

## DEC-055

Generated Python/TypeScript/frontend/Prisma code is a projection; Galaxy metadata remains source of truth.

## DEC-056

Public API metadata reuses the same auth, PermissionService, rate limit, audit and outbox contracts.

## DEC-057

Social connection credentials/tokens use Managed Secret and provider adapters, never ordinary fields.

## DEC-058

A public IP does not imply public readiness; environment, DNS and reachability are distinct checks.

## DEC-059

Galaxy never opens firewall/router/security-group ports automatically without explicit authorized approval.

## DEC-060

Local/cloud sync defaults to backup or record/change sync; raw database replication is a separate advanced infrastructure capability.

## DEC-061

Active documentation separates normative target architecture from verified current implementation state.

## DEC-062

DocType metadata has two explicit UI projections. Operational document/forms display only fields selected by the effective compiled view/layout and policy. Galaxy Studio/DocType Editor/Builder exposes the complete metadata-authoring property set, while protected/immutable properties remain read-only or hidden according to authority. Both projections consume the same MetaService/CompiledMetaBundle and never create competing metadata sources.

## DEC-063

Every DocType has one normalized metadata envelope and compiler-owned form layout
shell. Authenticated Desk forms may expose that authorized projection through a
frozen, read-only `galaxy.cur_form` inspection interface; browser inspection is
never an execution or authorization boundary.

## DEC-064

Galaxy preserves three distinct objects: the current document, effective
compiled metadata and the raw DocType aggregate used for authoring. Form metadata
keeps authored and standard fields separate and includes the direct child
metadata graph. Operational forms never mutate the raw definition or imply schema
application.

## DEC-065

The universal DocType Builder is a dedicated Studio projection. It always renders
the compiled `DocType` authoring shell and loads the selected DocType aggregate as
data; it never renders the selected definition's operational schema as the
Builder shell. Source-owned definitions remain read-only, and generic resource
CRUD is not a metadata-authoring substitute.
