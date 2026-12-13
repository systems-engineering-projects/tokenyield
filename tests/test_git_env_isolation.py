"""Tests that temp-repo tests can't touch a real repo through GIT_* variables.

Git exports GIT_DIR and GIT_INDEX_FILE to hooks. When a pre-commit hook runs
pytest, tests that build throwaway git repos would otherwise act on the repo
being committed to.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def git(cwd: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    result = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=True, timeout=30
    )
    return result.stdout


def test_no_git_variables_reach_tests() -> None:
    assert not [k for k in os.environ if k.startswith("GIT_")]


def test_hook_style_git_dir_does_not_leak_into_temp_repo_tests(tmp_path: Path) -> None:
    decoy = tmp_path / "decoy"
    decoy.mkdir()
    git(decoy, "init", "-q", "-b", "main")
    git(decoy, "-c", "user.email=d@example.com", "-c", "user.name=d",
        "commit", "-q", "--allow-empty", "--no-verify", "-m", "decoy")
    before_config = (decoy / ".git" / "config").read_text()
    before_refs = git(decoy, "for-each-ref")

    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_DIR"] = str(decoy / ".git")
    env["GIT_INDEX_FILE"] = str(decoy / ".git" / "index")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         "tests/test_require_tests_hook.py::test_modified_tracked_source_is_blocked",
         "tests/test_check_scope.py"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=120,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert (decoy / ".git" / "config").read_text() == before_config
    assert git(decoy, "for-each-ref") == before_refs
