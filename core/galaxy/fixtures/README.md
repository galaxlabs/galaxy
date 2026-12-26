# Fixture Repository Scope

This package is the transitional F6 fixture repository. It uses `MetaService`
for compiled metadata and performs narrowly scoped PostgreSQL reads and writes
because Galaxy V1 does not yet provide `DocumentService`.

The repository supports only non-child, table-backed deployment configuration.
It rejects `include_children`, sensitive fields, secret/auth/history data, and
business transaction or ledger kinds. When `DocumentService` exists, fixture
writes should move behind it so lifecycle, permission, and child-document rules
have one implementation; the immutable fixture contracts and plan hashes can
remain the service boundary.

Fixture files selected by `app.json.fixture_sets` must be JSON files beneath
the app's `fixtures/` directory. The parser accepts only this exact v1 envelope:

```json
{
  "schema_version": 1,
  "fixture_set": "base",
  "version": "1",
  "rules": [
    {
      "doctype": "Role",
      "filters": {"enabled": true},
      "fields": ["name", "label", "enabled"],
      "identity_key": ["name"],
      "sync_mode": "merge",
      "order": 10,
      "include_children": false,
      "items": [
        {
          "identity": {"name": "Support Agent"},
          "values": {"name": "Support Agent", "label": "Support Agent", "enabled": true}
        }
      ]
    }
  ]
}
```
