"""Immutable contracts for deterministic fixture synchronization."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


def freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: freeze(item) for key, item in value.items()})
    if isinstance(value, list | tuple):
        return tuple(freeze(item) for item in value)
    return value


def thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [thaw(item) for item in value]
    return value


@dataclass(frozen=True)
class FixtureItem:
    identity: Mapping[str, Any]
    values: Mapping[str, Any]
    item_hash: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "identity", freeze(self.identity))
        object.__setattr__(self, "values", freeze(self.values))


@dataclass(frozen=True)
class FixtureRule:
    doctype: str
    filters: Mapping[str, Any]
    fields: tuple[str, ...]
    identity_key: tuple[str, ...]
    sync_mode: str
    order: int
    include_children: bool
    items: tuple[FixtureItem, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "filters", freeze(self.filters))
        object.__setattr__(self, "fields", tuple(self.fields))
        object.__setattr__(self, "identity_key", tuple(self.identity_key))
        object.__setattr__(self, "items", tuple(self.items))


@dataclass(frozen=True)
class FixtureSet:
    schema_version: int
    name: str
    version: str
    rules: tuple[FixtureRule, ...]
    fixture_hash: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "rules", tuple(self.rules))


@dataclass(frozen=True)
class FixtureOperation:
    action: str
    rule_key: str
    doctype: str
    identity: Mapping[str, Any]
    item_hash: str | None = None
    current_hash: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "identity", freeze(self.identity))


@dataclass(frozen=True)
class FixturePlan:
    site_fingerprint: str
    application: str
    fixture_set: str
    fixture_version: str
    fixture_hash: str
    plan_hash: str
    operations: tuple[FixtureOperation, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "operations", tuple(self.operations))


@dataclass(frozen=True)
class FixtureSyncResult:
    sync_id: str
    plan_hash: str
    status: str
    created: int = 0
    updated: int = 0
    deleted: int = 0
    skipped: int = 0
    conflicts: int = 0
    error: str | None = None
