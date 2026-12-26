# Error: Studio Activation Schema Contract Regression

## Area

test / migration / UI

## Symptom

Focused migration tests failed after generated document identity columns were globally changed to non-null and inline-unique while implementing new Studio DocType activation.

## Root Cause

The new parent/child Studio slice exposed weak generated child linkage, but globally strengthening legacy parent `id` and `name` columns also changed established migration risk classification and fixtures that intentionally insert empty rows for migration failure testing.

## Fix Applied

The change was narrowed to the child aggregate contract. Generated child linkage columns `parent_id`, `parent_doctype`, `parent_field`, and `idx` are non-null, and parent lookup columns are indexed. Existing parent identity migration semantics remain unchanged. Direct child CRUD is blocked so child records can only be written through `DocumentService` parent aggregates.

## Verification

```text
python -m pytest -q                         464 passed
focused migration/document/web suites      passed
targeted Ruff                              passed
JavaScript syntax checks                   passed
```

## Prevention

When hardening generated schema, separate new aggregate invariants from legacy table-wide identity behavior. Run migration risk and failure-record tests before expanding a compiler-level system-field change.
