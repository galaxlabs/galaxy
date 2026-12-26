# Source Crosswalk and Compaction Map

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** TRACEABILITY / REFERENCE  
**Reconciled:** 2026-08-10  

This document shows how the old 95+ architecture files are absorbed into V4. A source may map to more than one V4 document.
## Master-source grouping

- `01-PRODUCT-SCOPE-PRINCIPLES.md` <- old documents `01, 02, 03, 04, 21, 29, 30`
- `02-ARCHITECTURE-RUNTIME-SURFACES.md` <- old documents `05, 07, 11, 25, 41`
- `03-BOOTSTRAP-SITES-APPS-CAPABILITIES.md` <- old documents `06, 19, 33, 39, 50, 74, 83, 84, 85, 86, 87, 88, 89, 90, 92`
- `04-METADATA-DOCTYPE-FIELD-ENGINE.md` <- old documents `06, 23, 34, 35`
- `05-COMPILER-CUSTOMIZATION-FIXTURES-SETTINGS.md` <- old documents `16, 32, 36, 43, 49`
- `06-DATABASE-QUERY-TENANCY.md` <- old documents `07, 08, 37, 40`
- `07-MIGRATIONS-APP-LIFECYCLE-RECOVERY.md` <- old documents `09, 24, 31, 38, 39, 71`
- `08-DOCUMENT-RUNTIME-WORKFLOW.md` <- old documents `10, 52`
- `09-IDENTITY-AUTH-SECURITY-SECRETS.md` <- old documents `14, 32, 41, 49`
- `10-PERMISSIONS-POLICY-AUDIT-RATE-LIMITS.md` <- old documents `15, 24, 42, 73`
- `11-API-INTEGRATIONS-SDK-CODEGEN.md` <- old documents `13, 19, 46, 91`
- `12-UI-DESK-STUDIO-PORTAL-WEBSITE-THEMES.md` <- old documents `11, 12, 44, 45, 66, 68`
- `13-FILES-SEARCH-JOBS-EVENTS-REALTIME.md` <- old documents `17, 18, 47, 48, 57, 58`
- `14-REPORTS-PRINT-IMPORT-NOTIFICATIONS.md` <- old documents `53, 54, 55, 56`
- `15-AUTOMATION-BOTS-AI.md` <- old documents `26, 59, 60, 61`
- `16-MARKETPLACE-COMMERCE-PAYMENTS-BILLING.md` <- old documents `62, 63, 64, 70`
- `17-MOBILE-OFFLINE-I18N-COMPLIANCE-CMS.md` <- old documents `65, 66, 67, 68, 95`
- `18-CLOUD-DEPLOYMENT-NETWORK-SYNC-DR.md` <- old documents `25, 69, 71, 83, 84, 85, 93, 94, 95`
- `19-PERFORMANCE-CACHING-GO-FUTURE.md` <- old documents `27, 72`
- `20-TESTING-RELEASE-GOVERNANCE.md` <- old documents `20, 28, 51, 73, 74, 75, 76`
- `21-BUILD-ORDER-ROADMAP.md` <- old documents `22, 31, 51, 77, 78`
- `22-DECISION-REGISTER.md` <- old documents `29, 80, 82, 90`
- `23-GLOSSARY.md` <- old documents `79`
- `24-AGENT-IMPLEMENTATION-RULES.md` <- old documents `24, 29, 81`

## Special reconciliation sources

Also merged:

- `galaxy-foundation-part-1-core-metadata-migration-policy.md` -> metadata/migration/settings/security master docs;
- `galaxy-foundation-v2-complete-core-design.md` and R-series plans -> foundation/runtime/migration recovery contracts;
- `docs/document-service.md` -> `08-DOCUMENT-RUNTIME-WORKFLOW.md`;
- `project-state/*` -> replacement `project-state/*` only, not normative architecture;
- August V3 audit/reconciliation -> missing decisions and conflict cleanup;
- recovered FieldRule/UI theme/icon/user-world/Frappe-reference/Planet decisions -> relevant subject docs and reference files.

## Later 91–95 addenda

The uploaded ZIP snapshot contains the 91-file V2 pack through document 90. The current tree supplied in chat shows later files 91–95. V4 integrates their previously discussed design subjects rather than preserving them as another numbered addendum series:

```text
91 code generation / Prisma / Vercel -> 11 API/SDK/Codegen
92 package/capability distribution      -> 03 Bootstrap/Apps/Capabilities
93 environment/reachability             -> 18 Cloud/Network
94 firewall/port safety                 -> 18 Cloud/Network
95 local/cloud sync/conflict            -> 17 Mobile/Offline + 18 Cloud/Sync
```

Where the exact 91–95 file bodies were not present in the uploaded ZIP snapshot, V4 uses the prior project discussion/reconciliation material already captured for those decisions and does not claim verbatim reconstruction.

## Deliberately not copied into active authority

- V1/V2 duplicate packs;
- stale root progress claims;
- historical foundation audits as current defects;
- dependency README files under `node_modules`/cache;
- raw concatenated audit source as normative architecture.
