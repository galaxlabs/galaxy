# Reference — Lessons from Existing Frameworks

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** REFERENCE  
**Reconciled:** 2026-08-10  


This is a comparison/reference document only. Galaxy does not copy another framework's implementation or field counts as a requirement.

## Frappe

Strong lessons: metadata-driven DocTypes, self-describing metadata, Desk generation, custom fields/property overlays, app packages, site model and migrations. Guardrails: avoid hidden metadata/schema sync paths, avoid UI-only security, and keep customizations upgrade-safe.

## Django

Strong lessons: mature Python packaging, security defaults, admin productivity, clear request/middleware concepts. Galaxy remains metadata-first rather than Python-model-class-first.

## Laravel/Symfony

Strong lessons: developer ergonomics, service/container patterns, CLI/generator expectations, middleware/policy discipline and package ecosystems. Galaxy uses generators as projections rather than its schema authority.

## Odoo/Tryton

Strong lessons: modular business applications, extensible models and domain packs. Galaxy keeps business domains outside the kernel.

## Supabase/PocketBase-style systems

Strong lessons: approachable API/backend experience. Galaxy additionally requires explicit metadata/migration/permission/app contracts for business-platform extensibility.
