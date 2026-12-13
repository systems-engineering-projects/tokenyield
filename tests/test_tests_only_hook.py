"""Tests for the PreToolUse hook that limits the test-writer to test files
(.claude/hooks/tests_only.py).

Each test pipes the JSON that Claude Code sends to the hook and checks the
exit code: 2 blocks the edit, 0 lets it through.
"""

import json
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
