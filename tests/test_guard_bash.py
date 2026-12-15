"""Tests for the PreToolUse Bash guard hook (.claude/hooks/guard_bash.py).

Each test pipes the JSON that Claude Code sends to the hook and checks the
exit code: 2 blocks the command, 0 lets it run.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "guard_bash.py"


def run_guard(payload: dict) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=10,
    )


def run_command(cmd: str) -> subprocess.CompletedProcess:
    return run_guard({"tool_name": "Bash", "tool_input": {"command": cmd}})


@pytest.mark.parametrize(
    "cmd",
    [
        "cat .env",
        "cat secrets/key.pem",
        "rm -r tmpdir",
        "rm -rf tmpdir",
        "rm -fr tmpdir",
        "git clean -fd",
        "git push origin main --force",
    ],
)
def test_blocked_commands_exit_2(cmd):
    result = run_command(cmd)
    assert result.returncode == 2
    assert "Blocked by project policy" in result.stderr


@pytest.mark.parametrize(
    "cmd",
    [
        "ls",
        "rm file.txt",
        "git push origin main",
        ".venv/bin/python -m pytest -q",
    ],
)
def test_benign_commands_exit_0(cmd):
    result = run_command(cmd)
    assert result.returncode == 0
    assert result.stderr == ""


def test_missing_command_is_allowed():
    result = run_guard({"tool_name": "Bash", "tool_input": {}})
    assert result.returncode == 0


@pytest.mark.parametrize(
    "cmd",
    [
        "gh pr edit 5 --add-label tests-change-approved",
        "gh issue edit 5 --add-label tests-change-approved",
        "gh api repos/o/r/issues/5/labels -f 'labels[]=tests-change-approved'",
        "gh label create tests-change-approved",
        "cd x && gh pr edit 5 --add-label tests-change-approved",
    ],
)
def test_gh_commands_naming_the_approval_label_are_blocked(cmd):
    result = run_command(cmd)
    assert result.returncode == 2
    assert "Blocked by project policy" in result.stderr


@pytest.mark.parametrize(
    "cmd",
    [
        "gh pr edit 5 --add-label bug",
        "gh pr view 5",
        "gh pr create --title t --body-file body.md",
        "grep tests-change-approved CLAUDE.md",
        "cat .github/workflows/approved-tests.yml",
    ],
)
def test_ordinary_gh_and_label_mentions_without_gh_are_allowed(cmd):
    result = run_command(cmd)
    assert result.returncode == 0
    assert result.stderr == ""
