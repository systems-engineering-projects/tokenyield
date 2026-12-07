"""CLAUDE.md's Layout table must list every module under tokenyield/ — no Verbiage / OpenAI."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CLAUDE_MD = REPO_ROOT / "CLAUDE.md"
PACKAGE = "tokenyield"


def _layout_paths() -> set[str]:
    """Backticked paths in the first column of CLAUDE.md's `## Layout` table."""
    text = CLAUDE_MD.read_text(encoding="utf-8")
    match = re.search(r"^## Layout\s*$(.*?)(?=^## )", text, re.MULTILINE | re.DOTALL)
    assert match, "CLAUDE.md has no '## Layout' section"
    paths: set[str] = set()
    for line in match.group(1).splitlines():
        cell = re.match(r"\s*\|\s*`([^`]+)`\s*\|", line)
        if cell:
            paths.add(cell.group(1).rstrip("/"))
    return paths


def _package_modules() -> set[str]:
    """Every .py file under tokenyield/, except __init__.py package markers."""
    return {
        p.relative_to(REPO_ROOT).as_posix()
        for p in (REPO_ROOT / PACKAGE).rglob("*.py")
        if p.name != "__init__.py"
    }


def test_every_module_is_in_layout_table() -> None:
    missing = sorted(_package_modules() - _layout_paths())
    assert not missing, (
        "Add these modules to the Layout table in CLAUDE.md: " + ", ".join(missing)
    )


def test_layout_table_has_no_stale_modules() -> None:
    listed = {p for p in _layout_paths() if p.startswith(f"{PACKAGE}/") and p.endswith(".py")}
    stale = sorted(p for p in listed if not (REPO_ROOT / p).is_file())
    assert not stale, (
        "Layout table in CLAUDE.md lists modules that no longer exist: " + ", ".join(stale)
    )
