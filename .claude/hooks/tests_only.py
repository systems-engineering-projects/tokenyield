#!/usr/bin/env python3
"""PreToolUse hook for the test-writer subagent: allow edits to test files only.

Registered in the frontmatter of .claude/agents/test-writer.md, so it runs only
while that subagent is active. It checks Edit, Write, MultiEdit and NotebookEdit.
Exit 2 blocks the edit and shows stderr to Claude; exit 0 lets it through.
Malformed input is never blocked.

Allowed, inside the project folder ($CLAUDE_PROJECT_DIR, else the payload's
cwd): anything under a `tests/` or `test/` folder, `test_*.py`, `*_test.py` and
`conftest.py`. Folders above the project don't count, so a checkout that lives
under a folder named `test` gets no free pass, and files outside the project are
blocked. Anywhere: a `.md` file directly inside a `plans/` folder (the
test-writer adds a Tests table to the plan, which usually lives in
~/.claude/plans/). Paths are normalized first, and any path that still climbs
out with `..` is blocked. It does not stop writes made through Bash.
"""
from __future__ import annotations

import json
import os
import posixpath
import sys
from pathlib import PurePosixPath

TEST_DIRS = {"tests", "test"}


def is_allowed(path: str, project: str | None = None) -> bool:
    """True if the test-writer may edit `path`, judged relative to `project`."""
    p = PurePosixPath(posixpath.normpath(path))
    if ".." in p.parts:
        return False
    if p.suffix == ".md" and p.parent.name == "plans":
        return True
    if project and p.is_absolute():
        try:
            p = p.relative_to(posixpath.normpath(project))
        except ValueError:
            return False  # outside the project
    name = p.name
    if set(p.parts[:-1]) & TEST_DIRS:
        return True
    return name == "conftest.py" or (
        name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))
    )


def main() -> int:
    try:
        data = json.load(sys.stdin)
        tool_input = data.get("tool_input") or {}
        path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        project = os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd")
    except (json.JSONDecodeError, AttributeError):
        return 0
    if not path or is_allowed(path, project):
        return 0
    print(
        f"Blocked: the test-writer may only edit test files (and the plan's Tests section), not {path}.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
