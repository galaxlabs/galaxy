"""Tests for v0.9.0 Frappe-bench-style App & DocType Folder Scaffolder."""

from __future__ import annotations

import json
from pathlib import Path

from galaxy.codegen.scaffold import scaffold_app, scaffold_doctype
from galaxy.model.compiler import compile_doctype


def test_scaffold_app_and_doctype_creates_frappe_style_tree(tmp_path: Path):
    info = scaffold_app(tmp_path, "Maktaba Ilmia", module_name="Catalog", description="Digital Library")
    app_dir = Path(info["app_dir"])
    assert (app_dir / "pyproject.toml").is_file()
    assert (app_dir / "README.md").is_file()
    assert (app_dir / "maktaba_ilmia" / "app.json").is_file()
    assert (app_dir / "maktaba_ilmia" / "modules.txt").read_text(encoding="utf-8").strip() == "Catalog"

    bundle = compile_doctype(
        {
            "name": "Library Book",
            "application": "Maktaba Ilmia",
            "module": "Catalog",
            "storage_mode": "table",
            "table_name": "tabLibraryBook",
        },
        fields=[
            {"fieldname": "title", "label": "Title", "fieldtype": "Data", "required": True, "idx": 1},
            {"fieldname": "price", "label": "Price", "fieldtype": "Currency", "idx": 2},
        ],
    )
    dt_info = scaffold_doctype(tmp_path, bundle)
    dt_dir = Path(dt_info["doctype_dir"])
    assert (dt_dir / "__init__.py").is_file()
    assert (dt_dir / "library_book.json").is_file()
    assert (dt_dir / "library_book.py").is_file()
    assert (dt_dir / "library_book.js").is_file()
    assert (dt_dir / "test_library_book.py").is_file()

    meta = json.loads((dt_dir / "library_book.json").read_text(encoding="utf-8"))
    assert meta["name"] == "Library Book"
    assert meta["application"] == "Maktaba Ilmia"
    assert meta["module"] == "Catalog"
    assert len(meta["fields"]) == 2

    # Custom controller edits MUST NOT be overwritten on re-scaffold
    ctrl_path = dt_dir / "library_book.py"
    ctrl_path.write_text("# custom logic\n", encoding="utf-8")
    scaffold_doctype(tmp_path, bundle)
    assert ctrl_path.read_text(encoding="utf-8") == "# custom logic\n"
