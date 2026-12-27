"""Pure-core Workflow Runtime Enforcement (CORE-07 / MOD-03).

Zero web/starlette imports. Validates state transitions and role authorization
against a DocType's active workflow definition.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any


class WorkflowTransitionError(PermissionError):
    """Raised when a workflow state transition is disallowed or unauthorized."""


@dataclass(frozen=True)
class WorkflowTransition:
    from_state: str
    to_state: str
    action: str
    allowed_roles: tuple[str, ...] = ()


@dataclass(frozen=True)
class WorkflowDefinition:
    doctype: str
    state_field: str
    initial_state: str
    states: tuple[str, ...]
    transitions: tuple[WorkflowTransition, ...]

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> WorkflowDefinition:
        transitions = tuple(
            WorkflowTransition(
                from_state=str(t["from_state"]),
                to_state=str(t["to_state"]),
                action=str(t.get("action") or f"{t['from_state']}->{t['to_state']}"),
                allowed_roles=tuple(str(r) for r in (t.get("allowed_roles") or ())),
            )
            for t in (raw.get("transitions") or ())
        )
        return cls(
            doctype=str(raw["doctype"]),
            state_field=str(raw.get("state_field") or "workflow_state"),
            initial_state=str(raw.get("initial_state") or "Draft"),
            states=tuple(str(s) for s in (raw.get("states") or ())),
            transitions=transitions,
        )


def available_transitions(
    workflow: WorkflowDefinition,
    *,
    current_state: str,
    user_roles: Iterable[str],
) -> list[WorkflowTransition]:
    """Return transitions from ``current_state`` permitted for ``user_roles``."""
    roles = {str(r) for r in user_roles}
    allowed: list[WorkflowTransition] = []
    for t in workflow.transitions:
        if t.from_state != current_state:
            continue
        if not t.allowed_roles or "Administrator" in roles or roles.intersection(t.allowed_roles):
            allowed.append(t)
    return allowed


def validate_workflow_transition(
    workflow: WorkflowDefinition,
    *,
    current_state: str,
    next_state: str,
    user_roles: Iterable[str],
) -> WorkflowTransition:
    """Validate that ``current_state -> next_state`` is allowed for ``user_roles``."""
    if current_state == next_state:
        return WorkflowTransition(from_state=current_state, to_state=next_state, action="noop")
    roles = {str(r) for r in user_roles}
    matches = [t for t in workflow.transitions if t.from_state == current_state and t.to_state == next_state]
    if not matches:
        raise WorkflowTransitionError(
            f"Workflow transition {current_state!r} -> {next_state!r} is not allowed on {workflow.doctype!r}."
        )
    for t in matches:
        if not t.allowed_roles or "Administrator" in roles or roles.intersection(t.allowed_roles):
            return t
    raise WorkflowTransitionError(
        f"User roles {sorted(roles)} cannot transition {workflow.doctype!r} "
        f"from {current_state!r} to {next_state!r}."
    )
