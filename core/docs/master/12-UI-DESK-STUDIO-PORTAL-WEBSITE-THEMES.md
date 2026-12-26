# UI Platform — Desk, Studio, Portal, Website, Themes and Components

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Core UI stack

```text
server-rendered Jinja2 HTML
+ HTMX-style progressive partial updates where useful
+ Vanilla JavaScript for client behavior
+ Tailwind CSS build-time design system
+ CSS variables/tokens
+ focused JS libraries for grids/charts/editors when needed
```

Core Desk does not require React/Vue/Next.

## shadcn-style philosophy

Galaxy adopts the **owned/customizable component philosophy**, not the React dependency.

Framework component registry includes concepts such as Button, Card, Badge, Alert, Toast, Modal, Drawer, Tabs, Table/DataGrid, FormField, Select, DateInput, FileUpload, EmptyState, ConfirmDialog, Sidebar, Breadcrumb, Stepper, MigrationPreview, PermissionMatrix and ThemeSwitcher.

Common component axes:

```text
variant
size
tone
radius
density
shadow
animation
loading/disabled
icon_position
```

## Theme system

Theme metadata supports light/dark/system mode, color/status tokens, background/surface/text/border, field/form tokens, radius, density, typography, table/button/sidebar/form styles, RTL behavior and versioning.

Resolution:

```text
user preference
-> site theme
-> allowed app/theme override
-> Galaxy default
```

## Icon adapter

Icon metadata is provider-neutral:

```text
icon_provider
icon_name
icon_variant
icon_size
icon_color_token
icon_position
```

Providers may include Lucide, Heroicons, Tabler, Material Symbols, Phosphor or Remix. Do not use random letters/emoji/Unicode as permanent framework icons.

## Desk

Metadata-generated operational UI: workspaces, lists, forms, child grids, actions, reports and settings under server authorization.

## Studio

App/Module/DocType/Page/Component/permission authoring with migration preview/apply. Studio never writes DDL or metadata tables directly.

## DocType rendering modes

Galaxy must not use one giant form for both operational records and metadata design.

### Desk / operational document form

Renders the selected compiled DocView/layout only. It may include business fields, child tables, actions and explicit read-only audit/system information, all filtered by FieldRule and PermissionService. Builder-only DocType/DocField properties are absent.

### Studio / DocType Editor / Builder

Renders the complete metadata definition grouped into authoring sections such as identity, storage, naming, lifecycle, fields, relations, views/layout, permissions, actions, states, indexes/constraints, API behavior and advanced/system metadata. Protected properties remain visible/read-only when useful for inspection.

This is a **projection difference, not duplicated metadata**. Both UI modes consume MetaService/CompiledMetaBundle.

## Form inspection contract

Authenticated Desk forms may expose a safe, read-only browser inspection object
at `galaxy.cur_form`. It provides the current DocType, document name, form mode,
normalized metadata, standard fields, direct child metadata, field metadata map,
a current document snapshot and read-only value/field/meta lookup methods. The
document snapshot starts from authorized server data and overlays current form
inputs, so locked/view-mode values are not lost. Metadata and returned snapshots
are frozen; the interface cannot execute SQL, Python, JavaScript metadata or
privileged server operations. Server validation and permissions remain
authoritative.

All operational DocType forms use the same summary, outline, tab, section and
field-shell hooks. DocTypes without explicit layout markers use the compiler's
deterministic fallback layout rather than a renderer-specific structure.
Form JavaScript uses a deployment-derived asset version so stale browser assets
cannot silently omit the active inspection contract.

Every operational record form provides an explicit **Open Builder** action to
`/studio/doctypes/{doctype}`. The universal Builder always uses the `DocType`
authoring schema, so every selected definition receives the same property inputs,
tabs and eight metadata child grids while only definition values/rows differ.
Source-owned definitions render as disabled controls with ownership and authority
reason visible. Builder inspection never enables metadata writes or schema
application; editable activation requires durable drafts, authorization, audit,
plan-bound approval and migration orchestration.

## Portal

Authenticated external-user dashboard/page/widget/action layer with Portal-specific policy.

## Website

`public/` = public static assets. `www/` = filesystem pages/routes. Dynamic Website Page/Component metadata may add safe pages/components through the same permission/query services.

## FieldRule rendering

Client conditions can improve UX, but server validation/permissions remain authoritative. The compiler provides the layout and rule graph to all renderers.
