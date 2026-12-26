# Files, Storage, Search, Jobs, Events and Realtime

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Files

FileService owns attachment metadata, authorization, public/private visibility, hashing, upload/download/delete, storage namespace and audit.

Storage providers are adapters: local filesystem first, object storage/cloud later.

Private files must never become public merely because a URL is guessable. Remote storage may use short-lived signed access after permission checks.

## Upload security

Policies cover size, media/content type, extension, malware scanning when configured, filename normalization, traversal protection and tenant/site namespace.

## Search

Start with database-backed search and explicit indexes. External/vector search providers are optional capabilities and receive authorized/indexable data through events—not direct uncontrolled table scanning.

## Jobs

JobService persists executable work with idempotency, retry/backoff, schedule/priority and principal/site/tenant context.

## Events and outbox

Transactional outbox guarantees that durable business changes can emit reliable events without publishing before commit. Consumers call services under reconstructed policy context.

## Realtime

WebSocket/SSE/push infrastructure transports authorized events, presence and notifications. Realtime transport never creates an authorization bypass around normal resource access.
