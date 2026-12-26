"""Tests for per-app git scaffolding and safe publish planner."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

from galaxy.app_runtime.git_init import (
    init_app_git_repo,
    plan_app_publish,
    scaffold_app_git_files,
)


def test_scaffold_app_git_files_creates_standard_files(tmp_path: Path):
    (tmp_path / "app.json").write_text(
        json.dumps({"app_name": "sample_app", "label": "Sample App", "version": "0.1.0", "publisher": "Galaxy"}),
        encoding="utf-8",
    )
    created = scaffold_app_git_files(tmp_path)
    assert set(created) == {".gitignore", "README.md", "license.txt"}
    assert "Sample App" in (tmp_path / "README.md").read_text(encoding="utf-8")
    assert "private/" in (tmp_path / ".gitignore").read_text(encoding="utf-8")

    # Idempotent on second call
    assert scaffold_app_git_files(tmp_path) == []


def test_init_app_git_repo_creates_main_branch_and_commit(tmp_path: Path):
    (tmp_path / "app.json").write_text(
        json.dumps({"app_name": "demo_app", "label": "Demo App", "version": "0.1.0", "publisher": "Galaxy"}),
        encoding="utf-8",
    )
    result = init_app_git_repo(tmp_path, initial_commit_message="feat: init demo_app")
    assert result["initialized"] is True
    assert result["branch"] == "main"
    assert len(result["commit_sha"]) >= 7

    log = subprocess.run(
        ["git", "log", "-n", "1", "--format=%s"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        check=True,
    )
    assert log.stdout.strip() == "feat: init demo_app"

    # Second call detects existing repo without re-initializing
    again = init_app_git_repo(tmp_path)
    assert again["initialized"] is False
    assert again["already_exists"] is True


def test_plan_app_publish_is_dry_run_and_private_by_default():
    plan = plan_app_publish(owner="galaxlabs", repo_name="contract_decoder")
    assert plan["private"] is True
    assert plan["remote_url"] == "https://github.com/galaxlabs/contract_decoder.git"
    assert any("--private" in cmd for cmd in plan["commands"])
