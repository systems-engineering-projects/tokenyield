#!/usr/bin/env python3
"""PreToolUse hook for the test-writer subagent: allow edits to test files only.

Registered in the frontmatter of .claude/agents/test-writer.md, so it runs only
while that subagent is active. Exit 2 blocks the Edit/Write and shows stderr to
Claude; exit 0 lets it through. Malformed input is never blocked.

Allowed: anything under a `tests/` or `test/` folder, `test_*.py`, `*_test.py`,
`conftest.py`, and `.md` files inside a `plans/` folder (the test-writer adds a
Tests table to the plan). It does not stop writes made through Bash.
"""
from __future__ import annotations

import json
import sys
from pathlib import PurePosixPath

TEST_DIRS = {"tests", "test"}


def is_allowed(path: str) -> bool:
    p = PurePosixPath(path)
    folders = set(p.parts[:-1])
    name = p.name
    if folders & TEST_DIRS:
        return True
    if name == "conftest.py" or (name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))):
        return True
    return name.endswith(".md") and "plans" in folders


def main() -> int:
    try:
        data = json.load(sys.stdin)
        path = (data.get("tool_input") or {}).get("file_path") or ""
    except (json.JSONDecodeError, AttributeError):
        return 0
    if not path or is_allowed(path):
        return 0
    print(
        f"Blocked: the test-writer may only edit test files (and the plan's Tests section), not {path}.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
