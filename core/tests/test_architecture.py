"""Boundary Architecture Tests (inspired by platform-engine/tests/test_architecture.py).

Enforces strict dependency direction so core domain modules never couple to web/HTTP.
"""

from __future__ import annotations

import ast
from pathlib import Path

GALAXY_ROOT = Path(__file__).resolve().parent.parent / "galaxy"


def _imported_modules(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                mods.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def test_core_modules_never_import_web_or_starlette():
    pure_files = [
        GALAXY_ROOT / "core" / "masking.py",
        GALAXY_ROOT / "core" / "printing.py",
        GALAXY_ROOT / "core" / "query_report.py",
        GALAXY_ROOT / "core" / "feature_flags.py",
        GALAXY_ROOT / "core" / "views.py",
        GALAXY_ROOT / "core" / "worker.py",
        GALAXY_ROOT / "codegen" / "generators.py",
        GALAXY_ROOT / "codegen" / "scaffold.py",
        GALAXY_ROOT / "deploy_templates.py",
    ]
    for path in pure_files:
        assert path.is_file(), f"missing {path}"
        imports = _imported_modules(path)
        for mod in imports:
            assert not mod.startswith("galaxy.web"), f"{path.name} must not import {mod}"
            assert not mod.startswith("starlette"), f"{path.name} must not import {mod}"
