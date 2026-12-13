"""Shared pytest setup.

Git exports variables such as GIT_DIR and GIT_INDEX_FILE to its hooks, so a
pre-commit hook that runs pytest hands them to every git subprocess a test
starts. Tests that build throwaway repos would then act on the real repo being
committed to. Remove them before each test.
"""
from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def _isolate_from_git_hook_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in [k for k in os.environ if k.startswith("GIT_")]:
        monkeypatch.delenv(name)
