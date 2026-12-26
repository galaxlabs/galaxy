"""Per-app Git scaffolding and safe publish planner for Galaxy apps.

Mirrors Frappe's `bench new-app` git-ready tree (`.gitignore`, `README.md`,
`license.txt`, `git init -b main`, initial commit) while keeping publishing
strictly dry-run until explicitly approved by the owner.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any

DEFAULT_GITIGNORE = """__pycache__/
*.py[cod]
*.egg-info/
.pytest_cache/
.ruff_cache/
.venv/
.env
*.local.*
private/
logs/
locks/
"""

DEFAULT_LICENSE = """MIT License

Copyright (c) Galaxy Labs

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
"""


def scaffold_app_git_files(app_dir: Path) -> list[str]:
    """Create standard `.gitignore`, `README.md`, and `license.txt` if missing."""
    app_dir = Path(app_dir)
    app_dir.mkdir(parents=True, exist_ok=True)
    created: list[str] = []

    manifest_path = app_dir / "app.json"
    label = app_dir.name
    version = "0.1.0"
    publisher = "Galaxy Labs"
    if manifest_path.is_file():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        label = str(data.get("label") or label)
        version = str(data.get("version") or version)
        publisher = str(data.get("publisher") or publisher)

    gitignore = app_dir / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(DEFAULT_GITIGNORE, encoding="utf-8")
        created.append(".gitignore")

    readme = app_dir / "README.md"
    if not readme.exists():
        readme.write_text(
            f"# {label}\n\n"
            f"Galaxy Framework application (`v{version}`, by {publisher}).\n\n"
            "## Structure\n\n"
            "- `app.json` — canonical Galaxy manifest\n"
            "- `modules/` — per-DocType folders (`schema.json`, `controller.py`, `tests.py`)\n"
            "- `fixtures/` — dynamic per-app seed fixtures & `export_summary.json`\n",
            encoding="utf-8",
        )
        created.append("README.md")

    license_file = app_dir / "license.txt"
    if not license_file.exists():
        license_file.write_text(DEFAULT_LICENSE, encoding="utf-8")
        created.append("license.txt")

    return created


def _run_git(app_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(app_dir),
        capture_output=True,
        text=True,
        check=True,
    )


def init_app_git_repo(
    app_dir: Path,
    *,
    branch: str = "main",
    initial_commit_message: str = "feat: initialize Galaxy app",
    author_name: str = "Galaxy Builder",
    author_email: str = "builder@galaxydigilabs.local",
) -> dict[str, Any]:
    """Initialize a standalone git repo for an app and record its initial commit.

    Refuses to initialize a nested repo if `.git` already exists inside `app_dir`.
    """
    app_dir = Path(app_dir)
    created_files = scaffold_app_git_files(app_dir)

    git_dir = app_dir / ".git"
    if git_dir.exists():
        sha = _run_git(app_dir, "rev-parse", "--short", "HEAD").stdout.strip()
        return {
            "initialized": False,
            "already_exists": True,
            "branch": _run_git(app_dir, "branch", "--show-current").stdout.strip(),
            "commit_sha": sha,
            "files_created": created_files,
        }

    _run_git(app_dir, "init", "-b", branch)
    _run_git(app_dir, "config", "user.name", author_name)
    _run_git(app_dir, "config", "user.email", author_email)
    _run_git(app_dir, "add", ".")
    _run_git(app_dir, "commit", "-m", initial_commit_message)
    sha = _run_git(app_dir, "rev-parse", "--short", "HEAD").stdout.strip()
    return {
        "initialized": True,
        "already_exists": False,
        "branch": branch,
        "commit_sha": sha,
        "files_created": created_files,
    }


def plan_app_publish(
    *,
    owner: str,
    repo_name: str,
    branch: str = "main",
    private: bool = True,
) -> dict[str, Any]:
    """Return dry-run commands to publish a standalone app repo to GitHub."""
    visibility = "--private" if private else "--public"
    full_name = f"{owner}/{repo_name}"
    remote_url = f"https://github.com/{full_name}.git"
    return {
        "repo": full_name,
        "private": private,
        "remote_url": remote_url,
        "commands": [
            f"gh repo create {full_name} {visibility} --source=. --remote=origin --push",
            f"git push -u origin {branch}",
        ],
    }
