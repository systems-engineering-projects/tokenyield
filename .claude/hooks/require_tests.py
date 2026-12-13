#!/usr/bin/env python3
"""Stop hook: don't let Claude finish when Python source changed but no test did.

Compares the branch with where it left main (committed, staged, unstaged and
untracked files, from the repo root; deleted files don't count). If a non-test
.py file changed and no test .py file changed, it prints
{"decision": "block", "reason": ...} so Claude keeps working.

Escapes: `stop_hook_active` (Claude was already sent back once), and a final
message containing "No test needed:" with a reason. Outside a git repo, or with
no main branch to compare with, it allows the stop.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import PurePosixPath

BASE_BRANCHES = ("origin/main", "main", "origin/master", "master")
IGNORED_PREFIXES = (".claude/", ".venv/", "venv/", "docs/")
ESCAPE = "no test needed:"


def git(cwd: str, *args: str) -> str | None:
    try:
        result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def is_test(path: str) -> bool:
    p = PurePosixPath(path)
    name = p.name
    return (
        bool({"tests", "test"} & set(p.parts[:-1]))
        or name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
    )


def changed_files(cwd: str) -> set[str] | None:
    """Repo-relative paths added or modified on this branch (deletions don't count)."""
    root = git(cwd, "rev-parse", "--show-toplevel")
    if not root:
        return None
    base = None
    for branch in BASE_BRANCHES:
        if git(root, "rev-parse", "--verify", "--quiet", branch):
            base = git(root, "merge-base", branch, "HEAD")
            break
    if not base:
        return None
    names = set((git(root, "diff", "--name-only", "--diff-filter=d", base) or "").splitlines())
    names |= set((git(root, "ls-files", "--others", "--exclude-standard") or "").splitlines())
    return {n for n in names if n}


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    if not isinstance(data, dict) or data.get("stop_hook_active"):
        return 0
    if ESCAPE in (data.get("last_assistant_message") or "").lower():
        return 0

    changed = changed_files(data.get("cwd") or ".")
    if not changed:
        return 0
    python = [p for p in changed if p.endswith(".py") and not p.startswith(IGNORED_PREFIXES)]
    source = sorted(p for p in python if not is_test(p))
    if not source or any(is_test(p) for p in python):
        return 0

    print(json.dumps({
        "decision": "block",
        "reason": (
            f"Python source changed on this branch ({', '.join(source[:5])}) but no test file "
            "changed. Add or update a test that proves the new behavior and run the test "
            "command, then finish. If this change truly needs no test, say 'No test needed:' "
            "followed by the reason in your final message."
        ),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
