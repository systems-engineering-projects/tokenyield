#!/usr/bin/env python3
"""Fail a PR that changes tests after they were approved.

The commit that adds approved tests ends with the trailer "Approved-Tests: yes".
Each file in such a commit must be identical at the PR's head to the version in
the first marked commit that touched it. A later marked commit can add files,
but can't re-approve an edit to a file that is already approved.

Usage: check_approved_tests.py --base origin/main --head HEAD [--allow-changes]

--allow-changes reports changed tests without failing. CI passes it when a person
has added the "tests-change-approved" label to the PR.

Exit codes: 0 pass, 1 approved tests changed, 2 the check could not run.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

TRAILER = "Approved-Tests"
TEST_DIR = "tests/"


class CheckError(Exception):
    """Git could not answer, so the result is unknown."""


def git(*args: str) -> str:
    try:
        result = subprocess.run(["git", *args], capture_output=True)
    except OSError as exc:
        raise CheckError(f"can't run git: {exc}") from exc
    if result.returncode != 0:
        detail = os.fsdecode(result.stderr).strip() or f"exit code {result.returncode}"
        raise CheckError(f"git {args[0]} failed: {detail}")
    return os.fsdecode(result.stdout)


def resolve_commit(ref: str) -> str:
    try:
        return git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()
    except CheckError as exc:
        raise CheckError(f"can't find commit {ref!r} ({exc})") from exc


def merge_base(base: str, head: str) -> str:
    try:
        return git("merge-base", base, head).strip()
    except CheckError as exc:
        raise CheckError("base and head share no history (is this a shallow clone?)") from exc


def marked_commits(start: str, head: str) -> list[str]:
    """Commits in start..head with the approval trailer, oldest first."""
    log = git("log", "-z", "--reverse", "--topo-order", "--no-merges",
              f"--format=%H %(trailers:key={TRAILER},valueonly)", f"{start}..{head}")
    marked = []
    for record in log.split("\0"):
        commit, _, values = record.partition(" ")
        if "yes" in values.lower().split():
            marked.append(commit)
    return marked


def changed_paths(old: str, new: str) -> list[str]:
    names = git("diff", "--name-only", "--no-renames", "-z", old, new)
    return [name for name in names.split("\0") if name]


def blobs(commit: str) -> dict[str, str]:
    """Map every file path in a commit to its blob id."""
    result = {}
    for entry in git("ls-tree", "-r", "-z", "--full-tree", commit).split("\0"):
        if entry:
            info, path = entry.split("\t", 1)
            result[path] = info.split()[2]
    return result


def changed_approved_files(marked: list[str], head: str) -> list[str]:
    approved: dict[str, str | None] = {}
    for commit in marked:
        tree = blobs(commit)
        for path in changed_paths(f"{commit}^", commit):
            approved.setdefault(path, tree.get(path))
    current = blobs(head)
    return sorted(path for path, blob in approved.items() if current.get(path) != blob)


def printable(path: str) -> str:
    """Keep control characters in a file name from forging CI log commands."""
    return "".join(char if char.isprintable() else "?" for char in path)


def warn(message: str) -> None:
    prefix = "::warning::" if os.environ.get("GITHUB_ACTIONS") == "true" else "Warning: "
    print(prefix + message)


def run(base_ref: str, head_ref: str, allow_changes: bool) -> int:
    head = resolve_commit(head_ref)
    start = merge_base(resolve_commit(base_ref), head)
    marked = marked_commits(start, head)

    if not marked:
        if any(path.startswith(TEST_DIR) for path in changed_paths(start, head)):
            warn(f"files under {TEST_DIR} changed, but no commit has the "
                 f"'{TRAILER}: yes' trailer, so approved tests can't be checked.")
        else:
            print("No approved tests on this branch, and no test changes.")
        return 0

    changed = changed_approved_files(marked, head)
    if not changed:
        print(f"Approved tests are unchanged ({len(marked)} marked commit(s)).")
        return 0

    if allow_changes:
        warn("approved tests changed, and the change was allowed:")
    else:
        print("Approved tests changed after they were approved:")
    for path in changed:
        print(f"  {printable(path)}")
    if allow_changes:
        return 0
    print("Restore these files, or ask a maintainer to review the change and add the "
          "'tests-change-approved' label to the PR.")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fail if approved tests changed.")
    parser.add_argument("--base", required=True, help="branch the PR merges into")
    parser.add_argument("--head", required=True, help="last commit of the PR")
    parser.add_argument("--allow-changes", action="store_true",
                        help="list changed tests without failing")
    args = parser.parse_args(argv)
    try:
        return run(args.base, args.head, args.allow_changes)
    except CheckError as exc:
        print(f"Couldn't check approved tests: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
