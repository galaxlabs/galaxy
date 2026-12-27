"""Pure-core declarative decorators & per-field API exposure helpers.

Adheres strictly to the pure-core boundary (zero web/starlette imports).
Reusable across App APIs, AI Agent tools, and Harness tasks.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, TypeVar

F = TypeVar("F", bound=Callable[..., Any])

VALID_API_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE"})
API_FIELD_OPS = frozenset({"get", "list", "post", "patch", "export", "import"})


@dataclass(frozen=True)
class WhitelistSpec:
    methods: tuple[str, ...]
    allow_guest: bool
    permission: str
    allowed_fields: tuple[str, ...] | None


@dataclass(frozen=True)
class AgentToolSpec:
    name: str
    description: str
    permission: str
    read_only: bool


@dataclass(frozen=True)
class HarnessTaskSpec:
    timeout_s: int
    retries: int


def whitelist(
    *,
    methods: Iterable[str] = ("GET",),
    allow_guest: bool = False,
    permission: str = "read",
    allowed_fields: Iterable[str] | None = None,
) -> Callable[[F], F]:
    """Mark a function as an exposed API handler with explicit methods & RBAC."""
    norm_methods = tuple(m.upper().strip() for m in methods)
    for m in norm_methods:
        if m not in VALID_API_METHODS:
            raise ValueError(f"Unsupported HTTP method in @whitelist: {m!r}")
    spec = WhitelistSpec(
        methods=norm_methods,
        allow_guest=bool(allow_guest),
        permission=permission,
        allowed_fields=tuple(allowed_fields) if allowed_fields is not None else None,
    )

    def _decorator(fn: F) -> F:
        fn.__galaxy_whitelist__ = spec  # type: ignore[attr-defined]
        return fn

    return _decorator


_METHOD_REGISTRY: dict[str, tuple[Callable[..., Any], WhitelistSpec]] = {}


def register_whitelisted_method(dotted_path: str, fn: Callable[..., Any]) -> None:
    """Register a ``@whitelist``-decorated callable for ``/api/v1/method/{dotted_path}``."""
    spec = getattr(fn, "__galaxy_whitelist__", None)
    if not isinstance(spec, WhitelistSpec):
        raise ValueError(f"Method {dotted_path!r} must be decorated with @whitelist")
    _METHOD_REGISTRY[dotted_path] = (fn, spec)


def unregister_whitelisted_method(dotted_path: str) -> bool:
    """Remove a previously registered ``@whitelist`` method (BUG-067)."""
    return _METHOD_REGISTRY.pop(dotted_path, None) is not None


def resolve_whitelisted_method(dotted_path: str) -> tuple[Callable[..., Any], WhitelistSpec] | None:
    return _METHOD_REGISTRY.get(dotted_path)


def list_whitelisted_methods() -> tuple[str, ...]:
    return tuple(sorted(_METHOD_REGISTRY))


@whitelist(methods=("GET",), allow_guest=False, permission="read")
def _system_ping() -> dict[str, Any]:
    return {"pong": True, "registry_size": len(_METHOD_REGISTRY)}


register_whitelisted_method("galaxy.ping", _system_ping)


def agent_tool(
    *,
    name: str,
    description: str,
    permission: str = "read",
    read_only: bool = True,
) -> Callable[[F], F]:
    """Mark a function as a permission-scoped AI Agent tool."""
    spec = AgentToolSpec(
        name=name.strip(),
        description=description.strip(),
        permission=permission,
        read_only=bool(read_only),
    )

    def _decorator(fn: F) -> F:
        fn.__galaxy_agent_tool__ = spec  # type: ignore[attr-defined]
        return fn

    return _decorator


def harness_task(*, timeout_s: int = 30, retries: int = 0) -> Callable[[F], F]:
    """Annotate a function with Harness execution policy metadata."""
    spec = HarnessTaskSpec(timeout_s=max(1, int(timeout_s)), retries=max(0, int(retries)))

    def _decorator(fn: F) -> F:
        fn.__galaxy_harness_task__ = spec  # type: ignore[attr-defined]
        return fn

    return _decorator


def get_whitelist_spec(fn: Callable[..., Any]) -> WhitelistSpec | None:
    return getattr(fn, "__galaxy_whitelist__", None)


def get_agent_tool_spec(fn: Callable[..., Any]) -> AgentToolSpec | None:
    return getattr(fn, "__galaxy_agent_tool__", None)


def get_harness_task_spec(fn: Callable[..., Any]) -> HarnessTaskSpec | None:
    return getattr(fn, "__galaxy_harness_task__", None)


def resolve_allowed_api_fields(bundle: Any, op: str) -> list[str]:
    """Return fieldnames permitted for a given API operation on a CompiledMetaBundle.

    Rules:
    - Layout, hidden, sensitive, and system fields (except `name` on read/list) are excluded.
    - If a field defines `api_<op>` explicitly as False/0, it is excluded.
    - Otherwise defaults to allowed for non-sensitive visible fields.
    """
    norm_op = op.lower().strip()
    if norm_op not in API_FIELD_OPS:
        raise ValueError(f"Unknown API field operation: {op!r}")
    flag_key = f"api_{norm_op}"
    allowed: list[str] = []
    for f in getattr(bundle, "fields", ()):
        if getattr(f, "is_layout", False) or getattr(f, "sensitive", False) or getattr(f, "hidden", False):
            continue
        if getattr(f, "is_system", False) and not (norm_op in {"get", "list"} and f.fieldname == "name"):
            continue
        if getattr(f, "is_child_table", False) and norm_op in {"export", "import"}:
            continue
        explicit = None
        raw = getattr(f, "extra", None)
        if isinstance(raw, dict) and flag_key in raw:
            explicit = raw[flag_key]
        elif hasattr(f, flag_key):
            explicit = getattr(f, flag_key)
        if explicit is False or explicit == 0:
            continue
        allowed.append(f.fieldname)
    return allowed
