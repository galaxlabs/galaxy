# Automation, Bots and AI Agent Governance

**Documentation generation:** Galaxy Architecture V4.1  
**Status:** ACTIVE  
**Authority:** NORMATIVE TARGET  
**Reconciled:** 2026-08-10  


## Automation engine

Metadata-defined workflows connect explicit triggers to nodes/actions. Node categories can include document, condition, wait, integration, notification, job, transform and approved script/tool nodes.

Every node declares input/output schema, permissions, timeout/retry/idempotency characteristics and side-effect class.

## Server scripts

Server Scripts remain independently disabled by default. Trusted self-hosted execution requires explicit enablement and sandbox/isolation policy. Shared cloud must not expose arbitrary Python execution before a credible sandbox exists.

## Bots

A bot is a principal with bounded scopes, channels, commands/tools and audit history. Bots do not inherit Administrator implicitly.

## AI agents

AI is never authority. Agent definitions use a Tool Registry with explicit scopes. High-impact actions require the same permission, step-up, approval and audit rules as human-triggered operations.

The AI layer may suggest metadata, migrations, fields, reports or actions, but authoritative changes still flow through Metadata/App/Migration/Document services.
