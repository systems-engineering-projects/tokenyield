#!/usr/bin/env python3
"""Check that a branch only touches the files its plan said it would.

The plan lists the files it expects to change in a "## Files" section, one
path or glob per bullet, e.g.  - `src/app/cli.py`   or   - `tests/test_*.py`.

Modes:
  check-scope.py --from-plan PLAN.md
      Copy the plan's "## Files" list to .claude/expected-files/<branch>.txt
      (gitignored, one file per branch). Exit 1 if the plan has no such list.
  check-scope.py
      Compare the files changed on this branch (vs. where it left main, plus
      untracked files) with that list. Prints one "Files:" line for the
      approval card. Exit 0 on a match, 1 on extra files or a missing list.
  check-scope.py --hook
      PreToolUse hook for Bash. Only acts on `gh pr create`: exit 2 (block)
      when the check fails, with the reason on stderr. It counts only
      committed changes, because nothing else goes into the PR. Anything else, bad
      input, or no git repo exits 0, so the hook never blocks normal work.

Globs: `*` stays inside one folder, `**` crosses folders, a trailing `/`
means everything under that folder.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

LIST_DIR = Path(".claude") / "expected-files"
ALWAYS_ALLOWED = ("CHANGELOG.md",)
IGNORED_PREFIXES = (".claude/expected-files/",)
PR_CREATE = re.compile(r"\bgh\s+pr\s+create\b")
BASE_BRANCHES = ("origin/main", "main", "origin/master", "master")


class ScopeError(Exception):
    """The check could not run, e.g. no list for this branch."""


def git(cwd: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def repo_root(start: Path) -> Path | None:
    top = git(start, "rev-parse", "--show-toplevel")
    return Path(top) if top else None


def list_path(root: Path) -> Path:
    branch = git(root, "rev-parse", "--abbrev-ref", "HEAD") or "HEAD"
    return root / LIST_DIR / (branch.replace("/", "__") + ".txt")


def parse_plan_files(text: str) -> list[str] | None:
    """Return the entries under "## Files", or None if there is no such section."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if re.fullmatch(r"##\s+Files\s*", line.strip(), re.IGNORECASE)), None)
    if start is None:
        return None
    entries = []
    for line in lines[start + 1:]:
        if re.match(r"#{1,2}\s", line):
            break
        bullet = re.match(r"\s*[-*]\s+(.*)", line)
        if not bullet:
            continue
        body = bullet.group(1)
        quoted = re.search(r"`([^`]+)`", body)
        entry = quoted.group(1) if quoted else (body.split() or [""])[0]
        if entry:
            entries.append(entry.strip())
    return entries


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    if pattern.endswith("/"):
        pattern += "**"
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def changed_files(root: Path, committed_only: bool = False) -> list[str]:
    base = None
    for branch in BASE_BRANCHES:
        if git(root, "rev-parse", "--verify", "--quiet", branch):
            base = git(root, "merge-base", branch, "HEAD")
            break
    if not base:
        raise ScopeError("can't find the main branch to compare with")
    if committed_only:
        names = set((git(root, "diff", "--name-only", base, "HEAD") or "").splitlines())
    else:
        names = set((git(root, "diff", "--name-only", base) or "").splitlines())
        names |= set((git(root, "ls-files", "--others", "--exclude-standard") or "").splitlines())
    return sorted(n for n in names
                  if n and n not in ALWAYS_ALLOWED and not n.startswith(IGNORED_PREFIXES))


def extra_files(root: Path, committed_only: bool = False) -> tuple[list[str], list[str]]:
    """Return (changed, extras). Raises ScopeError if the check can't run."""
    path = list_path(root)
    if not path.is_file():
        raise ScopeError(f"no expected-files list for this branch ({path.relative_to(root)}); "
                         "run check-scope.py --from-plan <plan.md>")
    patterns = [glob_to_regex(p) for p in path.read_text().split() if p]
    changed = changed_files(root, committed_only)
    return changed, [f for f in changed if not any(p.match(f) for p in patterns)]


def card_line(changed: list[str], extras: list[str]) -> str:
    if extras:
        return f"Files:     {len(changed)} changed — ⚠️ extra: {', '.join(extras)}"
    return f"Files:     {len(changed)} changed — ✅ match plan"


def cmd_from_plan(root: Path, plan: Path) -> int:
    try:
        entries = parse_plan_files(plan.read_text())
    except OSError as exc:
        print(f"check-scope: can't read {plan}: {exc}", file=sys.stderr)
        return 1
    if not entries:
        print(f"check-scope: {plan} has no '## Files' list (or it is empty)", file=sys.stderr)
        return 1
    path = list_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(entries) + "\n")
    print(f"Wrote {len(entries)} expected files to {path.relative_to(root)}")
    return 0


def cmd_check(root: Path) -> int:
    try:
        changed, extras = extra_files(root)
    except ScopeError as exc:
        print(f"Files:     ⚠️ can't check: {exc}")
        return 1
    print(card_line(changed, extras))
    return 1 if extras else 0


def cmd_hook() -> int:
    try:
        data = json.load(sys.stdin)
        command = (data.get("tool_input") or {}).get("command") or ""
    except (json.JSONDecodeError, AttributeError):
        return 0
    if not PR_CREATE.search(command):
        return 0
    start = Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".")
    root = repo_root(start)
    if root is None:
        return 0
    try:
        changed, extras = extra_files(root, committed_only=True)
    except ScopeError as exc:
        reason = str(exc)
    else:
        if not extras:
            return 0
        reason = card_line(changed, extras)
    print(f"PR blocked by check-scope: {reason}\n"
          "Stop and show the user the approval card with ⚠️ on the Files line. "
          "Add a file to the expected list only after the user approves it.",
          file=sys.stderr)
    return 2


def main(argv: list[str]) -> int:
    if argv[:1] == ["--hook"]:
        return cmd_hook()
    root = repo_root(Path.cwd())
    if root is None:
        print("check-scope: not inside a git repository", file=sys.stderr)
        return 1
    if argv[:1] == ["--from-plan"] and len(argv) == 2:
        return cmd_from_plan(root, Path(argv[1]).expanduser())
    if not argv:
        return cmd_check(root)
    print(__doc__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
