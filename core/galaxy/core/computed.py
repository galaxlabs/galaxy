"""Safe AST-based Computed Fields (Decimal-exact, zero eval) & declarative Field Rules."""

from __future__ import annotations

import ast
import operator
import re
from decimal import Decimal, InvalidOperation
from typing import Any

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _to_decimal(val: Any) -> Decimal:
    if val is None or val == "":
        return Decimal("0")
    if isinstance(val, Decimal):
        return val
    try:
        return Decimal(str(val))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Cannot convert {val!r} to Decimal") from exc


def evaluate_computed(expr: str, doc_data: dict[str, Any]) -> Decimal:
    """Safely evaluate simple arithmetic expressions over ``doc_data`` using Decimal.

    Strictly rejects function calls, attribute access, imports, subscripts,
    and any non-arithmetic syntax (ZERO ``eval``).
    """
    if not expr or not isinstance(expr, str):
        raise ValueError("Expression must be a non-empty string.")
    tree = ast.parse(expr.strip(), mode="eval")

    def _eval(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return _to_decimal(node.value)
        if isinstance(node, ast.Name):
            if node.id.startswith("_"):
                raise ValueError(f"Disallowed identifier: {node.id!r}")
            return _to_decimal(doc_data.get(node.id, 0))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            left = _eval(node.left)
            right = _eval(node.right)
            if isinstance(node.op, ast.Div) and right == 0:
                return Decimal("0")
            return _BIN_OPS[type(node.op)](left, right)
        raise ValueError(f"Disallowed expression construct: {type(node).__name__}")

    return _eval(tree)


def validate_field_rules(
    rules: list[dict[str, Any]],
    doc_data: dict[str, Any],
) -> list[dict[str, str]]:
    """Evaluate declarative validation rules; return list of ``{field, error}``."""
    errors: list[dict[str, str]] = []
    for rule in rules:
        field = str(rule.get("field") or "").strip()
        if not field:
            continue
        val = doc_data.get(field)
        msg = rule.get("message")

        if "min" in rule and val not in (None, ""):
            if _to_decimal(val) < _to_decimal(rule["min"]):
                errors.append({"field": field, "error": msg or f"{field} must be >= {rule['min']}"})
        if "max" in rule and val not in (None, ""):
            if _to_decimal(val) > _to_decimal(rule["max"]):
                errors.append({"field": field, "error": msg or f"{field} must be <= {rule['max']}"})
        if "min_length" in rule and val is not None:
            if len(str(val)) < int(rule["min_length"]):
                errors.append({"field": field, "error": msg or f"{field} must be at least {rule['min_length']} chars"})
        if "max_length" in rule and val is not None:
            if len(str(val)) > int(rule["max_length"]):
                errors.append({"field": field, "error": msg or f"{field} must be at most {rule['max_length']} chars"})
        if "pattern" in rule and val not in (None, ""):
            if not re.fullmatch(str(rule["pattern"]), str(val)):
                errors.append({"field": field, "error": msg or f"{field} format is invalid"})
        if "allowed" in rule and val not in (None, ""):
            if val not in rule["allowed"]:
                errors.append({"field": field, "error": msg or f"{field} value is not allowed"})
    return errors
