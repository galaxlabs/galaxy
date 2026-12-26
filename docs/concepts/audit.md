# Audit
Status: Designed (D-06); basic append-only audit Prototype in platform-engine; V1 audit is not persistent yet

Audit is part of the kernel, not an app feature.
1. **Append-only**: the audit database role can only INSERT.
2. **Hash chain**: each entry stores the hash of the previous one, per site, so any edit or deletion is detectable.
3. **External anchor**: the latest chain hash is periodically written to separate write-once storage so even a database admin cannot rewrite history silently.
4. **What is recorded**: who (user/app/system), from where (IP/device), when, which site, what changed (before/after for metadata and permissions), and reads of sensitive data.
5. **What is never recorded**: passwords, card numbers, and message text of end-to-end encrypted chats (only references and hashes).
6. **Verification job**: a scheduled task re-computes the chain and alerts on mismatch.
Chat (D-05, approved, deferred): chats are end-to-end encrypted, so audit records metadata only (who, when, size, references), never message text.
