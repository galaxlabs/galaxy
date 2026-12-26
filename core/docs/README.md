# Galaxy Documentation Map

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** DOCUMENTATION ROUTER  
**Reconciled:** 2026-08-10  


## Active sections

| Path | Purpose | Can prove implementation? |
|---|---|---|
| `master/` | Canonical target architecture and locked design contracts | No |
| `reference/` | Lessons and external-framework comparison baselines | No |
| `audit/` | Audit/reconciliation results | No |
| `archive/` | Superseded/historical docs | No |
| `incidents/` | Root-cause/fix/regression notes | Only for the specific incident |
| `../project-state/` | Verified current implementation state | Yes, when backed by tests/evidence |

## Status vocabulary

Every active document should use one of:

```text
NORMATIVE TARGET
VERIFIED CURRENT STATE
REFERENCE
AUDIT
HISTORICAL
SUPERSEDED
```

## Editing rule

Do not create a new numbered architecture document for every discussion.

```text
new decision
  -> update the existing subject master document
  -> update 22-DECISION-REGISTER.md if locked
  -> update 00-MASTER-SPEC.md if globally important
  -> update 21-BUILD-ORDER-ROADMAP.md if ordering changes
```

After code changes:

```text
implementation
  -> tests/evidence
  -> project-state update
  -> task completion/change-log entry
```
