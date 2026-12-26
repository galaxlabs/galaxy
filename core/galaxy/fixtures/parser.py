"""Strict, duplicate-safe parsing and canonical fixture serialization."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

from galaxy.fixtures.models import FixtureItem, FixtureRule, FixtureSet, thaw


class FixtureFormatError(ValueError):
    """A fixture file does not satisfy the versioned JSON contract."""


_SET_FIELDS = {"schema_version", "fixture_set", "version", "rules"}
_RULE_FIELDS = {
    "doctype", "filters", "fields", "identity_key", "sync_mode", "order",
    "include_children", "items",
}
_ITEM_FIELDS = {"identity", "values"}
_SYNC_MODES = {"merge", "create_only", "update_existing", "protected_replace"}


def canonical_json(value: Any, *, pretty: bool = False) -> str:
    value = thaw(value)
    kwargs = {
        "sort_keys": True,
        "ensure_ascii": True,
        "allow_nan": False,
        "default": _canonical_default,
    }
    if pretty:
        return json.dumps(value, indent=2, **kwargs) + "\n"
    return json.dumps(value, separators=(",", ":"), **kwargs)


def _canonical_default(value: Any) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    raise TypeError(f"unsupported canonical JSON value: {type(value).__name__}")


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FixtureFormatError(f"duplicate fixture key {key!r}")
        result[key] = value
    return result


def _exact(value: Any, expected: set[str], where: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise FixtureFormatError(f"{where} must be an object")
    unknown = set(value) - expected
    missing = expected - set(value)
    if unknown:
        raise FixtureFormatError(f"unknown {where} fields: {sorted(unknown)}")
    if missing:
        raise FixtureFormatError(f"missing {where} fields: {sorted(missing)}")
    return value


def _string(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value or value.strip() != value:
        raise FixtureFormatError(f"{where} must be a non-empty trimmed string")
    return value


def _strings(value: Any, where: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise FixtureFormatError(f"{where} must be a non-empty array")
    result = tuple(_string(item, where) for item in value)
    if len(result) != len(set(result)):
        raise FixtureFormatError(f"{where} contains duplicate values")
    return result


def _json_value(value: Any, where: str) -> None:
    try:
        canonical_json(value)
    except (TypeError, ValueError) as exc:
        raise FixtureFormatError(f"{where} contains a non-JSON value") from exc


def parse_fixture_text(text: str) -> FixtureSet:
    try:
        data = json.loads(text, object_pairs_hook=_object)
    except FixtureFormatError:
        raise
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise FixtureFormatError(f"invalid fixture JSON: {exc}") from exc
    data = _exact(data, _SET_FIELDS, "fixture set")
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise FixtureFormatError("schema_version must be integer 1")
    name = _string(data["fixture_set"], "fixture_set")
    version = _string(data["version"], "version")
    if not isinstance(data["rules"], list) or not data["rules"]:
        raise FixtureFormatError("rules must be a non-empty array")

    rules: list[FixtureRule] = []
    seen_orders: set[int] = set()
    for index, raw_rule in enumerate(data["rules"]):
        rule = _exact(raw_rule, _RULE_FIELDS, f"rule {index}")
        doctype = _string(rule["doctype"], f"rule {index}.doctype")
        if not isinstance(rule["filters"], dict):
            raise FixtureFormatError(f"rule {index}.filters must be an object")
        _json_value(rule["filters"], f"rule {index}.filters")
        fields = _strings(rule["fields"], f"rule {index}.fields")
        identity_key = _strings(rule["identity_key"], f"rule {index}.identity_key")
        if not set(identity_key) <= set(fields):
            raise FixtureFormatError(f"rule {index}.identity_key must be included in fields")
        sync_mode = _string(rule["sync_mode"], f"rule {index}.sync_mode")
        if sync_mode not in _SYNC_MODES:
            raise FixtureFormatError(f"rule {index}.sync_mode is unknown")
        order = rule["order"]
        if type(order) is not int or order < 0 or order in seen_orders:
            raise FixtureFormatError("rule order must be a unique non-negative integer")
        seen_orders.add(order)
        if type(rule["include_children"]) is not bool:
            raise FixtureFormatError(f"rule {index}.include_children must be boolean")
        if not isinstance(rule["items"], list):
            raise FixtureFormatError(f"rule {index}.items must be an array")

        items: list[FixtureItem] = []
        identities: set[str] = set()
        for item_index, raw_item in enumerate(rule["items"]):
            item = _exact(raw_item, _ITEM_FIELDS, f"rule {index} item {item_index}")
            if not isinstance(item["identity"], dict) or set(item["identity"]) != set(identity_key):
                raise FixtureFormatError(
                    f"rule {index} item {item_index}.identity must contain exactly identity_key"
                )
            if not isinstance(item["values"], dict) or set(item["values"]) != set(fields):
                raise FixtureFormatError(
                    f"rule {index} item {item_index}.values must contain exactly fields"
                )
            for key in identity_key:
                if item["identity"][key] != item["values"][key]:
                    raise FixtureFormatError(
                        f"rule {index} item {item_index} identity differs from values"
                    )
            _json_value(item, f"rule {index} item {item_index}")
            identity_hash = canonical_hash(item["identity"])
            if identity_hash in identities:
                raise FixtureFormatError(f"rule {index} contains duplicate item identity")
            identities.add(identity_hash)
            items.append(FixtureItem(
                identity=item["identity"], values=item["values"],
                item_hash=canonical_hash(item["values"]),
            ))
        items.sort(key=lambda item: canonical_json(item.identity))
        rules.append(FixtureRule(
            doctype=doctype, filters=rule["filters"], fields=fields,
            identity_key=identity_key, sync_mode=sync_mode, order=order,
            include_children=rule["include_children"], items=tuple(items),
        ))
    rules.sort(key=lambda rule: (rule.order, rule.doctype))
    payload = fixture_set_payload(name, version, tuple(rules))
    return FixtureSet(1, name, version, tuple(rules), canonical_hash(payload))


def parse_fixture(path: str | Path) -> FixtureSet:
    try:
        return parse_fixture_text(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise FixtureFormatError(f"cannot read fixture {path}: {exc}") from exc


def fixture_set_payload(
    name: str, version: str, rules: tuple[FixtureRule, ...],
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "fixture_set": name,
        "version": version,
        "rules": [
            {
                "doctype": rule.doctype,
                "filters": thaw(rule.filters),
                "fields": list(rule.fields),
                "identity_key": list(rule.identity_key),
                "sync_mode": rule.sync_mode,
                "order": rule.order,
                "include_children": rule.include_children,
                "items": [
                    {"identity": thaw(item.identity), "values": thaw(item.values)}
                    for item in rule.items
                ],
            }
            for rule in sorted(rules, key=lambda item: (item.order, item.doctype))
        ],
    }


def dump_fixture(fixture_set: FixtureSet) -> str:
    return canonical_json(
        fixture_set_payload(fixture_set.name, fixture_set.version, fixture_set.rules),
        pretty=True,
    )
