"""Pure fixture parser, immutability, and canonical hash tests."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError

import pytest
from galaxy.fixtures import FixtureFormatError, dump_fixture, parse_fixture_text


def fixture_data() -> dict:
    return {
        "schema_version": 1,
        "fixture_set": "base",
        "version": "1",
        "rules": [{
            "doctype": "Fixture Demo",
            "filters": {"enabled": True},
            "fields": ["name", "label", "enabled"],
            "identity_key": ["name"],
            "sync_mode": "merge",
            "order": 10,
            "include_children": False,
            "items": [
                {
                    "identity": {"name": "beta"},
                    "values": {"name": "beta", "label": "Beta", "enabled": True},
                },
                {
                    "identity": {"name": "alpha"},
                    "values": {"name": "alpha", "label": "Alpha", "enabled": True},
                },
            ],
        }],
    }


def test_parser_is_canonical_deeply_immutable_and_stably_ordered():
    data = fixture_data()
    first = parse_fixture_text(json.dumps(data, indent=2))
    second = parse_fixture_text(json.dumps(dict(reversed(list(data.items())))))
    assert first == second
    assert first.fixture_hash == second.fixture_hash
    assert [item.identity["name"] for item in first.rules[0].items] == ["alpha", "beta"]
    assert dump_fixture(first) == dump_fixture(second)
    with pytest.raises(FrozenInstanceError):
        first.name = "changed"
    with pytest.raises(TypeError):
        first.rules[0].items[0].values["label"] = "changed"


@pytest.mark.parametrize(
    "text,match",
    [
        ('{"schema_version":1,"schema_version":1}', "duplicate fixture key"),
        (json.dumps({**fixture_data(), "unknown": True}), "unknown fixture set fields"),
        (
            json.dumps({
                **fixture_data(),
                "rules": [{**fixture_data()["rules"][0], "unknown": True}],
            }),
            "unknown rule 0 fields",
        ),
    ],
)
def test_parser_rejects_duplicate_and_unknown_fields(text, match):
    with pytest.raises(FixtureFormatError, match=match):
        parse_fixture_text(text)


def test_parser_rejects_duplicate_identity_and_item_shape_drift():
    data = fixture_data()
    data["rules"][0]["items"][1] = data["rules"][0]["items"][0]
    with pytest.raises(FixtureFormatError, match="duplicate item identity"):
        parse_fixture_text(json.dumps(data))

    data = fixture_data()
    data["rules"][0]["items"][0]["values"]["extra"] = "not declared"
    with pytest.raises(FixtureFormatError, match="exactly fields"):
        parse_fixture_text(json.dumps(data))
