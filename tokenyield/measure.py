"""CLI: measure ether tokens on TrueAI/Verbiage (dogfood harness).

Setup (clone Verbiage, VERBIAGE_ROOT, eval DB): docs/verbiage-prerequisites.md
Measure loop: docs/measure-runbook.md

  export VERBIAGE_ROOT=/path/to/verbiage
  # In Verbiage: make eval-up
  python -m tokenyield.measure

Later phases will expose a project-agnostic API; VERBIAGE_ROOT is lab wiring only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

RESULTS_HEADER = """# Measure results

Auto-appended by `python -m tokenyield.measure` after each run.
Blank campaign worksheets (hand-fill) → [experiment-log.md](experiment-log.md).

Timestamps are UTC (`…Z`). Compare against when you edited Verbiage to see if a change was before or after a run.

| datetime | change | ether_tokens | ether_$ | baseline_tokens | min_at_quality | gate_failures | tokens / $ | report | notes |
|----------|--------|--------------|---------|-----------------|----------------|---------------|------------|--------|-------|
"""

BLANK = "________"


def format_run_datetime(created_at: Any) -> str:
    """Normalize run `created_at` to second-precision UTC (`YYYY-MM-DDTHH:MM:SSZ`)."""
    text = str(created_at or "").strip()
    if not text:
        return BLANK
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text[:19] + "Z" if len(text) >= 19 else text
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _default_runs_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "runs"


def _default_docs_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "docs"


def _default_results_path() -> Path:
    return _default_docs_dir() / "results.md"


def _format_gate_failures(gate_failures: Any) -> str:
    if not gate_failures:
        return "none"
    if isinstance(gate_failures, list):
        return ", ".join(str(g) for g in gate_failures)
    return str(gate_failures)


def _format_change(
    change: str | None,
    *,
    limit: int | None,
    question_ids: list[str] | None,
) -> str:
    parts: list[str] = []
    if change and change.strip():
        parts.append(change.strip())
    else:
        parts.append(BLANK)
    extras: list[str] = []
    if limit is not None:
        extras.append(f"--limit {limit}")
    if question_ids:
        ids = ",".join(question_ids)
        extras.append(f"--question-id {ids}")
    if extras:
        parts.append(f"({' '.join(extras)})")
    return " ".join(parts)


def _report_link(report_path: Path, results_path: Path) -> str:
    """Relative markdown link from docs/results.md to the JSON report."""
    try:
        href = Path(
            os.path.relpath(report_path.resolve(), results_path.resolve().parent)
        ).as_posix()
    except ValueError:
        href = report_path.resolve().as_posix()
    return f"[{report_path.name}]({href})"


def format_results_row(
    payload: dict[str, Any],
    report_path: Path,
    *,
    change: str | None = None,
    notes: str | None = None,
    results_path: Path | None = None,
) -> str:
    """Format one markdown table row for docs/results.md."""
    usage = payload.get("usage") or {}
    total_tokens = usage.get("total_tokens", 0)
    cost = float(usage.get("estimated_cost_usd") or 0.0)
    ether_cost = float(payload.get("ether_cost_usd") or 0.0)
    results = results_path or _default_results_path()
    link = _report_link(report_path, results)
    change_cell = _format_change(
        change,
        limit=payload.get("limit"),
        question_ids=payload.get("question_ids"),
    )
    note_parts = [notes.strip()] if notes and notes.strip() else []
    if payload.get("errors"):
        note_parts.append("errors: " + ", ".join(str(e) for e in payload["errors"]))
    notes_cell = "; ".join(note_parts) or BLANK
    cells = [
        format_run_datetime(payload.get("created_at")),
        change_cell,
        str(payload.get("ether_tokens", "")),
        f"${ether_cost:.4f}",
        str(payload.get("baseline_tokens_answerable", "")),
        str(payload.get("min_tokens_at_quality_sum", "")),
        _format_gate_failures(payload.get("gate_failures")),
        f"{total_tokens} / ${cost:.4f}",
        link,
        notes_cell,
    ]
    # Escape pipes so table cells stay intact.
    safe = [c.replace("|", "\\|") for c in cells]
    return "| " + " | ".join(safe) + " |"


def append_results_row(
    results_path: Path,
    row: str,
    *,
    header: str = RESULTS_HEADER,
) -> Path:
    """Create docs/results.md with header if missing; append one table row."""
    results_path = results_path.expanduser().resolve()
    results_path.parent.mkdir(parents=True, exist_ok=True)
    if not results_path.is_file() or results_path.stat().st_size == 0:
        results_path.write_text(header if header.endswith("\n") else header + "\n")
    text = results_path.read_text()
    if not text.endswith("\n"):
        text += "\n"
    results_path.write_text(text + row.rstrip("\n") + "\n")
    return results_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tokenyield.measure",
        description="Measure ether tokens on TrueAI/Verbiage using the NLI faithfulness gate.",
    )
    parser.add_argument(
        "--verbiage-root",
        default=os.environ.get("VERBIAGE_ROOT", ""),
        help="Path to Verbiage checkout (or set VERBIAGE_ROOT).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only measure the first N gold questions (smoke / debug).",
    )
    parser.add_argument(
        "--question-id",
        action="append",
        dest="question_ids",
        default=None,
        help="Measure only this gold question id (repeatable).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Write JSON report path (default: runs/<timestamp>.json).",
    )
    parser.add_argument(
        "--change",
        default=None,
        help="Short label for the docs/results.md change column (default: blank).",
    )
    parser.add_argument(
        "--no-docs",
        action="store_true",
        help="Skip appending a row to docs/results.md (JSON still written).",
    )
    args = parser.parse_args(argv)

    root_raw = (args.verbiage_root or "").strip()
    if not root_raw:
        print(
            "error: set VERBIAGE_ROOT or pass --verbiage-root "
            "(TrueAI dogfood adapter; not required for a future generic API)",
            file=sys.stderr,
        )
        return 2

    root = Path(root_raw).expanduser().resolve()
    if not root.is_dir():
        print(f"error: verbiage root not found: {root}", file=sys.stderr)
        return 2

    # Import adapter only after we know the path; setup mutates sys.path / env.
    from tokenyield.adapters.verbiage import VerbiageSetupError, run_suite, setup_verbiage

    setup_verbiage(root)
    try:
        report = run_suite(limit=args.limit, question_ids=args.question_ids)
    except VerbiageSetupError as exc:
        # Raised before anything is spent; no report is written.
        print(f"error: {exc}", file=sys.stderr)
        return 2

    out = args.out
    if out is None:
        runs = _default_runs_dir()
        runs.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = runs / f"{stamp}.json"
    else:
        out = out.expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "verbiage_root": str(root),
        "limit": args.limit,
        "question_ids": args.question_ids,
        **report,
    }
    out.write_text(json.dumps(payload, indent=2) + "\n")

    docs_path: Path | None = None
    if not args.no_docs:
        results_path = _default_results_path()
        row = format_results_row(
            payload,
            out,
            change=args.change,
            results_path=results_path,
        )
        docs_path = append_results_row(results_path, row)

    finished = format_run_datetime(payload["created_at"])
    print()
    print("=== tokenyield measure (TrueAI) ===")
    print(f"finished_at (UTC):         {finished}")
    print(f"ether_tokens:              {report['ether_tokens']}")
    print(f"ether_cost_usd:            ${report['ether_cost_usd']:.4f}")
    print(f"baseline_tokens (ans):     {report['baseline_tokens_answerable']}")
    print(f"baseline_cost_usd (ans):   ${report['baseline_cost_usd_answerable']:.4f}")
    print(f"min_tokens_at_quality:     {report['min_tokens_at_quality_sum']}")
    print(f"min_cost_at_quality:       ${report['min_cost_at_quality_sum_usd']:.4f}")
    print(f"pricing_model:             {report.get('pricing_model') or '(unknown)'}")
    print(f"questions measured:        {report['n_questions']}")
    print(f"answerable (ether sum):    {report['n_answerable_measured']}")
    print(f"gate failures:             {report['gate_failures'] or 'none'}")
    print(f"errors:                    {report['errors'] or 'none'}")
    print(f"skipped:                   {report['skipped'] or 'none'}")
    usage = report["usage"]
    print(
        f"all LLM calls:             {usage['n_calls']} calls / "
        f"{usage['total_tokens']} tokens ({usage.get('reasoning_tokens', 0)} reasoning) / "
        f"${usage['estimated_cost_usd']:.4f}"
    )
    print(f"report:                    {out}")
    if docs_path is not None:
        print(f"docs:                      {docs_path}")
    # The report is already written; a non-zero exit only says not to trust it as green.
    return 1 if report["gate_failures"] or report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
