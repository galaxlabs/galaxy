# Galaxy Framework

Metadata-driven, local-first application framework. ERP, commerce, CRM, accounting and AI are apps built on top of it.

| Folder | Purpose | Pushed to git |
|---|---|---|
| `core/` | Galaxy V1 kernel (was `galaxy/Galaxy V1`). The base we build on. | yes |
| `services/platform-engine/` | Contracts, SDK, engine, host: outbox, jobs, audit, sessions, multi-site. | yes |
| `archive/` | Earlier work: `galaxy-legacy`, `gogal`, `erpgalaxy`, `galaxy-code`, `frappe-go`. Read-only reference. | yes (own nested .git dirs ignored) |
| `references/` | Frappe v16, bench, `ref-library` (frappe, erpnext, django, laravel, symfony). | **no** (`/references/` in .gitignore) |

Documentation: `docs/README.md`. See `PROJECT-MAP.md`, `REFERENCES.md`, `AGENTS.md`.
Old paths mentioned inside moved files (`E:\Projects\galaxy`, `E:\Projects\platform-engine`) are not rewritten.
