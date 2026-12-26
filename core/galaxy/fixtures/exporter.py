"""Dynamic per-app fixture exporter producing canonical Galaxy v1 envelopes.

Learns from Frappe's `fixtures_export.py` and `erpmax/utils/fixtures.py` patterns
while adding strict volatile-field stripping and secret-field rejection so
exported fixtures stay clean in git and never leak credentials.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
import json
from pathlib import Path
from typing import Any

from galaxy.fixtures.parser import FixtureFormatError, canonical_json, parse_fixture_text

VOLATILE_FIELDS: frozenset[str] = frozenset({
    "creation",
    "created_at",
    "created_by",
    "modified",
    "modified_by",
    "updated_at",
    "updated_by",
    "owner",
    "idx",
    "docstatus",
    "_user_tags",
    "_comments",
    "_assign",
    "_liked_by",
})

SENSITIVE_FIELD_SUBSTRINGS: tuple[str, ...] = (
    "password",
    "secret",
    "api_key",
    "apikey",
    "access_token",
    "refresh_token",
    "private_key",
    "auth_token",
)


class FixtureExportError(ValueError):
    """Raised when fixture export violates safety or schema rules."""


def is_sensitive_field(fieldname: str) -> bool:
    """Return True if a fieldname likely stores credentials or secrets."""
    lowered = fieldname.strip().lower()
    return any(marker in lowered for marker in SENSITIVE_FIELD_SUBSTRINGS)


def strip_volatile_fields(record: Mapping[str, Any]) -> dict[str, Any]:
    """Remove volatile timestamp/owner/ordering metadata from a record."""
    return {
        key: value
        for key, value in record.items()
        if key not in VOLATILE_FIELDS
    }


def _sanitize_record(
    record: Mapping[str, Any],
    *,
    allowed_fields: Sequence[str] | None = None,
    doctype: str,
) -> dict[str, Any]:
    cleaned = strip_volatile_fields(record)
    for fieldname in cleaned:
        if is_sensitive_field(fieldname):
            raise FixtureExportError(
                f"Refusing to export sensitive field {fieldname!r} on DocType {doctype!r}"
            )
    if allowed_fields is not None:
        cleaned = {k: cleaned[k] for k in allowed_fields if k in cleaned}
    return cleaned


def build_fixture_rule(
    *,
    doctype: str,
    records: Iterable[Mapping[str, Any]],
    identity_key: Sequence[str],
    fields: Sequence[str] | None = None,
    filters: Mapping[str, Any] | None = None,
    sync_mode: str = "merge",
    order: int = 10,
) -> dict[str, Any]:
    """Build one validated Galaxy v1 fixture rule from raw records."""
    if not identity_key:
        raise FixtureExportError("identity_key must contain at least one field")
    for key_field in identity_key:
        if is_sensitive_field(key_field):
            raise FixtureExportError(
                f"identity_key field {key_field!r} cannot be sensitive"
            )

    raw_list = list(records)
    if fields is None:
        inferred: list[str] = []
        for rec in raw_list:
            for key in strip_volatile_fields(rec):
                if key not in inferred:
                    inferred.append(key)
        selected_fields = sorted(inferred)
    else:
        selected_fields = list(fields)

    for fname in selected_fields:
        if is_sensitive_field(fname):
            raise FixtureExportError(
                f"Refusing to export sensitive field {fname!r} on DocType {doctype!r}"
            )

    items: list[dict[str, Any]] = []
    for rec in raw_list:
        sanitized = _sanitize_record(rec, allowed_fields=selected_fields, doctype=doctype)
        missing_keys = [k for k in identity_key if k not in sanitized]
        if missing_keys:
            raise FixtureExportError(
                f"Record for {doctype!r} missing identity_key field(s): {missing_keys}"
            )
        identity = {k: sanitized[k] for k in identity_key}
        items.append({"identity": identity, "values": sanitized})

    # Stable deterministic order by canonical identity JSON
    items.sort(key=lambda item: canonical_json(item["identity"]))

    return {
        "doctype": doctype,
        "filters": dict(filters or {}),
        "fields": selected_fields,
        "identity_key": list(identity_key),
        "sync_mode": sync_mode,
        "order": int(order),
        "include_children": False,
        "items": items,
    }


def build_fixture_envelope(
    *,
    fixture_set: str,
    rules: Sequence[Mapping[str, Any]],
    version: str = "1",
) -> dict[str, Any]:
    """Assemble and validate a complete Galaxy v1 fixture envelope."""
    envelope = {
        "schema_version": 1,
        "fixture_set": fixture_set,
        "version": str(version),
        "rules": list(rules),
    }
    text = canonical_json(envelope, pretty=True)
    # Round-trip validate against the canonical Galaxy parser
    try:
        parse_fixture_text(text)
    except FixtureFormatError as exc:
        raise FixtureExportError(f"Generated fixture failed validation: {exc}") from exc
    return envelope


def export_app_fixtures_to_dir(
    *,
    app_dir: Path,
    fixture_set: str,
    rules: Sequence[Mapping[str, Any]],
    version: str = "1",
) -> dict[str, Any]:
    """Write `<app_dir>/fixtures/<fixture_set>.json` and update `export_summary.json`."""
    envelope = build_fixture_envelope(
        fixture_set=fixture_set,
        rules=rules,
        version=version,
    )
    fixtures_dir = Path(app_dir) / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)

    fixture_path = fixtures_dir / f"{fixture_set}.json"
    fixture_path.write_text(canonical_json(envelope, pretty=True), encoding="utf-8")

    summary = {
        "fixture_set": fixture_set,
        "version": str(version),
        "file": fixture_path.name,
        "rule_count": len(rules),
        "total_items": sum(len(r.get("items", [])) for r in rules),
        "doctypes": [r["doctype"] for r in rules],
    }
    summary_path = fixtures_dir / "export_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary
