"""Pure-core document lifecycle transition engine (Submit, Cancel, Amend).

Enforces Frappe-style docstatus state transitions:
  0 (Draft)     --submit--> 1 (Submitted)
  1 (Submitted) --cancel--> 2 (Cancelled)
  2 (Cancelled) --amend---> new Draft (docstatus=0, amended_from=<old.name>)
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

DOCSTATUS_DRAFT = 0
DOCSTATUS_SUBMITTED = 1
DOCSTATUS_CANCELLED = 2


class LifecycleTransitionError(ValueError):
    """Raised when an invalid submit/cancel/amend transition is requested."""


@dataclass(frozen=True)
class TransitionResult:
    action: str
    target_docstatus: int
    lifecycle_state: str
    payload: dict[str, Any]


def plan_lifecycle_transition(
    action: str,
    doc: Mapping[str, Any],
    *,
    is_submittable: bool,
    allow_amend: bool = True,
) -> TransitionResult:
    """Validate and compute the next state for submit/cancel/amend."""
    op = (action or "").strip().lower()
    if op not in {"submit", "cancel", "amend"}:
        raise LifecycleTransitionError(f"Unsupported lifecycle action: {action!r}")
    if not is_submittable:
        raise LifecycleTransitionError(f"DocType is not submittable; cannot perform {op!r}")

    current = int(doc.get("docstatus") or 0)
    if op == "submit":
        if current != DOCSTATUS_DRAFT:
            raise LifecycleTransitionError(f"Only Draft documents (docstatus=0) can be submitted (got {current})")
        return TransitionResult(
            action="submit",
            target_docstatus=DOCSTATUS_SUBMITTED,
            lifecycle_state="submitted",
            payload={"docstatus": DOCSTATUS_SUBMITTED, "lifecycle_state": "submitted"},
        )
    if op == "cancel":
        if current != DOCSTATUS_SUBMITTED:
            raise LifecycleTransitionError(f"Only Submitted documents (docstatus=1) can be cancelled (got {current})")
        return TransitionResult(
            action="cancel",
            target_docstatus=DOCSTATUS_CANCELLED,
            lifecycle_state="cancelled",
            payload={"docstatus": DOCSTATUS_CANCELLED, "lifecycle_state": "cancelled"},
        )
    # amend
    if not allow_amend:
        raise LifecycleTransitionError("Amending cancelled documents is disabled for this DocType")
    if current != DOCSTATUS_CANCELLED:
        raise LifecycleTransitionError(f"Only Cancelled documents (docstatus=2) can be amended (got {current})")
    return TransitionResult(
        action="amend",
        target_docstatus=DOCSTATUS_DRAFT,
        lifecycle_state="draft",
        payload={
            "docstatus": DOCSTATUS_DRAFT,
            "lifecycle_state": "draft",
            "amended_from": doc.get("name"),
        },
    )
