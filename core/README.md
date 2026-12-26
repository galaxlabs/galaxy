# Galaxy Framework — Canonical Documentation V4.1

This folder is a **complete replacement documentation structure** for `Galaxy V1`.

It recompiles and reorganizes the uploaded Galaxy V1 ZIP, the 91-file V2 master pack, the verified `project-state` snapshot, the later 91–95 design addenda shown in the current project tree, and the missing decisions recovered during the August 2026 reconciliation.

## Documentation authority

Use the repository in this order:

```text
docs/master/       = what Galaxy is designed to become
project-state/     = what Galaxy actually implements now
docs/reference/    = external-framework lessons and comparison baselines
docs/audit/        = reviews/reconciliation evidence; not architecture authority
docs/archive/      = superseded/historical material; never implementation authority
docs/incidents/    = solved production/development incidents and regression notes
galaxy/             = runtime source code
tests/              = executable evidence
```

The most important rule is:

> **Target architecture and verified implementation state are intentionally separate.**

A feature appearing in `docs/master` does not mean it is implemented. A feature is considered implemented only when `project-state` and tests say so.

## Start here

1. `docs/master/00-MASTER-SPEC.md`
2. `docs/master/21-BUILD-ORDER-ROADMAP.md`
3. `docs/master/22-DECISION-REGISTER.md`
4. `docs/master/24-AGENT-IMPLEMENTATION-RULES.md`
5. `project-state/01-CURRENT-STATE.md`
6. `project-state/06-NEXT-ACTIONS.md`

## Why V4.1 exists

The old corpus had more than 90 active architecture files, an 83-file V1 master pack, a 91-file V2 pack, later addenda, foundation-era specifications, audits, and a current-state folder. That material was valuable but too easy to misread as multiple competing truths.

V4.1 compacts the normative architecture into **25 master documents**, plus reference and current-state documents. The old material should remain in Git history or a clearly marked archive, not alongside the active specification.

See `APPLY-V4.1.md` and `PROJECT-STRUCTURE.md` before replacing your repository documentation.

## Standalone files shown beside the ZIP

Any individual `.md` download links supplied with this pack are **convenience copies/previews of files that are already inside the ZIP**. They are not a second documentation system and do not need to be copied separately if you use the ZIP. The ZIP is the complete replacement artifact.
