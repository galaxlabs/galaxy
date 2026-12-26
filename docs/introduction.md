# Introduction
Status: Designed

Galaxy is a metadata-driven, local-first application framework. You describe your data and rules as metadata (DocTypes); the kernel gives you storage, permissions, audit, API and UI. Business systems (commerce, marketplace, CMS, ERP/CRM, social, chat) are **apps** installed on a **site**.

## What the kernel guarantees
1. Metadata is the single source of truth (MetaService is the only gateway).
2. Database structure changes only through MigrationService.
3. Writes go through DocumentService; authorization through PermissionService.
4. Storage is chosen by capability, never hard-wired to one database.
5. Everything is audited by the kernel; an app cannot switch audit off.
6. Sites are isolated; apps interact only through declared contracts.

## What the kernel does not do
Orders, posts, messages and pages belong to apps. Feed ranking, like counters and spam rules are app decisions.

## Order of building
Commerce and accounting first, then marketplace, then CMS/multi-website, then social and chat (decision D-08).
