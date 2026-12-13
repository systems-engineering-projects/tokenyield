"""Tests for the Stop hook that requires a test change alongside source changes
(.claude/hooks/require_tests.py).

Blocking means exit 0 with a JSON {"decision": "block", "reason": ...} on
stdout. Allowing means exit 0 with empty stdout.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "require_tests.py"


def sh(cwd: Path, *args: str) -> None:
    subprocess.run(args, cwd=cwd, check=True, capture_output=True, timeout=30)


def write(root: Path, rel: str, text: str = "x = 1\n") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def commit(root: Path, msg: str = "change") -> None:
    sh(root, "git", "add", "-A")
    # --no-verify: a global pre-commit hook must not run in the throwaway repo
    sh(root, "git", "commit", "-q", "--no-verify", "-m", msg)


@pytest.fixture
def repo(tmp_path):
    """Git repo with one commit on main, then a feature branch."""
    sh(tmp_path, "git", "init", "-q", "-b", "main")
    sh(tmp_path, "git", "config", "user.email", "t@example.com")
    sh(tmp_path, "git", "config", "user.name", "t")
    sh(tmp_path, "git", "config", "commit.gpgsign", "false")
    write(tmp_path, "README.md", "hi\n")
    commit(tmp_path, "init")
    sh(tmp_path, "git", "switch", "-q", "-c", "feature/x")
    return tmp_path


def run_hook(cwd, **extra) -> subprocess.CompletedProcess:
    payload = {"cwd": str(cwd), "stop_hook_active": False, "last_assistant_message": "Done."}
    payload.update(extra)
    assert SCRIPT.exists(), f"hook script missing: {SCRIPT}"
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=20,
    )


def assert_allowed(result):
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


def assert_blocked(result, *names):
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["decision"] == "block"
    for name in names:
        assert name in data["reason"]


def test_clean_branch_is_allowed(repo):
    assert_allowed(run_hook(repo))


def test_uncommitted_source_only_change_is_blocked(repo):
    write(repo, "tokenyield/app.py")
    sh(repo, "git", "add", "-A")
    assert_blocked(run_hook(repo), "tokenyield/app.py")


def test_modified_tracked_source_is_blocked(repo):
    write(repo, "tokenyield/app.py")
    commit(repo)  # committed on the branch with no test, then edited again
    write(repo, "tokenyield/app.py", "x = 2\n")
    assert_blocked(run_hook(repo), "tokenyield/app.py")


def test_untracked_new_source_is_blocked(repo):
    write(repo, "tokenyield/new_mod.py")  # never added to git
    assert_blocked(run_hook(repo), "tokenyield/new_mod.py")


def test_source_plus_test_change_is_allowed(repo):
    write(repo, "tokenyield/app.py")
    write(repo, "tests/test_app.py")
    assert_allowed(run_hook(repo))


def test_test_committed_earlier_then_source_edited_is_allowed(repo):
    write(repo, "tests/test_app.py")
    commit(repo, "tests first")
    write(repo, "tokenyield/app.py")
    assert_allowed(run_hook(repo))


def test_stop_hook_active_is_allowed(repo):
    write(repo, "tokenyield/app.py")
    assert_allowed(run_hook(repo, stop_hook_active=True))


@pytest.mark.parametrize(
    "message",
    [
        "No test needed: docstring-only change.",
        "all done. NO TEST NEEDED: renamed a variable",
        "no test needed: pure refactor",
    ],
)
def test_no_test_needed_escape_is_allowed_case_insensitive(repo, message):
    write(repo, "tokenyield/app.py")
    assert_allowed(run_hook(repo, last_assistant_message=message))


@pytest.mark.parametrize(
    "rel",
    [
        ".claude/hooks/something.py",
        "docs/conf.py",
        "docs/notes.md",
        "README.md",
        "data/config.json",
        "scripts/run.sh",
    ],
)
def test_ignored_dirs_and_non_python_changes_are_allowed(repo, rel):
    write(repo, rel)
    assert_allowed(run_hook(repo))


def test_cwd_not_a_git_repo_is_allowed(tmp_path):
    assert_allowed(run_hook(tmp_path))


def test_block_reason_mentions_escape_hatch(repo):
    write(repo, "tokenyield/app.py")
    result = run_hook(repo)
    assert "No test needed:" in json.loads(result.stdout)["reason"]


def test_deleting_source_without_test_is_allowed(repo):
    write(repo, "tokenyield/old.py")
    sh(repo, "git", "switch", "-q", "main")
    commit(repo, "add old module on main")
    sh(repo, "git", "switch", "-q", "-c", "feature/delete")
    (repo / "tokenyield" / "old.py").unlink()
    assert_allowed(run_hook(repo))


def test_cwd_in_subdirectory_still_filters_ignored_dirs(repo):
    write(repo, "docs/conf.py")  # untracked, under an ignored folder
    (repo / "tokenyield").mkdir()
    assert_allowed(run_hook(repo / "tokenyield"))


def test_cwd_in_subdirectory_still_sees_untracked_tests(repo):
    write(repo, "tokenyield/app.py")
    write(repo, "tests/test_app.py")
    assert_allowed(run_hook(repo / "tokenyield"))


def test_cwd_in_subdirectory_blocks_and_names_repo_relative_path(repo):
    write(repo, "tokenyield/app.py")
    assert_blocked(run_hook(repo / "tokenyield"), "tokenyield/app.py")
