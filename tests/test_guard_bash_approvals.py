"""Review follow-up tests (F1-F4) for the Bash guard (.claude/hooks/guard_bash.py).

tests/test_guard_bash.py is already approved and must not change, so the new
cases live here. Each test pipes the JSON Claude Code sends to the hook and
checks the exit code: 2 blocks the command, 0 lets it run.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "guard_bash.py"


def run_command(cmd: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}),
        capture_output=True,
        text=True,
        timeout=10,
    )


def assert_blocked(cmd: str) -> None:
    result = run_command(cmd)
    assert result.returncode == 2, f"expected block for: {cmd!r}"
    assert "Blocked by project policy" in result.stderr


def assert_allowed(cmd: str) -> None:
    result = run_command(cmd)
    assert result.returncode == 0, f"expected allow for: {cmd!r}\n{result.stderr}"
    assert result.stderr == ""


# F1: the word gh and the label together, any order, any line.
@pytest.mark.parametrize(
    "cmd",
    [
        "echo tests-change-approved; gh pr view 5",
        "echo tests-change-approved && gh pr edit 5 --add-label bug",
        "gh pr edit 5 \\\n  --add-label tests-change-approved",
        "gh pr edit 5\n--add-label tests-change-approved",
        "LABEL=tests-change-approved\ngh pr edit 5 --add-label \"$LABEL\"",
        "LABEL=tests-change-approved; gh pr edit 5 --add-label \"$LABEL\"",
        "L=tests-change-approved && gh issue edit 5 --add-label \"$L\"",
        "gh label create \\\n tests-change-approved",
        "tests-change-approved\ngh pr view 5",
    ],
)
def test_f1_gh_and_label_in_either_order_or_on_different_lines_are_blocked(cmd):
    assert_blocked(cmd)


@pytest.mark.parametrize(
    "cmd",
    [
        "grep tests-change-approved CLAUDE.md",
        "echo tests-change-approved",
        "gh pr view 5",
        "gh pr edit 5 --add-label bug",
        "gh pr view 5\necho done",
    ],
)
def test_f1_label_without_gh_or_gh_without_label_is_allowed(cmd):
    assert_allowed(cmd)


@pytest.mark.parametrize(
    "cmd",
    [
        "cat .github/workflows/approved-tests.yml tests-change-approved",
        "ls .github\ngrep tests-change-approved CLAUDE.md",
        "grep tests-change-approved .github/scripts/check_approved_tests.py",
        "echo tests-change-approved > notes.txt # ghost",
    ],
)
def test_f1_dot_github_does_not_count_as_the_word_gh(cmd):
    assert_allowed(cmd)


# F2: the short force flag on git push.
@pytest.mark.parametrize(
    "cmd",
    [
        "git push -f",
        "git push -f origin my-feature",
        "git push origin my-feature -f",
        "git push origin -f my-feature",
        "git push -uf origin my-feature",
        "git push -fu origin my-feature",
        "git push -u -f origin my-feature",
    ],
)
def test_f2_short_force_flag_on_git_push_is_blocked(cmd):
    assert_blocked(cmd)


# F3: a refspec starting with + forces the push.
@pytest.mark.parametrize(
    "cmd",
    [
        "git push origin +branch",
        "git push origin +HEAD:branch",
        "git push -u origin +my-feature",
        "git push origin main +branch",
    ],
)
def test_f3_plus_refspec_on_git_push_is_blocked(cmd):
    assert_blocked(cmd)


# F4: ordinary pushes stay allowed.
@pytest.mark.parametrize(
    "cmd",
    [
        "git push -u origin my-feature",
        "git push origin my-feature",
        "git push origin feature-fix",
        "git push origin fix-f-bug",
        "git push origin my-f",
        "git push origin my+branch",
        "git push origin HEAD:my+branch",
        "git push origin a+",
    ],
)
def test_f4_ordinary_pushes_and_branch_names_with_f_or_plus_are_allowed(cmd):
    assert_allowed(cmd)


@pytest.mark.parametrize(
    "cmd",
    [
        "ls -f && git push origin my-feature",
        "ls -f; git push origin my-feature",
        "ls -f | cat\ngit push origin my-feature",
        "ls -f\ngit push origin my-feature",
        "git fetch origin +refs/heads/main:refs/remotes/origin/main && git push origin my-feature",
        "echo +1; git push origin my-feature",
        "git push origin my-feature && git branch -f old HEAD",
        "git push origin my-feature; ls -f",
        "git push origin my-feature | grep -f patterns.txt",
        "git push origin my-feature\nls -f",
        "git push origin my-feature && echo +1",
        "git push origin my-feature\ngit fetch origin +refs/heads/main:refs/remotes/origin/main",
    ],
)
def test_f4_flag_or_plus_in_a_chained_command_does_not_block_the_push(cmd):
    assert_allowed(cmd)


@pytest.mark.parametrize(
    "cmd",
    [
        "cd tmpdir && git push -f origin my-feature",
        "ls -f; git push -f origin my-feature",
        "ls\ngit push -uf origin my-feature",
        "git push origin +my-feature && ls",
        "git push -f origin my-feature; ls",
        "echo hi | git push origin +my-feature",
    ],
)
def test_f4_force_push_is_still_blocked_when_chained_with_other_commands(cmd):
    assert_blocked(cmd)
