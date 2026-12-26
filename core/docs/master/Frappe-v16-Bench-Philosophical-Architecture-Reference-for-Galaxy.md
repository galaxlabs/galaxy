# Frappe v16 + Bench Philosophical Architecture Reference for Galaxy

## Purpose

This document is a source-backed architectural study of Frappe Framework v16 and Frappe Bench, written specifically to understand one question that is central to Galaxy Framework:

> **Why does almost every Frappe DocType enter the same framework path and therefore receive the same familiar “face” — the same form shell, field controls, list behavior, permissions, document lifecycle, child-table behavior and metadata editing experience — while Galaxy has so far treated some models and core metadata through different paths?**

The purpose is **not to clone Frappe**.

The purpose is to identify the architectural principles that make Frappe coherent, self-describing and productive, then decide what Galaxy should adopt, improve or deliberately reject.

This study focuses on:

- Frappe Bench initialization
- site creation
- automatic Frappe installation on a site
- metadata bootstrap
- DocType self-description
- DocField and child metadata
- file metadata vs installed database metadata
- Custom Field and Property Setter overlays
- `Meta` and `FormMeta`
- browser metadata loading
- the generic Form → Layout → Control renderer
- child-table metadata loading
- database schema generation from metadata
- document persistence
- controllers and app-specific behavior
- Bench vs Framework responsibility boundaries
- the exact architectural gap Galaxy should close

---

# 1. The User Observation: Mostly Correct, But It Needs More Precise Language

The original observation was approximately:

```text
Create Bench
    ↓
Bench gets Frappe
    ↓
Create Site
    ↓
Frappe installs first on the site
    ↓
Frappe core DocTypes / fields become available
    ↓
DocTypes are stored in MariaDB/MySQL
    ↓
Every DocType opens with the same form/layout
    ↓
DocType itself also opens through the same framework
```

This is **substantially correct**.

The important corrections are:

1. **`bench init` installs Frappe into the bench environment, not yet into a site database.**
2. **`bench new-site` creates/configures the site database and Frappe’s installer explicitly installs `frappe` first on that new site.**
3. Standard DocType definitions originate from application source files, but runtime metadata is not simply “JSON only.”
4. Frappe builds an **effective Meta** from installed metadata plus site customizations.
5. The browser receives a richer **FormMeta** projection, not only a raw DocType JSON file.
6. The same generic form renderer is then used for normal business DocTypes and metadata DocTypes.
7. Different DocTypes can still have different Python controllers, client scripts, workflows, permissions and view configuration.
8. MariaDB/MySQL is the normal/default Frappe database path, but the architectural principle is not inherently tied to only MariaDB.

The better mental model is:

```text
Application source
      ↓
Standard DocType metadata
      ↓
Site installation / sync
      ↓
Installed metadata + site overlays
      ↓
Effective Meta
      ↓
┌──────────────┬───────────────┬──────────────┬──────────────┐
│ DB Schema    │ Document      │ Desk/Form    │ API / Other  │
│ Projection   │ Runtime       │ Projection   │ Projections  │
└──────────────┴───────────────┴──────────────┴──────────────┘
```

That shared semantic path is the real reason Frappe feels internally consistent.

---

# 2. Frappe’s Deeper Philosophy: Semantic Metadata Is the Common Language

Frappe should not be understood only as:

```text
Python framework
+
JavaScript Desk
+
MariaDB
```

Its more important idea is:

> **Describe the meaning and structure of an application once, then let many framework subsystems understand that description.**

The central object is the **DocType**.

A DocType is simultaneously connected to concepts such as:

```text
Data model
Database table
Fields
Validation
Permissions
Form
List
Child relationships
Naming
Workflow
Reports
Actions
Links
Search
Import/export
API behavior
Controller behavior
```

This is why “every model has the same face.”

It is not because Frappe copied the same HTML page hundreds of times.

It is because the framework expects every DocType to speak the same semantic language.

A useful philosophical summary is:

```text
Frappe
=
one semantic document vocabulary
+
many generic engines that understand it
+
optional app-specific behavior
```

That is the principle Galaxy must understand before designing its own Desk.

---

# 3. Bench and Frappe Are Different Products with a Unified User Experience

This distinction is essential.

## Frappe Framework

Frappe owns application/runtime semantics:

```text
DocType
DocField
Document
Meta
Permissions
API
Forms
Lists
Reports
Workflows
Site installation
Migrations
Fixtures
App hooks
```

## Frappe Bench

Bench owns workspace/environment semantics:

```text
bench directory
Python environment
apps directory
sites directory
configuration
process setup
app acquisition
asset build
Nginx generation
Supervisor/systemd generation
Redis configuration
backups
development process startup
```

Conceptually:

```text
Frappe Framework
        =
application engine

Bench
        =
environment/workspace orchestrator
```

This separation is one of Frappe’s strongest architectural decisions.

---

# 4. What `bench init` Actually Does

When a new Bench is initialized, Bench does not create a business site immediately.

Its job is to prepare the **shared framework environment**.

The official Bench source describes initialization as roughly:

```text
Create bench directories
Create logging
Create Python environment
Create configuration
Create Procfile / Redis-related configuration
Prepare patches
Clone and install Frappe
Install Python/Node dependencies
Build assets
Configure backups
```

Most importantly, if no custom Frappe path is provided, Bench defaults to the official Frappe Git repository and calls its app acquisition logic.

Therefore:

```text
bench init my-bench
```

means conceptually:

```text
my-bench/
├── apps/
│   └── frappe/
├── sites/
├── env/
├── config/
├── logs/
└── ...
```

At this moment:

```text
Frappe code exists in the bench
```

but that does **not yet mean Frappe has been installed into a particular site database**.

This is the first correction to the common mental model.

---

# 5. What `bench new-site` Actually Does

When a site is created, Frappe’s installer creates/configures the site and database.

The important source behavior is:

```python
apps_to_install = ["frappe"] + configured_apps + explicitly_requested_apps
```

Then it installs them in that order.

This means the architecture is explicitly:

```text
Create site/database
        ↓
Install Frappe first
        ↓
Install configured/optional apps
```

So the user’s observation was correct:

> **Frappe is the first application installed on a new Frappe site.**

That matters because Frappe itself contains the metadata kernel and runtime infrastructure required for all later applications.

The site then gains:

```text
Core metadata definitions
Core tables
Users
Roles
Permissions
System settings
Desk metadata
Website metadata
Installed-app tracking
```

and can subsequently install ERPNext, HRMS or custom apps.

---

# 6. `get-app` and `install-app` Are Not the Same Operation

This is another important architectural distinction.

## Get App

Conceptually:

```text
Acquire application code
        ↓
Put it into bench/apps
        ↓
Install package dependencies
        ↓
Make app available to the environment
```

## Install App

Conceptually:

```text
Take an app already available to the bench
        ↓
Install/synchronize it into one selected site
        ↓
Sync metadata
        ↓
Create/update database schema
        ↓
Sync jobs
        ↓
Sync fixtures/customizations
        ↓
Activate application for that site
```

This is an excellent pattern for Galaxy.

Galaxy should also distinguish:

```text
Package Acquisition
        ≠
Site Activation
```

A future Galaxy flow should be:

```text
Registry / PyPI / Git
        ↓
Acquire App
        ↓
Available App
        ↓
Choose Site
        ↓
Resolve dependencies
        ↓
Preview install/upgrade
        ↓
Apply metadata/schema/fixtures/assets
        ↓
Activate App
```

---

# 7. Frappe’s Core Metadata Bootstrap Is Carefully Ordered

A self-describing metadata system has a circular problem:

```text
DocType describes DocType
DocField describes DocType fields
DocPerm describes permissions
but
the system needs DocType/DocField knowledge before it can fully load DocTypes
```

Frappe solves this with **special bootstrap knowledge**.

During Frappe synchronization, core definitions are deliberately synchronized first.

The source places important metadata DocTypes before ordinary application DocTypes, including:

```text
DocField
DocPerm
DocType Action
DocType Link
DocType State
Role
Has Role
DocType
```

Then it synchronizes additional foundational metadata such as:

```text
User
DocShare
Custom DocPerm
Permission Type
Custom Field
Property Setter
website metadata
Desk metadata
```

Only after this foundation can the rest of the framework/application DocTypes be synchronized normally.

So Frappe is not magically “created from nothing.”

The actual model is:

```text
Small bootstrap convention
        ↓
Load/sync special metadata definitions
        ↓
Metadata engine becomes self-hosting
        ↓
Normal DocTypes use the generic path
```

This distinction is important for Galaxy.

Galaxy does **not** need to eliminate its Bootstrap Kernel.

Galaxy needs to ensure that its kernel is:

```text
small
stable
versioned
rebuildable
not a parallel application model
```

---

# 8. DocType Is Itself a DocType

This is the most important part of the user’s observation.

Frappe’s `DocType` definition contains fields that describe DocTypes.

Among those fields are child-table fields such as:

```text
Fields
    fieldtype = Table
    options   = DocField

Permissions
    fieldtype = Table
    options   = DocPerm

Actions
    fieldtype = Table
    options   = DocType Action

Links
    fieldtype = Table
    options   = DocType Link

States
    fieldtype = Table
    options   = DocType State
```

Therefore the DocType model is conceptually:

```text
DocType
├── DocField[]
├── DocPerm[]
├── DocType Action[]
├── DocType Link[]
└── DocType State[]
```

This is why opening a DocType definition can expose the complete metadata specification in a familiar form.

The framework is using its own language to describe itself.

That is the essence of a **self-hosting metadata model**.

---

# 9. DocField Is Also Metadata Described by Metadata

`DocField` is not just a hard-coded Python structure.

It is itself a metadata definition.

A DocField record can describe properties such as:

```text
fieldname
label
fieldtype
options
default
required
read only
hidden
unique
search/index behavior
depends_on
mandatory_depends_on
read_only_depends_on
list visibility
search visibility
width
precision
length
description
permissions level
masking
and many others
```

Therefore:

```text
DocType
    contains DocField records

DocField
    is itself a DocType
```

This is one reason Frappe can expose its framework configuration through the same Desk paradigm as business documents.

---

# 10. Standard Metadata Is Not Simply “JSON Is the Only Source of Truth”

A more accurate description is:

## Layer A — Standard application source

For standard DocTypes:

```text
app/module/doctype/customer/customer.json
```

contains the source-controlled metadata shipped by an application.

## Layer B — Installed site projection

During installation/migration/synchronization, that metadata is synchronized into the site database.

## Layer C — Site customizations

The site can add overlays such as:

```text
Custom Field
Property Setter
Custom permissions / related customization metadata
```

## Layer D — Effective Meta

At runtime Frappe creates an effective `Meta`.

For ordinary DocTypes, processing includes operations such as:

```text
add Custom Fields
apply Property Setters
initialize field caches
sort fields
calculate valid columns
resolve custom permissions
add custom links/actions
```

Therefore the actual runtime model is:

```text
Standard metadata
        +
Database customizations
        ↓
Effective Meta
```

This is very close to Galaxy’s intended compiler architecture.

Galaxy simply makes those layers more explicit.

---

# 11. Frappe’s `Meta` Is the Real Runtime Contract

The most important Frappe object to study is arguably not the JSON file.

It is:

```text
Meta
```

Conceptually:

```text
Meta
=
effective semantic description of a DocType
```

It answers questions such as:

```text
What fields exist?
Which fields are Links?
Which fields are tables?
Which columns are physically valid?
Which fields are masked?
What permissions are active?
What actions/links exist?
What customizations have changed the standard definition?
```

This is the closest Frappe equivalent to Galaxy’s:

```text
CompiledMetaBundle
```

The philosophical comparison is:

```text
Frappe:
raw/installed metadata
    ↓
enrich/mutate Meta
    ↓
cache effective Meta

Galaxy:
source + snapshot + overlays + policy
    ↓
compile
    ↓
immutable CompiledMetaBundle
```

Galaxy should retain its compiler approach.

But it must make the compiled result just as **universally consumed** as Frappe Meta.

---

# 12. `FormMeta` Is a View Projection of Effective Meta

When the browser needs form metadata, Frappe creates a richer form-specific representation.

`FormMeta` starts from effective `frappe.get_meta(doctype)` and then adds assets and view/runtime information.

It can include:

```text
DocType JavaScript
DocType CSS
List JavaScript
Calendar JavaScript
Tree JavaScript
Custom Script
Print Formats
Workflow documents
Grid templates
List templates
Dashboard metadata
Kanban metadata
Templates
Workspaces
Masked-field information
```

This is a very important lesson:

> Frappe does **not** use one raw metadata blob for absolutely every presentation concern.

It has:

```text
Core semantic Meta
        ↓
Form-specific enrichment
```

Galaxy should adopt the same architectural idea without copying the implementation.

---

# 13. How Frappe Loads a DocType into the Browser

When the client requests a DocType, Frappe’s form loading code calls a metadata bundle function.

Conceptually:

```text
getdoctype("Sales Order")
        ↓
get_meta_bundle("Sales Order")
        ↓
FormMeta(Sales Order)
```

But there is another important step.

For every Table-type field in the parent metadata, the server also includes the child DocType metadata.

So:

```text
Sales Order
├── customer
├── transaction_date
└── items : Table → Sales Order Item
```

results conceptually in:

```text
Browser receives:
- Sales Order FormMeta
- Sales Order Item FormMeta
```

That is why the grid can understand how to render child rows without inventing a second schema.

This is a particularly important pattern for Galaxy.

---

# 14. The Exact Reason Every Frappe DocType Has the Same “Face”

This is the core answer.

When Frappe creates a Desk form, the generic form class does roughly:

```text
Form(doctype)
    ↓
frappe.get_meta(doctype)
    ↓
generic Form setup
    ↓
generic Layout
    ↓
ordered DocFields
    ↓
fieldtype-specific Controls
```

The generic `Form` does not need:

```text
CustomerForm
SupplierForm
EmployeeForm
InvoiceForm
```

for every model.

Instead it receives the DocType name and asks the metadata system what that DocType means.

The core path is:

```text
frappe.ui.form.Form
        ↓
this.meta = frappe.get_meta(this.doctype)
        ↓
setup_std_layout()
        ↓
new frappe.ui.form.Layout(...)
        ↓
layout.make()
```

Then `Layout` obtains and sorts the DocFields.

For every field it decides whether the field represents layout structure:

```text
Page Break
Section Break
Column Break
Tab Break
```

or an actual control.

For an actual field:

```text
Layout.make_field(df)
        ↓
Layout.init_field(df)
        ↓
frappe.ui.form.make_control({ df, ... })
```

Therefore:

```text
Data
Date
Link
Select
Check
Currency
Table
Attach
Text
etc.
```

all enter the same field-control factory mechanism.

This is the exact architectural reason for the consistent “face.”

---

# 15. DocType Itself Uses the Same Form Engine

This point is crucial for Galaxy.

Frappe does not maintain an entirely unrelated metadata administration application for DocType.

`DocType` is opened through the same generic Form machinery.

The generic form contains only limited special treatment for DocType, such as a layout decision for its page shell.

But the important model remains:

```text
Form("DocType")
        ↓
Meta("DocType")
        ↓
DocType's own DocFields
        ↓
same Layout
        ↓
same control system
```

Because DocType contains Table fields for:

```text
Fields
Permissions
Actions
Links
States
```

the generic renderer naturally presents those child metadata collections.

This is the architectural behavior Galaxy has not fully reproduced yet.

---

# 16. “Same Face” Does Not Mean “Every DocType Is Identical”

Frappe provides a common shell, not identical application behavior.

A DocType can still add:

```text
Python controller
JavaScript form logic
Custom scripts
List JS
Calendar JS
Tree JS
dashboard metadata
workflows
permissions
actions
hooks
templates
special validation
```

The correct formula is:

```text
Universal semantic shell
        +
DocType-specific behavior
```

not:

```text
one rigid CRUD page for everything
```

This distinction is critical.

Galaxy should aim for the same universality without making all applications look functionally identical.

---

# 17. The Same Metadata Also Drives Physical Database Schema

The “same face” idea extends beyond UI.

Frappe’s schema layer constructs a `DBTable` for a DocType.

Conceptually:

```text
DBTable("Customer")
        ↓
table_name = "tabCustomer"
        ↓
meta = frappe.get_meta("Customer")
        ↓
read value-bearing fields
        ↓
map DocFields to database columns
        ↓
create or alter table
```

It includes effective fields, including Custom Fields.

It skips virtual fields.

It also understands framework-level columns and child-table columns.

So the deeper Frappe pattern is:

```text
Effective Meta
        ↓
Database schema projection
```

and simultaneously:

```text
Effective Meta / FormMeta
        ↓
Desk form projection
```

This is why the metadata system feels like the backbone rather than a configuration side-feature.

---

# 18. Document Records Also Use a Generic Runtime

The pattern continues when records are created or updated.

Frappe’s `Document` lifecycle handles generic operations such as:

```text
permissions
validation
link validation
naming
before_insert
database insert
child insert
after_insert
on_update
submit/cancel lifecycle
```

A parent document is persisted and child documents are persisted through the document model.

Therefore:

```text
Customer
Sales Order
Employee
Project
DocType
User
```

all participate in a common document runtime.

Again, DocType-specific controllers can add behavior, but the core persistence/lifecycle vocabulary remains common.

This is another reason the entire framework feels consistent.

---

# 19. Frappe’s Controller Pattern: Same Document Runtime, Different Behavior

Frappe resolves a controller class per DocType.

That allows code such as:

```text
validate
before_insert
before_save
on_update
after_insert
on_submit
on_cancel
```

to be specialized by a DocType.

But custom/ordinary metadata-driven DocTypes can still fall back to generic Document behavior.

This creates an important balance:

```text
generic semantic runtime
        +
optional typed/specialized behavior
```

Galaxy should adopt the concept but not copy the ownership model exactly.

Recommended Galaxy model:

```text
DocumentService
    owns lifecycle

Repository
    owns persistence

PermissionService
    owns authorization

Controller / Behavior Adapter
    owns DocType-specific behavior
```

The controller should not become a second persistence engine.

---

# 20. Why Frappe “Feels Alive”

Frappe feels alive because DocType is not only a schema-generation artifact.

Almost every major framework subsystem understands it.

```text
DocType
   │
   ├── Meta
   ├── Database Schema
   ├── Document
   ├── Form
   ├── List
   ├── Child Grid
   ├── Permissions
   ├── REST API
   ├── Reports
   ├── Workflows
   ├── Import / Export
   ├── Search
   ├── Actions
   ├── Hooks
   └── App behavior
```

That semantic universality is more important than any specific JavaScript library or database.

This is the deepest lesson Galaxy should take from Frappe.

---

# 21. Galaxy’s Current Architectural Difference

Galaxy has already designed many stronger low-level contracts:

```text
Metadata Compiler
CompiledMetaBundle
FieldTypeRegistry
schema_hash
ui_hash
permission_hash
effective_hash
DocumentContext
Migration preview
explicit services
```

But Galaxy has historically allowed different model categories to receive different presentation paths.

For example, conceptually:

```text
Normal business DocType
        → one renderer

Core metadata DocType
        → metadata inspector / special screen

Builder
        → another representation

Migration screen
        → another interpretation
```

That is where the feeling diverges from Frappe.

The main problem is **not merely server rendering vs browser rendering**.

The deeper problem is:

> Galaxy has not yet forced every DocType and every view to consume the same canonical semantic contract.

That is the architectural gap.

---

# 22. The Galaxy Principle to Lock: One Semantic Contract, Many Projections

Galaxy should lock this principle:

> **Every DocType — including DocType, DocField, User, Role, child DocTypes and application DocTypes — must compile into the same semantic contract. Every generic framework view must consume a projection derived from that contract.**

Target:

```text
Source Metadata
        +
Installed Snapshot
        +
Customization Overlay
        +
Runtime Policy Context
        ↓
Metadata Compiler
        ↓
CompiledMetaBundle
        ↓
┌─────────────────────────────────────────────┐
│              View Projections               │
├─────────────┬────────────┬──────────────────┤
│ Form        │ List       │ Child Grid       │
│ Detail      │ Report     │ Tree             │
│ Calendar    │ Kanban     │ Print            │
│ Portal      │ API Schema │ Search           │
└─────────────┴────────────┴──────────────────┘
        ↓
Generic renderers / services
```

This is Galaxy’s equivalent of Frappe’s semantic universality.

---

# 23. Galaxy Should Not Build One Giant UI JSON

Frappe itself shows that a shared semantic base does not require one oversized metadata object.

Galaxy should use:

```text
CompiledMetaBundle
    = semantic truth
```

and derive:

```text
FormProjection
ListProjection
DetailProjection
ChildGridProjection
ReportProjection
TreeProjection
CalendarProjection
KanbanProjection
PrintProjection
PortalProjection
APISchemaProjection
```

The important rule:

```text
Projection
    may shape metadata for its consumer

Projection
    may NOT become an independent schema authority
```

This avoids duplicated logic while keeping views clean.

---

# 24. Galaxy DocType Should Have Two Faces, Not Two Models

Galaxy V2’s Dual DocType Projection direction is correct.

The two faces should be:

## A. Runtime / Business Face

Used when operating actual records.

Example:

```text
Customer
Sales Order
Employee
Project
```

Shows fields relevant to the business document.

## B. Authoring / Metadata Face

Used when editing the definition of a DocType itself.

Shows:

```text
Fields
Permissions
Actions
Links
States
Views
Indexes
Constraints
Naming
Settings
Behavior
```

But both faces must derive from the **same DocType aggregate and CompiledMetaBundle**.

Correct:

```text
one model
→ two projections
```

Wrong:

```text
business model engine
+
separate metadata-model engine
```

---

# 25. Core Metadata DocTypes Must Use the Same Generic Desk Runtime

This should become a hard Galaxy rule.

Once bootstrap has completed:

```text
DocType
DocField
DocPerm
DocAction
DocLink
DocState
Module Def
Role
User
```

should not require a separate ad-hoc CRUD/rendering system.

They should be capable of passing through:

```text
MetaService
        ↓
CompiledMetaBundle
        ↓
FormProjection
        ↓
Generic Form Renderer
```

Specialized metadata editing UX may exist.

For example:

```text
visual field designer
drag-and-drop form builder
migration preview pane
schema warnings
dependency graph
```

But these should be **extensions/wrappers around the generic semantic model**, not alternate authorities.

---

# 26. Galaxy Can Keep HTML-First Rendering

Studying Frappe does **not** mean Galaxy must become a large client-side SPA.

Galaxy can preserve:

```text
Jinja2
HTMX
Vanilla JS
Tailwind
server-rendered initial page
```

The first implementation can be:

```text
CompiledMetaBundle
        ↓
FormProjection
        ↓
Generic server FormRenderer
        ↓
HTML
```

Later:

```text
same FormProjection
        ↓
JSON
        ↓
Galaxy Client Runtime
        ↓
interactive hydration
```

So Galaxy can gain Frappe’s metadata universality without inheriting all of Frappe Desk’s client-global architecture.

---

# 27. Recommended Galaxy Client Runtime Later

When Galaxy adds a richer browser layer, do not copy Frappe globals directly.

Build a modular runtime:

```text
galaxy.meta
galaxy.model
galaxy.form
galaxy.list
galaxy.fields
galaxy.actions
galaxy.cache
```

Possible stores:

```text
MetaStore
DocumentStore
QueryStore
DirtyStateStore
RevisionStore
ChildCollectionStore
PermissionSnapshotStore
```

This provides the benefits of Frappe’s client model while keeping stronger boundaries.

IndexedDB/offline persistence can be added later.

---

# 28. Galaxy Should Keep the Bootstrap Kernel

Frappe’s source confirms that self-reference still needs an ordered bootstrap.

Therefore Galaxy should not chase the false goal:

```text
zero hard-coded bootstrap knowledge
```

Instead use:

```text
Layer 0: Bootstrap Kernel
        ↓
load Core Metadata package
        ↓
compile canonical core definitions
        ↓
create installed snapshot
        ↓
activate normal MetaService
```

The rule should be:

> After bootstrap, the kernel must not become a competing runtime metadata engine.

That is the key.

---

# 29. Standard Source vs Runtime Database: The Correct Galaxy Authority Model

Galaxy should avoid saying simply:

```text
PostgreSQL is the source of truth
```

The better model is:

```text
Standard application metadata
    = package/source authority

Installed metadata snapshot
    = site runtime projection

Site customization overlays
    = site authority

CompiledMetaBundle
    = effective runtime authority

Physical PostgreSQL schema
    = persistence projection
```

This is clearer than both:

```text
JSON is always truth
```

and:

```text
database is always truth
```

Different layers own different kinds of truth.

---

# 30. Bench’s Unified CLI Is Internally Composed

Bench provides another subtle lesson.

To a user, there is one command:

```text
bench
```

But internally, not all commands belong to Bench.

Bench detects framework commands and dispatches into:

```text
python -m frappe.utils.bench_helper
```

Frappe’s `bench_helper` then discovers commands from Frappe and installed apps by importing:

```text
<app>.commands
```

Therefore the apparent single CLI is actually composed from:

```text
Bench commands
+
Frappe commands
+
Installed app commands
```

This is an elegant architectural boundary.

Galaxy should reproduce the principle, not the exact mechanism.

---

# 31. Galaxy Platform vs Galaxy Engine

Galaxy should formalize:

## Galaxy Engine

Owns:

```text
Metadata Compiler
MetaService
DocumentService
PermissionService
MigrationService
AppService
FixtureService
FieldTypeRegistry
reports
workflow
jobs semantics
API semantics
Desk semantics
```

## Galaxy Platform

Owns:

```text
environment detection
workspace management
package acquisition
database provisioning
site provisioning
backups
domains
proxy integration
TLS
process management
logs
runtime health
deployment
```

Then both can be exposed through:

```text
galaxy CLI
Galaxy Platform UI
Galaxy Studio
Cloud provisioning API
```

but all surfaces call the same underlying services.

---

# 32. Bench Infrastructure Operations Should Be Studied but Not Copied Blindly

Bench includes operational commands for areas such as:

```text
NGINX config generation
Supervisor
systemd
Redis configuration
backups
firewall
Let's Encrypt
domains
Procfile
production setup
```

This proves that Frappe intentionally treats deployment/environment management as a separate operational layer.

Galaxy’s design can improve on this using provider abstractions:

```text
ProxyService
├── NginxProvider
├── TraefikProvider
├── CaddyProvider
└── ExternalProxyProvider

CertificateService
├── ACMEProvider
├── ExternalProvider
└── ManualProvider

ProcessService
├── systemd
├── Docker
├── local process manager
└── cloud provider
```

Galaxy should orchestrate proven infrastructure rather than reimplement it.

---

# 33. Adopt / Improve / Reject Matrix

| Frappe / Bench Concept | Galaxy Decision | Reason |
|---|---|---|
| DocType as universal semantic model | **ADOPT** | Core reason every model shares framework behavior |
| DocType describes DocType | **ADOPT** | Enables metadata self-hosting |
| Small ordered bootstrap | **ADOPT** | Self-reference needs bootstrap |
| Standard source files | **ADOPT** | Rebuildability/version control |
| Runtime installed metadata | **ADOPT** | Fast site runtime |
| Custom Field / Property Setter overlays | **ADOPT + IMPROVE** | Galaxy compiler should make ordering deterministic |
| Effective `Meta` | **ADOPT + IMPROVE** | Galaxy `CompiledMetaBundle` is stronger version |
| Generic Form renderer | **ADOPT** | Essential for one common model face |
| Generic Layout + field control factory | **ADOPT** | Field types should render consistently |
| FormMeta-style view enrichment | **ADOPT + GENERALIZE** | Use explicit projection types |
| Child metadata bundled with parent | **ADOPT** | Essential for Table/child grids |
| Same metadata drives DB schema | **ADOPT** | Avoid parallel schema definitions |
| Generic Document lifecycle | **ADOPT** | Common behavior vocabulary |
| Per-DocType controllers | **ADOPT + CONSTRAIN** | Behavior yes; persistence stays in services |
| hooks.py-style extensibility | **ADOPT PHILOSOPHY, IMPROVE IMPLEMENTATION** | Deterministic extension registry |
| Mutable documents everywhere | **IMPROVE** | Use controlled draft/mutation model |
| Implicit global request/user context | **REJECT** | Keep explicit Galaxy context |
| Browser global `locals` | **ADOPT BENEFITS, REJECT GLOBAL DESIGN** | Build modular stores |
| SPA-heavy Desk requirement | **REJECT AS REQUIREMENT** | Keep HTML-first/hybrid |
| `bench migrate` implicit operational style | **IMPROVE** | Keep Preview → Approve → Apply |
| Bench/Frappe responsibility split | **ADOPT** | Clean platform/runtime boundary |
| One visible CLI composed from many owners | **ADOPT** | Good user experience + modular internals |
| get-app separate from install-app | **ADOPT** | Package acquisition ≠ site activation |
| Infrastructure orchestration | **ADOPT + PROVIDERIZE** | Do not hard-wire one proxy/process manager |

---

# 34. The Most Important Galaxy Architecture Change

If only one lesson is taken from this study, it should be this:

> **Galaxy must stop thinking in terms of “different pages for different model classes” and start thinking in terms of “one semantic contract with many projections.”**

The target should be:

```text
                     CompiledMetaBundle
                             │
          ┌──────────────────┼──────────────────┐
          │                  │                  │
          ▼                  ▼                  ▼
     FormProjection     ListProjection      DBProjection
          │                  │                  │
          ▼                  ▼                  ▼
     FormRenderer       ListRenderer        MigrationService
          │                  │                  │
          └──────────────┬───┴──────────────────┘
                         │
                         ▼
                   DocumentService
                         │
                         ▼
                  PermissionService
```

Every DocType participates.

Including:

```text
DocType
DocField
DocPerm
User
Role
Customer
Invoice
Sales Order Item
custom DocTypes
future marketplace models
future AI/bot models
```

That is what gives a framework a coherent identity.

---

# 35. Proposed Universal Galaxy DocType Pipeline

```text
Application Package
        ↓
Standard metadata source
        ↓
Installed Metadata Snapshot
        +
Custom Field
Property Override
Custom Permission
View customization
        +
Runtime context
        ↓
Metadata Compiler
        ↓
CompiledMetaBundle
        │
        ├── Semantic field model
        ├── Relationship model
        ├── Permission model
        ├── Action model
        ├── State model
        ├── View model
        ├── Index/constraint model
        └── Hashes
                ↓
        Projection Layer
        │
        ├── FormProjection
        ├── ListProjection
        ├── DetailProjection
        ├── ChildGridProjection
        ├── ReportProjection
        ├── TreeProjection
        ├── CalendarProjection
        ├── KanbanProjection
        ├── PrintProjection
        ├── PortalProjection
        ├── APISchemaProjection
        └── DBProjection
                ↓
        Generic consumers
        │
        ├── Galaxy Desk
        ├── Galaxy Studio
        ├── DocumentService
        ├── Resource API
        ├── MigrationService
        ├── PermissionService
        ├── GeneratorService
        └── Portal/Website
```

No consumer is allowed to reinterpret raw metadata independently.

---

# 36. Recommended Implementation Sequence for Galaxy

## Phase 1 — Universal Form Projection

Make every existing DocType compile into the same:

```text
FormProjection
```

Then make the generic Desk renderer consume it.

Test with:

```text
Customer
DocType
DocField
User
Role
child DocType
```

All must work.

---

## Phase 2 — Generic Child Grid Projection

Implement:

```text
Table field
        ↓
relation metadata
        ↓
ChildGridProjection
        ↓
same child Meta contract
```

No separate hard-coded child-table schema.

---

## Phase 3 — Generic List Projection

Use the same semantic bundle for:

```text
columns
labels
formatters
permissions
filters
sorting
pagination
actions
```

---

## Phase 4 — DocType Authoring Projection

Make DocType itself editable through the same generic infrastructure.

Enhance it with:

```text
visual field editor
migration preview
schema diff
permission editor
actions/links/states editors
```

but keep those as projection extensions.

---

## Phase 5 — Controller / Behavior Registry

Add:

```text
before_validate
validate
before_save
after_save
before_insert
after_insert
before_delete
after_delete
```

with deterministic ordering and app ownership.

---

## Phase 6 — Client Metadata Runtime

Add browser-side:

```text
MetaStore
DocumentStore
FormRuntime
FieldRuntime
ActionRuntime
```

while keeping server-rendered first load.

---

## Phase 7 — Universal View Projections

Add:

```text
Report
Tree
Calendar
Kanban
Print
Portal
```

all derived from the same bundle.

---

## Phase 8 — Galaxy Platform Boundary

Formalize Bench-like responsibilities:

```text
package acquisition
site provisioning
database provisioning
domain/TLS
process management
backup
deployment
```

outside the semantic application engine.

---

# 37. Conformance Tests Galaxy Should Add

The philosophy should become executable.

## Same-face tests

For each selected DocType:

```text
DocType
DocField
User
Customer
custom DocType
child DocType
```

assert:

```text
MetaService can compile it
FormProjection can project it
Generic FormRenderer can render it
ListProjection can project it where applicable
DocumentService recognizes it
PermissionService recognizes it
MigrationService understands its storage semantics
```

## Self-hosting tests

From an empty site database:

```text
Bootstrap Kernel
→ install Core package
→ compile DocType
→ compile DocField
→ open DocType via generic FormRenderer
```

No special metadata CRUD engine should remain necessary after bootstrap.

## Child tests

```text
Parent Table field
→ child metadata resolved
→ child grid rendered
→ parent + child saved atomically
```

## Overlay tests

```text
standard source
+ Custom Field
+ Property Override
→ one CompiledMetaBundle
→ UI and DB projections agree
```

## Hash tests

```text
UI-only change
→ ui_hash changes
→ schema_hash does not

permission-only change
→ permission_hash changes
→ schema_hash does not

schema field change
→ schema_hash changes
→ migration preview required
```

---

# 38. Final Philosophical Comparison

## Frappe

```text
Semantic metadata
+
effective Meta
+
generic Document runtime
+
generic browser Form/Layout/Controls
+
per-DocType behavior
+
hooks/apps
+
Bench orchestration
```

creates a framework where nearly everything understands the same DocType vocabulary.

## Galaxy

Galaxy should become:

```text
Layered metadata authority
+
deterministic compiler
+
immutable compiled contract
+
explicit request/document context
+
generic projections
+
generic renderers
+
controlled behavior extensions
+
safe migration planning
+
separate platform orchestration
```

The goal is not:

```text
Copy Frappe UI
```

The goal is:

> **Reproduce the architectural unity that lets Frappe treat DocType as the common language of the whole framework, then implement that unity with Galaxy’s stronger compiler, security, migration and context boundaries.**

---

# 39. Final Locked Principle for Galaxy

The strongest architectural sentence coming out of this study is:

> **One semantic contract, many projections, one document lifecycle.**

Expanded:

```text
Every model is a DocType.
Every DocType compiles through the same MetaService.
Every view derives from that compiled contract.
Every record uses the same DocumentService lifecycle.
Every permission uses the same PermissionService.
Every schema change goes through MigrationService.
Every special UI is an enhancement of a projection, not a competing model engine.
```

That is the principle that can give Galaxy the same internal coherence that makes Frappe powerful while preserving Galaxy’s safer architecture.

---

# 40. Primary Source Map

This study was based on primary Frappe/Frappe Bench sources, especially:

## Frappe Framework

- `frappe/installer.py`
  - new-site database/bootstrap/install order
  - Frappe-first application installation
  - app installation/synchronization

- `frappe/model/sync.py`
  - special/core DocType sync ordering
  - application metadata synchronization

- `frappe/model/meta.py`
  - effective Meta
  - special bootstrap DocTypes
  - Custom Field overlays
  - Property Setter overlays
  - valid field/column metadata

- `frappe/desk/form/meta.py`
  - FormMeta
  - client assets
  - workflows/templates/dashboard/kanban/workspace enrichment

- `frappe/desk/form/load.py`
  - DocType metadata loading
  - child Table DocType metadata bundling
  - document loading

- `frappe/public/js/frappe/form/form.js`
  - generic Form
  - `frappe.get_meta`
  - generic standard layout

- `frappe/public/js/frappe/form/layout.js`
  - DocField ordering
  - tabs/sections/columns
  - generic field creation
  - dependency behavior

- Frappe Controls API
  - generic `frappe.ui.form.make_control`

- `frappe/core/doctype/doctype/doctype.json`
  - DocType self-description
  - Fields → DocField
  - Permissions → DocPerm
  - Actions → DocType Action
  - Links → DocType Link
  - States → DocType State

- `frappe/database/schema.py`
  - `tab{DocType}`
  - effective Meta → database columns
  - child/system columns
  - create/alter schema path

## Frappe Bench

- `bench/utils/system.py`
  - bench initialization
  - default Frappe acquisition
  - environment/config/assets setup

- `bench/cli.py`
  - Bench command vs framework-command dispatch

- `frappe/utils/bench_helper.py`
  - dynamic Frappe/installed-app command discovery

- `bench/commands/setup.py`
  - Nginx
  - Supervisor/systemd
  - Redis
  - backups
  - firewall
  - TLS/Let's Encrypt
  - domain/environment management

---

# Conclusion

The original observation was not wrong.

It identified one of Frappe’s deepest architectural strengths:

> **Frappe does not primarily build a UI for every model. It builds a semantic framework that knows how to interpret every DocType.**

The same DocType language flows through:

```text
source
→ install/sync
→ database metadata
→ effective Meta
→ schema
→ document runtime
→ FormMeta
→ generic renderer
→ specialized behavior
```

Galaxy already has several stronger primitives than Frappe in isolation.

The next architectural step is to make those primitives **universal**.

Once:

```text
DocType
DocField
User
Role
Customer
child tables
custom models
```

all enter exactly the same compiled semantic path, Galaxy will stop feeling like a collection of framework features and begin feeling like one coherent application framework.

---

# 38. Galaxy Adoption Status (2026-08-11)

## Field-name reservation philosophy (Frappe-informed)

Frappe reserves framework system fields (`doctype`, `name`, `owner`, `creation`,
`modified`, `modified_by`, `docstatus`, `idx`) plus child-table fields
(`parent`, `parentfield`, `parenttype`). The business identity `name` is part of
the standard field set, not an app-declared DocField.

Galaxy mirrors this in `galaxy/core/loader.py`:
- `ALWAYS_RESERVED` = id, owner, created_at/by, modified_at/by, revision,
  lifecycle_state, docstatus, is_archived
- `CHILD_RESERVED` = parent_id, parent_doctype, parent_field, idx
- `name` is app-declarable (the business identity column)
- `RESERVED_FIELDNAMES` = ALWAYS_RESERVED | CHILD_RESERVED

SQL keywords are intentionally **not** reserved: Galaxy quotes every identifier
through psycopg `sql.Identifier`, so fieldnames such as `description`, `type`
and `value` are valid. Frappe likewise only reserves framework fields.

## Validation with pydantic

`galaxy/model/meta_models.py` defines `DocTypeDraft` and `DocFieldDraft` using
pydantic v2. They enforce:

```text
doctype name format + length
storage_mode / kind catalogs
fieldname regex + reserved-name collision
fieldtype catalog (42 types)
Table / Table MultiSelect require child_doctype
Dynamic Link requires dynamic_link_source
Select options non-empty when supplied
duplicate fieldname detection across rows
title_field / image_field / default_sort_field reference existing fields
```

`MetadataAuthoringService.save_draft` runs `DocTypeDraft.model_validate` before
the compiler, so invalid drafts are rejected at the authoring boundary with
field-addressable messages.

## Builder UI status

The DocType Builder mirrors Frappe's real 10-tab layout:

```text
Form         -> compiled layout preview (tabs/sections/columns)
Permissions  -> DocPerm grid + API exposure fields
Naming       -> identity/business naming strategy + title/image field
Settings     -> identity, appearance, behavior, sorting & views
Fields       -> DocField detail-card line-item rows (gear/pencil editor)
Actions      -> DocAction grid
Links        -> DocLink grid
States       -> DocState grid
Web View     -> DocView grid
Connections  -> storage, versions, lifecycle + indexes/constraints grids
```

Fields load from the installed database metadata via `MetaService` →
`CompiledMetaBundle`, so every selected DocType reads its real field set from
`__DocType` / `__DocField` rather than a hard-coded list.
