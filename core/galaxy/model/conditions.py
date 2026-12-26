"""Constrained declarative conditions for metadata and document rules."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

_FIELD_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,127}$")
_COMPARISONS = frozenset({"==", "!=", "<", "<=", ">", ">=", "in", "not-in"})
_BOOLEAN = frozenset({"and", "or"})
_UNARY = frozenset({"not", "present", "empty"})
_MAX_SOURCE_LENGTH = 4096
_MAX_DEPTH = 16
_MAX_NODES = 128
_MISSING = object()


class ConditionSyntaxError(ValueError):
    """A condition is not part of Galaxy's safe declarative language."""


def _freeze_literal(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ConditionSyntaxError("condition numbers must be finite")
        return value
    if isinstance(value, list):
        return tuple(_freeze_literal(item) for item in value)
    raise ConditionSyntaxError("literals may only contain JSON scalars or arrays")


def _thaw_literal(value: Any) -> Any:
    if isinstance(value, tuple):
        return [_thaw_literal(item) for item in value]
    return value


@dataclass(frozen=True)
class ConditionNode:
    """One immutable node in a compiled condition tree."""

    kind: str
    value: Any = None
    args: tuple[ConditionNode, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        if self.kind == "field":
            return {"field": self.value}
        if self.kind == "literal":
            return {"literal": _thaw_literal(self.value)}
        return {"op": self.kind, "args": [arg.to_dict() for arg in self.args]}


@dataclass(frozen=True)
class CompiledCondition:
    """Immutable safe representation plus fields read by the expression."""

    root: ConditionNode
    dependencies: frozenset[str]

    def evaluate(self, document: Mapping[str, Any]) -> bool:
        if not isinstance(document, Mapping):
            raise TypeError("condition document must be a mapping")
        return bool(_evaluate(self.root, document))

    def to_dict(self) -> dict[str, Any]:
        return {
            "expression": self.root.to_dict(),
            "dependencies": sorted(self.dependencies),
        }


def compile_condition(source: str | Mapping[str, Any]) -> CompiledCondition:
    """Compile strict JSON condition syntax without executing source code."""
    if isinstance(source, str):
        if not source.strip():
            raise ConditionSyntaxError("condition must not be empty")
        if len(source) > _MAX_SOURCE_LENGTH:
            raise ConditionSyntaxError("condition is too long")
        try:
            value = json.loads(source)
        except json.JSONDecodeError as exc:
            raise ConditionSyntaxError("condition must be valid declarative JSON") from exc
    elif isinstance(source, Mapping):
        value = source
    else:
        raise ConditionSyntaxError("condition must be a JSON object")

    state = {"nodes": 0}
    root, dependencies = _compile_node(value, depth=0, state=state)
    if root.kind in {"field", "literal"}:
        raise ConditionSyntaxError("condition root must be an operator")
    return CompiledCondition(root, frozenset(dependencies))


def _compile_node(value: Any, *, depth: int, state: dict[str, int]):
    state["nodes"] += 1
    if depth > _MAX_DEPTH or state["nodes"] > _MAX_NODES:
        raise ConditionSyntaxError("condition is too complex")
    if not isinstance(value, Mapping):
        raise ConditionSyntaxError("each condition node must be an object")

    keys = set(value)
    if keys == {"field"}:
        fieldname = value["field"]
        if not isinstance(fieldname, str) or not _FIELD_NAME.fullmatch(fieldname):
            raise ConditionSyntaxError("field reference is invalid")
        return ConditionNode("field", fieldname), {fieldname}
    if keys == {"literal"}:
        return ConditionNode("literal", _freeze_literal(value["literal"])), set()
    if keys != {"op", "args"}:
        raise ConditionSyntaxError("node must be field, literal, or op/args")

    op = value["op"]
    args = value["args"]
    if op not in _COMPARISONS | _BOOLEAN | _UNARY or not isinstance(args, list):
        raise ConditionSyntaxError(f"unsupported condition operator: {op!r}")
    if op in _COMPARISONS and len(args) != 2:
        raise ConditionSyntaxError(f"operator {op!r} requires two arguments")
    if op in _UNARY and len(args) != 1:
        raise ConditionSyntaxError(f"operator {op!r} requires one argument")
    if op in _BOOLEAN and len(args) < 2:
        raise ConditionSyntaxError(f"operator {op!r} requires at least two arguments")

    compiled = []
    dependencies: set[str] = set()
    for arg in args:
        node, node_dependencies = _compile_node(arg, depth=depth + 1, state=state)
        compiled.append(node)
        dependencies.update(node_dependencies)
    if op in {"in", "not-in"} and compiled[1].kind != "literal":
        raise ConditionSyntaxError(f"operator {op!r} requires a literal array on the right")
    if op in {"in", "not-in"} and not isinstance(compiled[1].value, tuple):
        raise ConditionSyntaxError(f"operator {op!r} requires a literal array on the right")
    return ConditionNode(op, args=tuple(compiled)), dependencies


def _empty(value: Any) -> bool:
    return value is _MISSING or value is None or value == "" or (
        isinstance(value, str) and not value.strip()
    ) or (isinstance(value, (tuple, list, set, frozenset, dict)) and not value)


def _evaluate(node: ConditionNode, document: Mapping[str, Any]) -> Any:
    if node.kind == "field":
        return document.get(node.value, _MISSING)
    if node.kind == "literal":
        return node.value
    if node.kind == "and":
        return all(bool(_evaluate(arg, document)) for arg in node.args)
    if node.kind == "or":
        return any(bool(_evaluate(arg, document)) for arg in node.args)
    if node.kind == "not":
        return not bool(_evaluate(node.args[0], document))
    if node.kind == "present":
        return not _empty(_evaluate(node.args[0], document))
    if node.kind == "empty":
        return _empty(_evaluate(node.args[0], document))

    left = _evaluate(node.args[0], document)
    right = _evaluate(node.args[1], document)
    if left is _MISSING:
        return node.kind == "!="
    if node.kind == "==":
        return left == right
    if node.kind == "!=":
        return left != right
    if node.kind == "in":
        return left in right
    if node.kind == "not-in":
        return left not in right
    try:
        if node.kind == "<":
            return left < right
        if node.kind == "<=":
            return left <= right
        if node.kind == ">":
            return left > right
        return left >= right
    except TypeError:
        return False
