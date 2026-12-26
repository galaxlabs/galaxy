# Error: Stale server process missed new form context

## Area

UI / development

## Symptom

The live Desk route returned HTTP 500 after the template changed from
`galaxy-form-meta` to `galaxy-form-context`, although fresh integration-test
applications passed.

## Root Cause

The development server was started without reload. Jinja read the changed
template from disk while the long-running Python process still executed the old
route handler and did not provide the new context values.

## Fix Applied

The development process was restarted with the same site/server command. Form
JavaScript now also uses a file-modification-derived query version so browsers do
not reuse an obsolete inspection script after deployment.

## Verification

The live Module Def edit route returned HTTP 200. Headless Chromium initialized
`galaxy.cur_form`, returned the complete server-backed document, reported 9
authored and 11 standard fields, and loaded all eight child metadata models on
the DocType definition form.

## Prevention

Restart non-reloading development processes after Python context changes and
version browser assets whenever their runtime contract changes.
