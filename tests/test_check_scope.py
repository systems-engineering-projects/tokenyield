"""Tests for .claude/hooks/check-scope.py. Run: python3 -m unittest discover -s tests -v"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / ".claude" / "hooks" / "check-scope.py"


def sh(cwd: Path, *args: str) -> None:
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


class RepoCase(unittest.TestCase):
    """Each test gets a git repo with one commit on main and a feature branch."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        sh(self.root, "git", "init", "-q", "-b", "main")
        sh(self.root, "git", "config", "user.email", "t@example.com")
        sh(self.root, "git", "config", "user.name", "t")
        self.write("README.md", "hi\n")
        sh(self.root, "git", "add", "-A")
        sh(self.root, "git", "commit", "-q", "-m", "init")
        sh(self.root, "git", "switch", "-q", "-c", "feature/x")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, rel: str, text: str = "x\n") -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self) -> None:
        sh(self.root, "git", "add", "-A")
        # --no-verify: a global pre-commit hook must not run in the throwaway repo
        sh(self.root, "git", "commit", "-q", "--no-verify", "-m", "change")

    def expect(self, *entries: str) -> None:
        self.write(".claude/expected-files/feature__x.txt", "\n".join(entries) + "\n")

    def run_script(self, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)}
        return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.root, env=env,
                              input=stdin, capture_output=True, text=True, timeout=30)

    def hook(self, command: str) -> subprocess.CompletedProcess:
        return self.run_script("--hook", stdin=json.dumps({"tool_input": {"command": command}}))


class CheckMode(RepoCase):
    def test_changes_matching_the_list_pass(self) -> None:
        self.write("src/app.py")
        self.commit()
        self.expect("src/app.py")
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("1 changed — ✅ match plan", result.stdout)

    def test_extra_file_fails_and_is_named(self) -> None:
        self.write("src/app.py")
        self.write("src/stray.py")
        self.commit()
        self.expect("src/app.py")
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("⚠️ extra: src/stray.py", result.stdout)
        self.assertNotIn("src/app.py", result.stdout.split("extra:")[1])

    def test_globs_match_within_and_across_folders(self) -> None:
        self.write("tests/test_a.py")
        self.write("docs/guide/deep/page.md")
        self.write("pkg/sub/mod.py")
        self.commit()
        self.expect("tests/test_*.py", "docs/", "pkg/**/*.py")
        self.assertEqual(self.run_script().returncode, 0)

    def test_single_star_does_not_cross_folders(self) -> None:
        self.write("tests/unit/test_a.py")
        self.commit()
        self.expect("tests/*.py")
        self.assertEqual(self.run_script().returncode, 1)

    def test_untracked_files_count_as_changed(self) -> None:
        self.expect("src/app.py")
        self.write("src/app.py")
        self.write("notes.txt")  # never added to git
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("notes.txt", result.stdout)

    def test_changelog_is_always_allowed(self) -> None:
        self.write("CHANGELOG.md")
        self.write("src/app.py")
        self.commit()
        self.expect("src/app.py")
        self.assertEqual(self.run_script().returncode, 0)

    def test_missing_list_fails(self) -> None:
        self.write("src/app.py")
        self.commit()
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("no expected-files list", result.stdout)


class FromPlanMode(RepoCase):
    def test_plan_files_section_is_copied_to_branch_list(self) -> None:
        plan = self.root / "plan.md"
        plan.write_text(
            "# Plan\n\n## Files\n- `src/app.py`: new flag\n* tests/test_app.py\n\n"
            "Some prose that is not a bullet.\n\n### Sub-heading keeps going\n- `docs/`\n\n"
            "## Tests\n- `not/this.py`\n"
        )
        result = self.run_script("--from-plan", str(plan))
        self.assertEqual(result.returncode, 0, result.stderr)
        listed = (self.root / ".claude/expected-files/feature__x.txt").read_text().split()
        self.assertEqual(listed, ["src/app.py", "tests/test_app.py", "docs/"])

    def test_plan_without_files_section_fails(self) -> None:
        plan = self.root / "plan.md"
        plan.write_text("# Plan\n\n## Tests\n- `tests/test_app.py`\n")
        result = self.run_script("--from-plan", str(plan))
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.root / ".claude/expected-files").exists())


class HookMode(RepoCase):
    def test_non_pr_commands_are_ignored(self) -> None:
        self.write("src/stray.py")
        self.commit()  # no list at all, which would fail a PR
        self.assertEqual(self.hook("git status && pytest -q").returncode, 0)

    def test_pr_create_with_extra_files_is_blocked(self) -> None:
        self.write("src/stray.py")
        self.commit()
        self.expect("src/app.py")
        result = self.hook("git push -u origin feature/x && gh pr create --fill")
        self.assertEqual(result.returncode, 2)
        self.assertIn("src/stray.py", result.stderr)

    def test_pr_create_without_list_is_blocked(self) -> None:
        self.write("src/app.py")
        self.commit()
        result = self.hook("gh pr create --fill")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--from-plan", result.stderr)

    def test_pr_create_matching_list_is_allowed(self) -> None:
        self.write("src/app.py")
        self.commit()
        self.expect("src/app.py")
        self.assertEqual(self.hook("gh pr create --fill").returncode, 0)

    def test_pr_hook_ignores_uncommitted_and_untracked_files(self) -> None:
        self.write("src/app.py")
        self.commit()
        self.expect("src/app.py")
        self.write("scratch.txt")  # untracked: never part of the PR
        self.write("README.md", "edited but not committed\n")
        self.assertEqual(self.hook("gh pr create --fill").returncode, 0)

    def test_bad_json_is_allowed(self) -> None:
        self.assertEqual(self.run_script("--hook", stdin="not json").returncode, 0)

    def test_outside_a_git_repo_is_allowed(self) -> None:
        with tempfile.TemporaryDirectory() as other:
            env = {**os.environ, "CLAUDE_PROJECT_DIR": other}
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--hook"], cwd=other, env=env, text=True,
                input=json.dumps({"tool_input": {"command": "gh pr create"}}),
                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
