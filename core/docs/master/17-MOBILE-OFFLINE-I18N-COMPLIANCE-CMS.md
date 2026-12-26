# Mobile, Offline Sync, Internationalization, Compliance and CMS

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Stable mobile API first

Native/mobile apps use versioned APIs/SDKs, never browser-only Desk operations.

## Offline sync

Offline support is record/change based with stable IDs, revisions and conflict policy. Supported patterns include one-way sync, bidirectional document sync and explicit backup/restore.

Direct database replication is an advanced infrastructure feature, not the default “offline sync” solution.

## Conflict policy

Strategies may include server-wins, client-wins for approved fields, newest-revision under bounded rules, manual merge or application-defined conflict resolver. Conflicts are explicit/auditable.

## Internationalization

Framework services cover locale, translations, date/time/number/currency formatting, metadata labels, pluralization and LTR/RTL direction. Theme/layout systems must be RTL-capable.

## Country compliance packs

Country/tax/legal rules are versioned apps/policy packs. They may constrain fields, validations, documents, reports and outputs without making Core country-specific.

## CMS/SEO/public forms

Website content, SEO metadata, sitemap, redirects and public forms use Website/Permission/File services. Public forms are rate-limited, validated, CSRF/bot-protected as appropriate, and cannot invoke arbitrary document writes.
