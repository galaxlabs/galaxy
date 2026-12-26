# Task 07: Attachments and Storage Hardening

**Status:** blocked-by-prerequisite  
**Milestone:** F8 hardening  
**Created:** 2026-08-10

## Objective

Replace Attach/Attach Image text placeholders with a secure file metadata and storage lifecycle usable by Desk, API, Website, and future Portal paths.

## Prerequisites

- Tenant and permission context enforced.
- Public/private asset and route boundaries from F8 established.

## Scope

- Define File metadata, storage adapter contract, content hash, ownership, privacy, and document attachment links.
- Implement bounded streaming upload, authorized download, detach/delete policy, and orphan handling.
- Add Desk controls and API contracts for Attach/Attach Image.
- Separate public immutable assets from user/private attachments.
- Add local storage conformance and adapter test contract.

## Explicit Non-Goals

- No OCR, AI extraction, image editing, or decentralized storage.
- No direct filesystem path supplied by clients.
- No public URL for private files.
- No antivirus product integration unless separately approved; leave a scan-state hook.

## Affected Paths

- new file/storage package under `galaxy/`
- `galaxy/core/metadata.py`, `galaxy/bootstrap/kernel.py`
- `galaxy/web/resource_api.py`, `galaxy/web/__init__.py`
- `galaxy/web/templates/desk/_controls.html`, `galaxy/static/desk-form.js`
- `galaxy/document/`
- file/storage/API/Desk tests under `tests/`

## Implementation Steps

1. Define File record and storage key contracts without exposing physical paths.
2. Implement local adapter with root confinement, atomic writes, hashes, size/type limits, and private defaults.
3. Add upload/download/delete endpoints with CSRF, authorization, tenant scope, and rate limits.
4. Bind attachment references to documents transactionally or through recoverable pending state.
5. Add Desk upload/progress/error controls and image preview only for authorized content.
6. Add cleanup/reconciliation for abandoned uploads and missing blobs.
7. Test traversal, MIME spoofing assumptions, duplicate content, unauthorized access, and tenant crossover.

## Acceptance Tests

- Authorized users upload and attach within configured limits.
- Private files cannot be fetched anonymously or across tenant/site boundaries.
- Client filenames never determine storage paths.
- Document deletion/detach follows explicit retention policy.
- Missing/corrupt blobs are reported by doctor/reconciliation.

## Verification Commands

```bash
python -m pytest tests -k "file or attach or storage"
python -m pytest tests/test_resource_api_live.py tests/test_web.py
python -m compileall galaxy tests
python -m ruff check .
python -m pytest
```

## Security, Migration, and Deployment Impact

Security: untrusted binary input, authorization, quota, and path confinement are primary controls.  
Migration: adds File/attachment metadata and indexes.  
Deployment: requires durable storage, backup/restore, size limits, and shared adapter configuration for multiple workers.

## Rollback Notes

Disable new upload routes and preserve File records/blobs. Keep authorized download available during rollback when compatible; never bulk-delete blobs automatically.
