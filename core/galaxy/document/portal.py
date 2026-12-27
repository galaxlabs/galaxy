"""Portal Permission Engine — strict record-level scoping for external Portal users."""

from __future__ import annotations

from typing import Any

PORTAL_ROLE = "Portal User"


def is_portal_only_user(roles: set[str] | tuple[str, ...] | list[str]) -> bool:
    """Return True when the user holds Portal User role without privileged Admin/Staff roles."""
    role_set = {str(r) for r in roles}
    if not role_set or PORTAL_ROLE not in role_set:
        return False
    privileged = {"Administrator", "System Manager", "Site Administrator"}
    return role_set.isdisjoint(privileged)


def portal_scope_allowed(
    principal: str,
    doc_data: dict[str, Any],
    *,
    link_fields: tuple[str, ...] = ("owner", "customer", "student", "patient", "vendor"),
) -> bool:
    """Default-deny: allow Portal user only if a declared link field equals ``principal``."""
    if not principal or principal == "Guest":
        return False
    for field in link_fields:
        val = doc_data.get(field)
        if val is not None and str(val) == str(principal):
            return True
    return False


def filter_portal_records(
    principal: str,
    records: list[dict[str, Any]],
    *,
    link_fields: tuple[str, ...] = ("owner", "customer", "student", "patient", "vendor"),
) -> list[dict[str, Any]]:
    """Filter a list of records down to those owned by or linked to ``principal``."""
    return [r for r in records if portal_scope_allowed(principal, r, link_fields=link_fields)]
