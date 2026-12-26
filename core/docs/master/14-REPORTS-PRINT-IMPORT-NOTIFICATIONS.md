# Reports, Print/PDF, Import/Export and Notifications

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Reports

Report definitions declare scope such as operational, submitted, posted, forecast, all-states or audit. Query/report execution passes through QueryService/PermissionService.

Raw SQL, if ever supported for trusted administrators/developers, is a separate high-risk capability with read-only restrictions, parameterization, row/time limits and audit. It is not the default report model.

## Charts/analytics

Charts consume permission-filtered report datasets. Visualization metadata must not alter data authorization.

## Print/PDF

Print metadata and templates render approved document/report data. Templates have a restricted context; arbitrary server execution is not a print feature.

PDF engines are providers/capabilities rather than hardwired kernel dependencies.

## Import

```text
upload/parse
-> map fields
-> validate
-> preview
-> dedupe/idempotency
-> apply via DocumentService
-> result/error artifact
```

Imports never bulk-insert around validation/permissions merely for speed.

## Export

Exports honor query, field masking, tenant and row permissions and can be asynchronous for large datasets.

## Notifications

A Notification definition selects event/trigger, recipients, template and channel. Email/SMS/WhatsApp/etc. are provider adapters using Managed Secret.

Delivery state and webhook/provider responses are auditable; provider adapters transport only and never own business workflow state.
