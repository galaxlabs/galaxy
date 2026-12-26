# Agent Implementation Rules

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE IMPLEMENTATION RULES  
**Reconciled:** 2026-08-10  


## Mandatory reading before code

Read, in order:

```text
00-MASTER-SPEC.md
21-BUILD-ORDER-ROADMAP.md
22-DECISION-REGISTER.md
this file
../../project-state/01-CURRENT-STATE.md
../../project-state/06-NEXT-ACTIONS.md
```

Then load the specialist master document for the current task.

## Source priority

```text
1. current user instruction
2. locked decision register
3. specialist master contract
4. master spec/build order
5. verified project-state and tests for what exists now
6. reference/audit/archive only for context
```

Archive/audit documents never override active master decisions.

## Change discipline

- one bounded task at a time;
- no business-pack features while foundation gates are incomplete;
- no schema mutation outside MigrationService;
- no metadata bypass around MetaService/Compiler;
- no document writes around DocumentService;
- no query path around PermissionService/tenant policy;
- no secrets in ordinary fields/logs/fixtures/generated public code;
- no arbitrary web shell/Python/SQL console;
- no hidden Developer Mode escalation;
- no new major dependency without a declared capability/justification.

## DocType UI projection discipline

- Never render the complete DocType/DocField authoring schema in a normal business document form.
- Desk/Portal/Website operational forms use only the selected compiled view/layout plus FieldRule and PermissionService results.
- Studio/DocType Editor/Builder uses the complete metadata-authoring projection.
- Builder-visible does not mean editable: immutable/source-owned/system properties stay protected.
- Do not implement two metadata loaders for these modes; both must consume MetaService/CompiledMetaBundle.

## Migration discipline

Every schema-affecting change requires desired-schema compilation, deterministic preview, risk class, plan hash/staleness checks, locking, verification, Migration Record and recovery implications.

## Security discipline

Default deny. Treat tenant isolation and field masking as server responsibilities. High-impact operations may require step-up/approval. Never make browser UI controls the security boundary.

## Testing discipline

Before calling a task complete:

```text
compile/lint as applicable
unit tests
live integration/conformance tests for the affected provider/dialect
negative security/isolation tests where relevant
doctor/status checks where relevant
project-state update with exact evidence
```

## Documentation discipline

Do not create new architecture packs. Update the existing V4 subject file, decision register when locked, build order when ordering changes, and project-state after implementation.
