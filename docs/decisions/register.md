# Decision register
Status of each decision: Proposed until the owner approves. Source of truth for approval: the Claude Doc register; mirror here when approved.

| ID | Decision | Recommendation | Status |
|---|---|---|---|
| D-01 | Tenancy mode | Database-per-site default; shared/hybrid optional later | Proposed |
| D-02 | Database entry | Capability-based storage contract + conformance suite | Proposed |
| D-03 | Central ACID database | PostgreSQL first; MySQL after conformance | Proposed |
| D-04 | Ledger | ACID relational only, append-only, corrections by reversing entry | Proposed |
| D-05 | E2EE in chat | Chat is end-to-end encrypted (server cannot read). Deferred: chat is not a current priority; message envelope reserves an encryption field. Audit of chat is metadata only. | Approved (deferred) |
| D-06 | Audit design | Hash chain, insert-only role, external anchor | Proposed |
| D-07 | Event stream | DB outbox first, NATS/Kafka later | Proposed |
| D-08 | App order | Commerce, marketplace, CMS, social/chat | Proposed |
| D-09 | Kernel language | Python; SDKs for TypeScript/PHP | Proposed |
| D-10 | Site creation | Automatic via control plane and template site | Proposed |
| D-11 | Domain and TLS | Caddy/Traefik on-demand TLS | Proposed |
| D-12 | App install contract | Manifest, admin approval, on/off | Proposed |
| D-13 | Users and login | Per-site users, pluggable login, central account optional later | Proposed |

## Current priority (owner, 2026-11-09)
Core kernel and the UI designer/builder come first. Chat and social are later.

## Added 2026-11-13 (proposed, owner decision pending)
| ID | Decision | Recommendation | Status |
|---|---|---|---|
| D-14 | Scope | Every application shape in scope (business, platforms, tools, data, integration); operating systems, compilers, device firmware and games out (owner decided: no games) | Proposed |
| D-18 | Deploy target | Any Linux server with PostgreSQL and systemd; no single-cloud lock-in | Proposed |
| D-15 | Blockchain | Adapter, not kernel; first use = public anchor for audit hash | Proposed |
| D-16 | Component registry | In kernel, with versions, dependencies and tests | Proposed |
| D-17 | AI in apps | Drafts only; human approves every action; audited | Proposed |
| D-19 | Mobile target | Flutter for Android and iOS (owner approved 2026-11-13) | Approved |

## Video content
Idea only (owner, 2026-11-13). No project folder yet. Not in scope until defined.
