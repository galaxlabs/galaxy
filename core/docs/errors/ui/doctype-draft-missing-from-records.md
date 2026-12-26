# Error: DocType Draft Missing From Records

## Area

UI

## Symptom

A newly created `Test` DocType did not appear in Records, and no delete option was
available. Studio, resource API, and Records requests returned `404`.

## Root Cause

The live database contained two validated `Test` draft revisions but no installed
`__DocType`, no physical `tabTest`, and no preview or activation audit event.
Records correctly lists active operational definitions only, but Galaxy had no
draft catalog, resume action, or safe draft deletion action.

## Fix Applied

- Added an Administrator draft catalog to Records.
- Added resume links for unactivated drafts.
- Added CSRF-protected draft deletion that marks the draft `rejected` and retains
  governance history.
- Redirect activation to the installed DocType definition instead of assuming a
  new business record is valid.
- Blocked installed metadata deletion through the generic resource API.

Installed DocType deletion remains unavailable because it requires dependency
analysis and a Class C `drop_table` migration, which the planner does not yet
support.

## Verification

- Draft appears in the Records draft catalog.
- Draft resumes by immutable draft ID.
- Delete without CSRF is rejected.
- Delete marks the draft rejected and writes an audit event.
- Activation persists metadata and makes a normal parent/table DocType visible.
- Generic DocType deletion returns `403` with the Class C explanation.

## Prevention

Creation UI must distinguish draft, previewed, and activated states. Any durable
but inactive entity must have a visible catalog and recovery path. Destructive
metadata operations must never reuse generic document deletion.
