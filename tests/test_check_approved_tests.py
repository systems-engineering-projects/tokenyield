"""Tests for .github/scripts/check_approved_tests.py, run against throwaway git repos."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".github" / "scripts" / "check_approved_tests.py"
WORKFLOW = ROOT / ".github" / "workflows" / "approved-tests.yml"


def clean_env() -> dict[str, str]:
    """Drop GIT_* so a surrounding git hook can't point the repo commands elsewhere."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def sh(cwd: Path, *args: str) -> None:
    subprocess.run(args, cwd=cwd, check=True, capture_output=True, env=clean_env())


class RepoCase(unittest.TestCase):
    """Each test gets a git repo with one commit on main and a feature branch."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        sh(self.root, "git", "init", "-q", "-b", "main")
        sh(self.root, "git", "config", "user.email", "t@example.com")
        sh(self.root, "git", "config", "user.name", "t")
        sh(self.root, "git", "config", "commit.gpgsign", "false")
        self.write("README.md", "hi\n")
        self.commit("init")
        sh(self.root, "git", "switch", "-q", "-c", "feature/x")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, rel: str, text: str = "x\n") -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, subject: str = "change", *paragraphs: str) -> None:
        sh(self.root, "git", "add", "-A")
        args = ["git", "commit", "-q", "--no-verify", "-m", subject]
        for para in paragraphs:
            args += ["-m", para]
        # --no-verify: a global pre-commit hook must not run in the throwaway repo
        sh(self.root, *args)

    def marked_commit(self) -> None:
        self.commit("Add approved tests", "Approved-Tests: yes")

    def run_script(self, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            cwd=cwd or self.root, env=clean_env(),
            capture_output=True, text=True, encoding="utf-8", timeout=60,
        )

    def check(self, *extra: str) -> tuple[int, str]:
        result = self.run_script("--base", "main", "--head", "HEAD", *extra)
        return result.returncode, result.stdout + result.stderr

    def approve_one_file(self, rel: str = "tests/test_a.py") -> None:
        self.write(rel, "def test_a():\n    assert True\n")
        self.marked_commit()


class ApprovedTestsUnchanged(RepoCase):
    def test_script_exists(self) -> None:
        self.assertTrue(SCRIPT.is_file(), f"missing {SCRIPT}")

    def test_unchanged_approved_tests_pass(self) -> None:
        self.approve_one_file()
        self.write("src/app.py")
        self.commit("code")
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_new_test_file_added_later_passes(self) -> None:
        self.approve_one_file()
        self.write("tests/test_new.py")
        self.commit("more tests, unmarked")
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_later_marked_commit_adding_a_new_file_passes(self) -> None:
        self.approve_one_file()
        self.write("tests/test_b.py")
        self.marked_commit()
        code, out = self.check()
        self.assertEqual(code, 0, out)


class ApprovedTestsChanged(RepoCase):
    def test_edited_approved_test_fails_and_is_named(self) -> None:
        self.approve_one_file()
        self.write("tests/test_a.py", "def test_a():\n    assert 1 == 1\n")
        self.commit("weaken test")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("tests/test_a.py", out)

    def test_deleted_approved_test_fails_and_is_named(self) -> None:
        self.approve_one_file()
        (self.root / "tests" / "test_a.py").unlink()
        self.commit("delete test")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("tests/test_a.py", out)

    def test_renamed_approved_test_fails_and_names_the_old_path(self) -> None:
        self.approve_one_file()
        sh(self.root, "git", "mv", "tests/test_a.py", "tests/test_renamed.py")
        self.commit("rename test")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("tests/test_a.py", out)

    def test_only_the_changed_file_is_named(self) -> None:
        self.write("tests/test_a.py", "a\n")
        self.write("tests/test_b.py", "b\n")
        self.marked_commit()
        self.write("tests/test_b.py", "b changed\n")
        self.commit("edit b")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("tests/test_b.py", out)
        self.assertNotIn("tests/test_a.py", out)

    def test_later_marked_commit_editing_an_approved_file_still_fails(self) -> None:
        self.approve_one_file()
        self.write("tests/test_a.py", "def test_a():\n    assert 2 == 2\n")
        self.marked_commit()
        code, out = self.check()
        self.assertEqual(code, 1, out)
        self.assertIn("tests/test_a.py", out)

    def test_editing_then_restoring_the_original_passes(self) -> None:
        self.approve_one_file()
        original = (self.root / "tests" / "test_a.py").read_text()
        self.write("tests/test_a.py", "changed\n")
        self.commit("edit")
        self.write("tests/test_a.py", original)
        self.commit("restore")
        code, out = self.check()
        self.assertEqual(code, 0, out)


class AllowChangesFlag(RepoCase):
    def test_allow_changes_passes_but_still_lists_the_files(self) -> None:
        self.approve_one_file()
        self.write("tests/test_a.py", "changed\n")
        self.commit("edit")
        code, out = self.check("--allow-changes")
        self.assertEqual(code, 0, out)
        self.assertIn("tests/test_a.py", out)

    def test_allow_changes_with_nothing_changed_passes(self) -> None:
        self.approve_one_file()
        code, out = self.check("--allow-changes")
        self.assertEqual(code, 0, out)


class NoMarkedCommit(RepoCase):
    def test_test_files_changed_without_marker_passes_with_warning(self) -> None:
        self.write("tests/test_a.py")
        self.commit("tests but no marker")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("warning", out.lower())

    def test_no_marker_and_no_test_changes_passes(self) -> None:
        self.write("src/app.py")
        self.commit("code only")
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_marker_mentioned_mid_body_is_not_a_trailer(self) -> None:
        self.write("tests/test_a.py", "original\n")
        self.commit(
            "Add tests",
            "Approved-Tests: yes",
            "This paragraph follows, so the line above is not a trailer.",
        )
        self.write("tests/test_a.py", "changed\n")
        self.commit("edit")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("warning", out.lower())

    def test_marker_inside_the_subject_line_is_not_a_trailer(self) -> None:
        self.write("tests/test_a.py", "original\n")
        self.commit("Approved-Tests: yes")
        self.write("tests/test_a.py", "changed\n")
        self.commit("edit")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertIn("warning", out.lower())


class BaseBranchAdvances(RepoCase):
    def test_commits_on_base_after_the_branch_point_are_ignored(self) -> None:
        self.approve_one_file("tests/test_feature.py")
        sh(self.root, "git", "switch", "-q", "main")
        self.write("tests/test_on_main.py", "main only\n")
        self.marked_commit()
        sh(self.root, "git", "switch", "-q", "feature/x")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertNotIn("test_on_main", out)

    def test_unmarked_test_changes_only_on_base_do_not_trigger_warning(self) -> None:
        self.write("src/app.py")
        self.commit("code only")
        sh(self.root, "git", "switch", "-q", "main")
        self.write("tests/test_on_main.py")
        self.commit("main tests, unmarked")
        sh(self.root, "git", "switch", "-q", "feature/x")
        code, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertNotIn("warning", out.lower())


class OddFileNames(RepoCase):
    NAMES = ["tests/test with space.py", "tests/test_café_ünï.py", "tests/日本語_test.py"]

    def test_unchanged_files_with_odd_names_pass(self) -> None:
        for name in self.NAMES:
            self.write(name, "ok\n")
        self.marked_commit()
        code, out = self.check()
        self.assertEqual(code, 0, out)

    def test_edited_files_with_odd_names_fail_and_are_named_unquoted(self) -> None:
        for name in self.NAMES:
            self.write(name, "ok\n")
        self.marked_commit()
        for name in self.NAMES:
            self.write(name, "changed\n")
        self.commit("edit all")
        code, out = self.check()
        self.assertEqual(code, 1, out)
        for name in self.NAMES:
            self.assertIn(name, out)


class CouldNotCheck(RepoCase):
    def test_unknown_base_ref_exits_2_from_the_script_itself(self) -> None:
        self.assertTrue(SCRIPT.is_file(), "script must exist, else exit 2 is Python's own")
        result = self.run_script("--base", "no-such-ref", "--head", "HEAD")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, out)
        self.assertNotIn("can't open file", out)
        self.assertNotIn("Traceback", out)
        self.assertTrue(out.strip(), "should explain why it could not check")

    def test_unknown_head_ref_exits_2_from_the_script_itself(self) -> None:
        self.assertTrue(SCRIPT.is_file(), "script must exist, else exit 2 is Python's own")
        result = self.run_script("--base", "main", "--head", "no-such-ref")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, out)
        self.assertNotIn("can't open file", out)
        self.assertNotIn("Traceback", out)

    def test_not_a_git_repo_exits_2_from_the_script_itself(self) -> None:
        self.assertTrue(SCRIPT.is_file(), "script must exist, else exit 2 is Python's own")
        with tempfile.TemporaryDirectory() as plain:
            result = self.run_script("--base", "main", "--head", "HEAD", cwd=Path(plain))
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2, out)
        self.assertNotIn("can't open file", out)
        self.assertNotIn("Traceback", out)

    def test_unreadable_history_does_not_pass_even_with_allow_changes(self) -> None:
        self.assertTrue(SCRIPT.is_file(), "script must exist, else exit 2 is Python's own")
        result = self.run_script("--base", "no-such-ref", "--head", "HEAD", "--allow-changes")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)


class WorkflowText(unittest.TestCase):
    """Plain text checks only; the YAML is not parsed."""

    def text(self) -> str:
        self.assertTrue(WORKFLOW.is_file(), f"missing {WORKFLOW}")
        return WORKFLOW.read_text(encoding="utf-8")

    def test_job_is_named_approved_tests(self) -> None:
        self.assertIn("approved-tests", self.text())

    def test_triggers_on_pull_request_including_label_events(self) -> None:
        text = self.text()
        self.assertIn("pull_request", text)
        for event in ("opened", "synchronize", "reopened", "labeled", "unlabeled"):
            self.assertIn(event, text)

    def test_read_only_permissions_and_full_history(self) -> None:
        text = self.text()
        self.assertIn("contents: read", text)
        self.assertIn("fetch-depth: 0", text)

    def test_uses_the_label_and_the_base_branch_copy_of_the_script(self) -> None:
        text = self.text()
        self.assertIn("tests-change-approved", text)
        self.assertIn("git show", text)
        self.assertIn("check_approved_tests.py", text)
        self.assertIn("--allow-changes", text)
