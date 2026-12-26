"""Immutable public contracts for the document runtime."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


def freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({key: freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(freeze(item) for item in value)
    if isinstance(value, set):
        return frozenset(freeze(item) for item in value)
    return value


def thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [thaw(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return [thaw(item) for item in sorted(value, key=str)]
    return value


@dataclass(frozen=True)
class DocumentContext:
    site: str
    fingerprint: str
    principal: str | None = None
    tenant: str | None = None
    roles: tuple[str, ...] = ()
    locale: str | None = None
    timezone: str | None = None
    environment: str | None = None
    request_id: str | None = None
    system: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "roles", tuple(self.roles))


@dataclass(frozen=True)
class Document:
    doctype: str
    data: Mapping[str, Any] = field(default_factory=dict)
    is_new: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "data", freeze(dict(self.data)))

    @property
    def id(self) -> Any:
        return self.data.get("id")

    @property
    def name(self) -> Any:
        return self.data.get("name")

    @property
    def revision(self) -> int:
        return int(self.data.get("revision") or 0)

    def to_dict(self) -> dict[str, Any]:
        return thaw(self.data)


@dataclass(frozen=True)
class DocumentListResult:
    items: tuple[Document, ...]
    total: int
    limit: int
    offset: int

    def __post_init__(self) -> None:
        object.__setattr__(self, "items", tuple(self.items))
