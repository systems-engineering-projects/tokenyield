"""Tests for the PreToolUse hook that limits the test-writer to test files
(.claude/hooks/tests_only.py).

Each test pipes the JSON that Claude Code sends to the hook and checks the
exit code: 2 blocks the edit, 0 lets it through.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "tests_only.py"


def run_raw(stdin: str) -> subprocess.CompletedProcess:
    # Python exits 2 for a missing script, which would look like a "block".
    assert SCRIPT.exists(), f"hook script missing: {SCRIPT}"
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=10,
    )


def run_path(path, tool="Write") -> subprocess.CompletedProcess:
    return run_raw(json.dumps({"tool_name": tool, "tool_input": {"file_path": path}}))


@pytest.mark.parametrize("tool", ["Edit", "Write"])
@pytest.mark.parametrize(
    "path",
    [
        "/repo/tests/test_ether.py",
        "tests/test_ether.py",
        "/repo/tests/unit/helper.py",
        "/repo/test/test_x.py",
        "/repo/pkg/test_thing.py",
        "test_thing.py",
        "/repo/pkg/thing_test.py",
        "/repo/conftest.py",
        "conftest.py",
        "/repo/tests/conftest.py",
    ],
)
def test_test_paths_are_allowed(path, tool):
    result = run_path(path, tool)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "path",
    [
        "/Users/x/.claude/plans/foo.md",
        "/Users/x/.claude/plans/some-long-plan-name.md",
        "plans/foo.md",
    ],
)
def test_plan_markdown_is_allowed(path):
    result = run_path(path, "Edit")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "path",
    [
        "/repo/tokenyield/ether.py",
        "tokenyield/ether.py",
        "/repo/CLAUDE.md",
        "CLAUDE.md",
        "/repo/.claude/settings.json",
        ".claude/settings.json",
        "/repo/tokenyield/harness.py",
        "/repo/docs/results.md",
    ],
)
def test_source_and_config_paths_are_blocked(path):
    result = run_path(path)
    assert result.returncode == 2
    assert result.stderr.strip() != ""


def test_python_file_inside_plans_is_blocked():
    result = run_path("/Users/x/.claude/plans/evil.py")
    assert result.returncode == 2


def test_non_test_markdown_outside_plans_is_blocked():
    assert run_path("/repo/README.md").returncode == 2


@pytest.mark.parametrize(
    "payload",
    [
        {"tool_name": "Write", "tool_input": {}},
        {"tool_name": "Write", "tool_input": {"file_path": ""}},
        {"tool_name": "Write"},
    ],
)
def test_missing_or_empty_file_path_is_allowed(payload):
    assert run_raw(json.dumps(payload)).returncode == 0


@pytest.mark.parametrize("stdin", ["not json", "", "{"])
def test_bad_json_is_allowed(stdin):
    assert run_raw(stdin).returncode == 0


@pytest.mark.parametrize(
    "path",
    [
        "tests/../tokenyield/ether.py",
        "/repo/tests/../tokenyield/ether.py",
        "plans/../CLAUDE.md",
        "/Users/x/.claude/plans/../../repo/CLAUDE.md",
        "../tests/test_outside_project.py",
    ],
)
def test_dotdot_paths_cannot_escape_the_allow_list(path):
    result = run_path(path, "Edit")
    assert result.returncode == 2
    assert result.stderr.strip() != ""


@pytest.mark.parametrize("tool", ["MultiEdit", "NotebookEdit"])
def test_other_edit_tools_are_checked(tool):
    assert run_path("/repo/tokenyield/ether.py", tool).returncode == 2
    assert run_path("/repo/tests/test_ether.py", tool).returncode == 0


def test_notebook_path_is_checked():
    payload = {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": "/repo/analysis.ipynb"}}
    assert run_raw(json.dumps(payload)).returncode == 2
    payload["tool_input"]["notebook_path"] = "/repo/tests/scratch.ipynb"
    assert run_raw(json.dumps(payload)).returncode == 0


def test_test_writer_frontmatter_matches_all_edit_tools():
    agent = Path(__file__).resolve().parent.parent / ".claude" / "agents" / "test-writer.md"
    frontmatter = agent.read_text().split("---")[1]
    assert 'matcher: "Edit|Write|MultiEdit|NotebookEdit"' in frontmatter
    assert "tests_only.py" in frontmatter


@pytest.fixture(autouse=True)
def _no_inherited_project_dir(monkeypatch):
    """Keep the tests above independent of the session running pytest."""
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)


def run_in_project(path, project, via="env", tool="Edit") -> subprocess.CompletedProcess:
    """Run the hook with the project folder given by env var or by the payload's cwd."""
    payload = {"tool_name": tool, "tool_input": {"file_path": path}}
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    if via == "env":
        env["CLAUDE_PROJECT_DIR"] = project
    else:
        payload["cwd"] = project
    assert SCRIPT.exists(), f"hook script missing: {SCRIPT}"
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=10,
        env=env,
    )


PROJECT_UNDER_TEST_DIR = "/home/me/test/proj"


@pytest.mark.parametrize("via", ["env", "cwd"])
@pytest.mark.parametrize(
    "path",
    [
        "/home/me/test/proj/tokenyield/ether.py",
        "/home/me/test/proj/CLAUDE.md",
        "tokenyield/ether.py",
    ],
)
def test_test_folder_above_the_project_does_not_allow_source_edits(path, via):
    result = run_in_project(path, PROJECT_UNDER_TEST_DIR, via)
    assert result.returncode == 2
    assert result.stderr.strip() != ""


@pytest.mark.parametrize("via", ["env", "cwd"])
@pytest.mark.parametrize(
    "path",
    [
        "/home/me/test/proj/tests/test_ether.py",
        "/home/me/test/proj/tokenyield/test_ether.py",
        "/home/me/test/proj/conftest.py",
        "tests/test_ether.py",
    ],
)
def test_test_paths_inside_the_project_are_allowed(path, via):
    result = run_in_project(path, PROJECT_UNDER_TEST_DIR, via)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "path",
    [
        "/other/tests/test_x.py",
        "/home/me/test/proj-other/tests/test_x.py",
    ],
)
def test_test_files_outside_the_project_are_blocked(path):
    assert run_in_project(path, PROJECT_UNDER_TEST_DIR).returncode == 2


def test_plan_file_outside_the_project_is_allowed():
    result = run_in_project("/home/me/.claude/plans/my-plan.md", PROJECT_UNDER_TEST_DIR)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "path",
    [
        "/home/me/plans/proj/CLAUDE.md",
        "/home/me/test/proj/docs/plans/notes/readme.md",
    ],
)
def test_markdown_merely_below_a_plans_folder_is_blocked(path):
    assert run_in_project(path, PROJECT_UNDER_TEST_DIR).returncode == 2


def test_env_project_dir_wins_over_payload_cwd():
    payload = {
        "tool_name": "Edit",
        "tool_input": {"file_path": "/home/me/test/proj/tokenyield/ether.py"},
        "cwd": "/home/me/test/proj/tests",
    }
    env = dict(os.environ, CLAUDE_PROJECT_DIR=PROJECT_UNDER_TEST_DIR)
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=10,
        env=env,
    )
    assert result.returncode == 2
