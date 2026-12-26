# Task 01: UI Readability and Local Tailwind

**Status:** completed  
**Milestone:** immediate pre-F7 improvement  
**Created:** 2026-08-10  
**Completed:** 2026-08-10

## Objective

Improve Desk readability, hierarchy, responsive behavior, and control consistency using a pinned local Tailwind build while retaining Starlette, Jinja2, and vanilla JavaScript.

## Prerequisites

- Current 335-test baseline remains green.
- Confirm the local build mechanism and pin its version; generated CSS must be reproducible.

## Scope

- Introduce a local Tailwind source/build configuration and commit the generated runtime CSS.
- Refine dashboard, DocType list, record list, record form, child grid, Console, and login presentation.
- Preserve current metadata layout and `data-*`/ARIA hooks used by `desk-form.js` and tests.
- Add readable typography, spacing, focus, contrast, overflow, empty/error/loading, and mobile states.

## Explicit Non-Goals

- No Tailwind CDN.
- No React, Vue, HTMX, SPA, or runtime Node dependency.
- No service, API, metadata, migration, auth, or permission behavior changes.
- No Studio implementation.

## Affected Paths

- `galaxy/web/templates/base.html`
- `galaxy/web/templates/login.html`
- `galaxy/web/templates/desk/*.html`
- `galaxy/web/templates/console/*.html`
- `galaxy/static/site.css`
- `galaxy/static/desk-form.js` only for accessibility/readability behavior that CSS cannot provide
- local Tailwind config/input/build metadata added at repository root or under `galaxy/static/`
- `tests/test_web.py`, `tests/test_resource_api_live.py`, and focused UI tests

## Implementation Steps

1. Inventory template classes, behavior hooks, and current breakpoints.
2. Add a pinned local Tailwind build with content paths limited to Jinja/JS sources.
3. Define a small Galaxy token layer for color, type, spacing, radius, focus, and elevation.
4. Rework page shells, headings, tables, forms, tabs, actions, alerts, and child grids without changing route contracts.
5. Ensure horizontal tables and action groups remain usable below 700px.
6. Preserve semantic HTML and improve labels, focus order, tab keyboard behavior, and validation announcements.
7. Generate and commit the production CSS; document the exact rebuild command in this task's implementation change.

## Acceptance Tests

- Existing Desk/API tests remain green without selector weakening.
- Login, dashboard, lists, detail, new/edit, child grids, and Console render at desktop and mobile widths.
- Keyboard tabs, focus-visible states, validation summary, autocomplete, and row actions remain operable.
- No runtime request loads CSS or scripts from a CDN.
- Generated CSS can be rebuilt byte-for-byte from pinned local tooling.

## Completion Evidence

- `package.json` and lockfile version 3 pin both `tailwindcss` and `@tailwindcss/cli` exactly at 4.3.3. The production command is `npm run build:css`; Node is build-time-only.
- `galaxy/static/src/tailwind.css` imports Tailwind locally, scans only `galaxy/web/templates/**/*.html` and `galaxy/static/desk-form.js`, and defines the Galaxy font/color token layer.
- `galaxy/static/tailwind.css` is present as minified runtime output and identifies Tailwind 4.3.3. A local rebuild preserved SHA-256 `19167a79a2cd02c7b9fec74f41aef97719aaecaa323eb4c564d39e61c041f4f4` byte-for-byte.
- The 2026-08-12 shell/dashboard implementation expanded the scanned template utilities; the new reproducible generated CSS SHA-256 is `1dfa078e156ac68741668b9982f9487d8e685b9616d680b6f33eee60097dc44c`.
- The subsequent 2026-08-12 DocType/record list implementation produced SHA-256 `a2bbecbfc6ae526c4efbe209bc4f02b7a6fa7f7ec6b61e87563d8d0c99577ee9` from the same pinned build.
- The subsequent 2026-08-12 operational record-form implementation produced SHA-256 `561da84ed99018a70319f14878a8fbe4ca12645bb9dfcb8800ec72edac6202b9` from the same pinned build.
- The subsequent 2026-08-12 Studio/DocType Builder implementation produced SHA-256 `f9d04d1093b366c32236c895beb1c5cc9efbf98c590f2753812f28dbee0dd6b1` from the same pinned build.
- The subsequent 2026-08-12 login/authentication implementation produced SHA-256 `5a3a6dbd81cf79d739707c9d9be8841720c08ffcd40bacc01fe1f046924f8ae0` from the same pinned build.
- The subsequent 2026-08-12 Studio new-DocType/field-panel implementation produced SHA-256 `5440d2ae6b7468ffd49409821766d46018f2cea3f0e4a51a049d58625fc4240c` from the same pinned build.
- The live DocType record page loaded exactly one local stylesheet, `/static/tailwind.css`, and zero external stylesheets. Render tests reject CDN references.
- The redesigned base shell, record form, and control macros preserve `data-*`, tab, form, autocomplete, CSRF, and child-grid hooks while adding breadcrumb/summary/outline structure, explicit labels, focus styles, responsive actions, compact DocField inspection, a field-type legend, and advanced-property disclosure.
- `python -m compileall galaxy tests` passed.
- `python -m pytest tests/test_web.py tests/test_resource_api_live.py` passed: 21 tests in 52.93 seconds.
- The most recent `python -m pytest` run passed: 335 tests in 147.71 seconds.
- `python -m ruff check .` still reports the same 17 pre-existing findings documented in the verification baseline; no UI-task-specific Ruff regression was identified.

A real authenticated headless Chromium Playwright run on 2026-08-10 against `http://127.0.0.1:8081/records/DocType/DocType` verified the title `DocType - DocType - Galaxy`, Record summary, Identity and Metadata tabs, compact DocFields grid, 55 DocField child rows, and 55 advanced `details` elements. There was no document-level horizontal overflow at 1440x1000 or 390x844; mobile showed both tabs and all 55 rows.

Screenshots exist outside the workspace at `C:\Users\ABDULQ~1\AppData\Local\Temp\opencode\galaxy-v1-doctype-desktop.png` and `C:\Users\ABDULQ~1\AppData\Local\Temp\opencode\galaxy-v1-doctype-mobile.png`. They are evidence from this run, not committed visual-regression baselines; keyboard interaction and broader cross-browser coverage remain unverified.

## Verification Commands

```bash
python -m compileall galaxy tests
python -m pytest tests/test_web.py tests/test_resource_api_live.py
python -m pytest
python -m ruff check .
npm run build:css
```

## Security, Migration, and Deployment Impact

Security: maintain CSP-friendly local assets and do not introduce remote code.  
Migration: none.  
Deployment: generated CSS must ship in the Python package; Node/Tailwind tooling is build-time only.

## Rollback Notes

Revert template class changes, Tailwind source/config, and generated CSS together. No database or persisted-data rollback is required.
