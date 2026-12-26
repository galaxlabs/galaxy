# AGENT START HERE — Galaxy Framework (Clean Baseline)

**Last updated:** 2026-12-26  
**Single clean codebase:** This repository (`galaxlabs/galaxy-framework`).  
**Old reference folder (do NOT edit or push):** `E:\Projects\galaxy-framework\` (kept locally as archive/reference only).  
**Latest session handoff:** See `docs/memory/SESSION_HANDOFF_2026-12-26.md` and `docs/memory/session-status-2026-12-26.md` for full cross-project context and pending decisions.

## 1. Repository Map (All Verified 2026-12-26)

| Repo | Visibility | Language / Role | Status |
|---|---|---|---|
| `galaxlabs/galaxy-framework` | Private | Python 3.11+ / PostgreSQL (**this repo**) | **ACTIVE clean V1 kernel baseline** (~480 tests) |
| `galaxlabs/platform-engine` | Private | Python / SQLite-first (PG adapter ready) | Live preview (`platform.galaxydigilabs.com`); source of sessions, audit, outbox events, jobs, feature flags, app registry, `apps/social` |
| `galaxlabs/turath_library` | Private | Frappe app (Python) | 8 DocTypes + taxonomy/sync services (`turath.digigalaxy.cloud`) |
| `galaxlabs/gogal-studio` | Public | **Go** | Keep dedicated to the **Go + Flutter Chat App** track (do NOT merge into Python kernel) |
| `galaxlabs/galaxy` | Public | Python + Go | Superseded mid-2026 draft (archive) |
| `galaxlabs/galaxy-legacy` | Private | Python (ERPNext v16 beta fork) | Archive/reference only |

## 2. Three-Track Architecture

1. **Track 1 — Galaxy Framework (this repo, Python):**
   - Keep `core/` V1 invariants strictly intact (`MetaService`, `MigrationService`, `DocumentService`, `PermissionService`).
   - Incrementally bring `galaxlabs/platform-engine` capabilities (`identity`/sessions, `audit`, `events` outbox, `jobs`, `configuration`/flags, `registry`/capability grants, `apps/social`) behind V1 invariants.
2. **Track 2 — Maktaba Ilmia / Global Digital Academy:**
   - Currently built on Frappe (`dev-b` + `turath_library`) with a **separate Python AI/RAG/Qdrant service** so it can later plug into Galaxy Framework without rewriting AI logic.
   - See `docs/memory/global-digital-academy-master-plan.md`.
3. **Track 3 — Chat App (Go + Flutter + Gogal Studio):**
   - Separate product ecosystem using `libsignal`/`OpenMLS` E2EE, NATS/Redis, MinIO, Temporal, LiveKit.
   - Connects to other apps via Bot API / Channels / Webhooks.
   - See `docs/memory/framework-and-chat-memory.md`.

## 3. Recommended First Engineering Steps (In Order)

1. Fix missing declared dependencies in `core/pyproject.toml` (`pydantic`, `python-multipart`, `httpx`).
2. Re-run `core/tests` baseline and confirm all tests pass.
3. Propose and execute the `platform-engine` merge slice-by-slice behind V1 invariants:
   - Persistent sessions & ordinary-user authorization
   - Append-only hash-chained audit (`D-06`)
   - Transactional DB outbox events (`D-07`) & jobs queue
   - App registry / capability grants (`D-12`, `D-16`)
4. Build missing Studio visual designers (form layout, list/report, permission matrix, workflow).
5. Build Linux & Windows installer + `doctor` command.

## 4. Non-Negotiable Rules

- Never connect to, deploy to, or modify any server without explicit owner approval for that step.
- Never commit secrets, API keys, passwords, SSH keys, or server IPs. See canonical global `C:/Users/Abdul Quddos/.agents/AGENTS.md`.
- Never touch `/opt/platform-engine`, Frappe/Bench, or other live sites without approval.
- Clean-room rule: never copy code from `archive/` or external reference repos; read for patterns only.
- Read `docs/decisions/register.md`, `PROJECT-MAP.md`, and `docs/memory/framework-and-chat-memory.md` before proposing architecture changes.
