"""Clean-room Galaxy App & DocType Folder Scaffolder (Frappe bench-style structure).

Creates a predictable, per-app folder tree:
  <apps_dir>/<app_slug>/
    pyproject.toml
    README.md
    <app_slug>/
      __init__.py
      app.json
      modules.txt
      api/
        __init__.py
        <doctype_slug>.py
      <module_slug>/
        __init__.py
        doctype/
          __init__.py
          <doctype_slug>/
            __init__.py
            <doctype_slug>.json
            <doctype_slug>.py
            <doctype_slug>.js
            test_<doctype_slug>.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from galaxy.core.decorators import resolve_allowed_api_fields
from galaxy.model.compiler import CompiledMetaBundle


def _slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", (name or "").strip()).strip("_").lower()
    if not s or s[0].isdigit():
        s = f"g_{s}" if s else "item"
    return s


def _pascal(name: str) -> str:
    parts = re.split(r"[^A-Za-z0-9]+", (name or "").strip())
    return "".join(p[:1].upper() + p[1:] for p in parts if p) or "Document"


def scaffold_app(
    apps_dir: Path | str,
    app_name: str,
    *,
    module_name: str | None = None,
    description: str = "",
) -> dict[str, Any]:
    """Create a clean Galaxy App + default Module folder tree."""
    root = Path(apps_dir).resolve()
    app_slug = _slug(app_name)
    mod_name = module_name or app_name
    mod_slug = _slug(mod_name)

    app_root = root / app_slug
    pkg_dir = app_root / app_slug
    mod_dir = pkg_dir / mod_slug
    dt_root = mod_dir / "doctype"
    dt_root.mkdir(parents=True, exist_ok=True)

    created: list[str] = []

    def _write_once(path: Path, content: str) -> None:
        if not path.exists():
            path.write_text(content, encoding="utf-8")
            created.append(str(path.relative_to(root)))

    _write_once(
        app_root / "pyproject.toml",
        f"""[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "{app_slug}"
version = "0.1.0"
description = "{description or f'{app_name} Galaxy Application'}"
requires-python = ">=3.11"
""",
    )
    _write_once(
        app_root / "README.md",
        f"# {app_name}\n\n{description or 'Galaxy Framework application.'}\n\n## Modules\n- `{mod_name}` (`{mod_slug}`)\n",
    )
    _write_once(pkg_dir / "__init__.py", f'"""{app_name} Galaxy App."""\n\n__version__ = "0.1.0"\n')

    app_json_path = pkg_dir / "app.json"
    app_meta = {
        "name": app_name,
        "slug": app_slug,
        "version": "0.1.0",
        "description": description or f"{app_name} Galaxy Application",
        "modules": [mod_name],
    }
    if app_json_path.exists():
        try:
            existing = json.loads(app_json_path.read_text(encoding="utf-8"))
            mods = existing.get("modules") or []
            if mod_name not in mods:
                mods.append(mod_name)
                existing["modules"] = mods
                app_json_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except json.JSONDecodeError:
            pass
    else:
        app_json_path.write_text(json.dumps(app_meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        created.append(str(app_json_path.relative_to(root)))

    modules_txt = pkg_dir / "modules.txt"
    existing_mods = (
        [line.strip() for line in modules_txt.read_text(encoding="utf-8").splitlines() if line.strip()]
        if modules_txt.exists()
        else []
    )
    if mod_name not in existing_mods:
        existing_mods.append(mod_name)
        modules_txt.write_text("\n".join(existing_mods) + "\n", encoding="utf-8")
        created.append(str(modules_txt.relative_to(root)))

    _write_once(mod_dir / "__init__.py", f'"""{mod_name} module."""\n')
    _write_once(dt_root / "__init__.py", "")

    api_dir = pkg_dir / "api"
    api_dir.mkdir(parents=True, exist_ok=True)
    _write_once(
        api_dir / "__init__.py",
        f'''"""API registry for {app_name} (auto-generated stubs live in this folder)."""

from __future__ import annotations

REGISTERED_APIS: dict[str, dict] = {{}}
''',
    )

    return {
        "app_name": app_name,
        "app_slug": app_slug,
        "module_name": mod_name,
        "module_slug": mod_slug,
        "app_dir": str(app_root),
        "module_dir": str(mod_dir),
        "api_dir": str(api_dir),
        "created_files": created,
    }


def scaffold_doctype(
    apps_dir: Path | str,
    bundle: CompiledMetaBundle,
) -> dict[str, Any]:
    """Create Frappe-style per-DocType folder inside its App/Module."""
    app_name = bundle.application or "Galaxy Core"
    module_name = bundle.module or app_name
    app_info = scaffold_app(apps_dir, app_name, module_name=module_name)

    dt_slug = _slug(bundle.doctype)
    cls_name = _pascal(bundle.doctype)
    dt_dir = Path(app_info["module_dir"]) / "doctype" / dt_slug
    dt_dir.mkdir(parents=True, exist_ok=True)

    fields_payload = [
        {
            "fieldname": f.fieldname,
            "label": f.label,
            "fieldtype": f.fieldtype,
            "required": bool(f.required),
            "unique": bool(f.unique),
            "hidden": bool(f.hidden),
            "sensitive": bool(f.sensitive),
            "in_list_view": bool(f.in_list_view),
            "options": f.options,
            "default": f.default,
        }
        for f in bundle.fields
        if not f.is_system
    ]
    meta_doc = {
        "doctype": "DocType",
        "name": bundle.doctype,
        "application": app_name,
        "module": module_name,
        "table_name": bundle.table_name,
        "storage_mode": bundle.storage_mode,
        "is_child": bool(bundle.is_child),
        "is_single": bool(bundle.is_single),
        "fields": fields_payload,
    }

    written: list[str] = []
    init_path = dt_dir / "__init__.py"
    if not init_path.exists():
        init_path.write_text("", encoding="utf-8")
        written.append(str(init_path))

    json_path = dt_dir / f"{dt_slug}.json"
    json_path.write_text(json.dumps(meta_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    written.append(str(json_path))

    py_path = dt_dir / f"{dt_slug}.py"
    if not py_path.exists():
        py_path.write_text(
            f'''"""Server controller for {bundle.doctype}."""

from __future__ import annotations


class {cls_name}Controller:
    """Lifecycle hooks for {bundle.doctype}."""

    doctype = "{bundle.doctype}"

    def validate(self, doc: dict) -> None:
        pass

    def before_save(self, doc: dict) -> None:
        pass

    def after_save(self, doc: dict) -> None:
        pass
''',
            encoding="utf-8",
        )
        written.append(str(py_path))

    js_path = dt_dir / f"{dt_slug}.js"
    if not js_path.exists():
        js_path.write_text(
            f"""// Client form script for {bundle.doctype}
// Register UI behavior and custom buttons here.
export const doctype = "{bundle.doctype}";
export function onRefresh(form) {{
  // Add custom form behavior
}}
""",
            encoding="utf-8",
        )
        written.append(str(js_path))

    test_path = dt_dir / f"test_{dt_slug}.py"
    if not test_path.exists():
        test_path.write_text(
            f'''"""Tests for {bundle.doctype}."""

from __future__ import annotations


def test_{dt_slug}_placeholder():
    assert True
''',
            encoding="utf-8",
        )
        written.append(str(test_path))

    # Generate per-DocType API module inside <app>/api/ and register it
    api_dir = Path(app_info["api_dir"])
    api_file = api_dir / f"{dt_slug}.py"
    get_fields = resolve_allowed_api_fields(bundle, "get")
    list_fields = resolve_allowed_api_fields(bundle, "list")
    post_fields = resolve_allowed_api_fields(bundle, "post")
    patch_fields = resolve_allowed_api_fields(bundle, "patch")
    api_file.write_text(
        f'''"""Auto-generated API handlers for {bundle.doctype} (edit via Builder / UI permissions)."""

from __future__ import annotations

from galaxy.core.decorators import whitelist

DOCTYPE = {bundle.doctype!r}
GET_FIELDS = {get_fields!r}
LIST_FIELDS = {list_fields!r}
POST_FIELDS = {post_fields!r}
PATCH_FIELDS = {patch_fields!r}


@whitelist(methods=("GET",), allow_guest=False, permission="read", allowed_fields=LIST_FIELDS)
def list_{dt_slug}(context: dict, params: dict | None = None) -> dict:
    return {{"doctype": DOCTYPE, "allowed_fields": LIST_FIELDS, "params": params or {{}}}}


@whitelist(methods=("GET",), allow_guest=False, permission="read", allowed_fields=GET_FIELDS)
def get_{dt_slug}(context: dict, docname: str) -> dict:
    return {{"doctype": DOCTYPE, "name": docname, "allowed_fields": GET_FIELDS}}


@whitelist(methods=("POST",), allow_guest=False, permission="create", allowed_fields=POST_FIELDS)
def create_{dt_slug}(context: dict, payload: dict) -> dict:
    return {{"doctype": DOCTYPE, "allowed_fields": POST_FIELDS}}


@whitelist(methods=("PATCH", "PUT"), allow_guest=False, permission="write", allowed_fields=PATCH_FIELDS)
def update_{dt_slug}(context: dict, docname: str, payload: dict) -> dict:
    return {{"doctype": DOCTYPE, "name": docname, "allowed_fields": PATCH_FIELDS}}


@whitelist(methods=("DELETE",), allow_guest=False, permission="delete", allowed_fields=())
def delete_{dt_slug}(context: dict, docname: str) -> dict:
    return {{"doctype": DOCTYPE, "name": docname, "deleted": True}}
''',
        encoding="utf-8",
    )
    written.append(str(api_file))

    api_init = api_dir / "__init__.py"
    reg_line = f'REGISTERED_APIS[{bundle.doctype!r}] = {{"module": ".{dt_slug}", "methods": ["GET", "POST", "PUT", "PATCH", "DELETE"]}}'
    init_text = api_init.read_text(encoding="utf-8") if api_init.exists() else "REGISTERED_APIS: dict[str, dict] = {}\n"
    if f"REGISTERED_APIS[{bundle.doctype!r}]" not in init_text:
        api_init.write_text(init_text.rstrip() + "\n" + reg_line + "\n", encoding="utf-8")

    return {
        "doctype": bundle.doctype,
        "doctype_slug": dt_slug,
        "doctype_dir": str(dt_dir),
        "api_file": str(api_file),
        "written_files": written,
    }
