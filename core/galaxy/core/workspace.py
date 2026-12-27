"""Pure-core Dashboard Number Cards & Role-Based Workspaces (DESK-08, DESK-09)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class NumberCard:
    key: str
    label: str
    doctype: str
    aggregate: str = "count"  # "count" | "sum" | "avg"
    field: str | None = None
    color_token: str = "accent"


@dataclass(frozen=True)
class WorkspaceShortcut:
    label: str
    href: str
    allowed_roles: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkspaceDefinition:
    name: str
    module: str
    title: str
    cards: tuple[NumberCard, ...] = ()
    shortcuts: tuple[WorkspaceShortcut, ...] = ()


def filter_workspace_for_roles(
    workspace: WorkspaceDefinition,
    user_roles: Iterable[str],
) -> WorkspaceDefinition:
    """Return a copy of ``workspace`` containing only shortcuts allowed for ``user_roles``."""
    roles = {str(r) for r in user_roles}
    visible = tuple(
        s for s in workspace.shortcuts
        if not s.allowed_roles or "Administrator" in roles or roles.intersection(s.allowed_roles)
    )
    return WorkspaceDefinition(
        name=workspace.name,
        module=workspace.module,
        title=workspace.title,
        cards=workspace.cards,
        shortcuts=visible,
    )
