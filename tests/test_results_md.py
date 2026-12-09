"""Unit tests for docs/results.md row formatting and append — no Verbiage / OpenAI."""

from __future__ import annotations

from pathlib import Path

from tokenyield.measure import (
    RESULTS_HEADER,
    append_results_row,
    format_results_row,
    format_run_datetime,
)


def _payload(**overrides: object) -> dict:
    base: dict = {
        "created_at": "2026-07-21T13:31:50.558279+00:00",
        "verbiage_root": "/tmp/verbiage",
        "limit": None,
        "question_ids": None,
        "ether_tokens": 19756,
        "ether_cost_usd": 0.003456,
        "baseline_tokens_answerable": 32248,
        "baseline_cost_usd_answerable": 0.005678,
        "min_tokens_at_quality_sum": 9139,
        "min_cost_at_quality_sum_usd": 0.002222,
        "pricing_model": "gpt-4o-mini",
        "gate_failures": [
            "hip_roof_south_slope_multi",
            "tile_roof_no_storm_opening_multi",
        ],
        "usage": {
            "n_calls": 108,
            "total_tokens": 98207,
            "estimated_cost_usd": 0.016366,
        },
    }
    base.update(overrides)
    return base


def test_format_results_row_filled_change(tmp_path: Path) -> None:
    results = tmp_path / "docs" / "results.md"
    report = tmp_path / "runs" / "baseline.json"
    report.parent.mkdir(parents=True)
    report.write_text("{}\n")

    row = format_results_row(
        _payload(),
        report,
        change="baseline (no RAG change)",
        results_path=results,
    )
    assert row.startswith("| 2026-07-21T13:31:50Z |")
    assert "baseline (no RAG change)" in row
    assert "| 19756 |" in row
    assert "| $0.0035 |" in row
    assert "| 32248 |" in row
    assert "| 9139 |" in row
    assert "hip_roof_south_slope_multi, tile_roof_no_storm_opening_multi" in row
    assert "98207 / $0.0164" in row
    assert "[baseline.json](../runs/baseline.json)" in row
    assert row.endswith("| ________ |")


def test_format_results_row_blank_change_with_limit(tmp_path: Path) -> None:
    results = tmp_path / "docs" / "results.md"
    report = tmp_path / "runs" / "smoke.json"
    report.parent.mkdir(parents=True)
    report.write_text("{}\n")

    row = format_results_row(
        _payload(limit=1, question_ids=["sample_road_roof"], gate_failures=[]),
        report,
        results_path=results,
    )
    assert "________ (--limit 1 --question-id sample_road_roof)" in row
    assert "| none |" in row


def test_append_results_row_seeds_header(tmp_path: Path) -> None:
    results = tmp_path / "docs" / "results.md"
    row = "| 2026-07-21 | ________ | 1 | $0.0001 | 2 | 3 | none | 4 / $0.0001 | [x.json](../runs/x.json) | ________ |"
    path = append_results_row(results, row)
    text = path.read_text()
    assert text.startswith("# Measure results")
    assert "| datetime | change | ether_tokens | ether_$ |" in text
    assert text.rstrip().endswith(row)
    assert text.count(row) == 1


def test_format_run_datetime_normalizes_iso() -> None:
    assert (
        format_run_datetime("2026-07-26T18:04:29.823901+00:00")
        == "2026-07-26T18:04:29Z"
    )
    assert format_run_datetime("2026-07-26T18:04:29Z") == "2026-07-26T18:04:29Z"
    assert format_run_datetime("") == "________"


def test_append_results_row_appends_without_duplicating_header(tmp_path: Path) -> None:
    results = tmp_path / "docs" / "results.md"
    results.parent.mkdir(parents=True)
    results.write_text(RESULTS_HEADER)
    row1 = "| 2026-07-21 | a | 1 | $0.0001 | 2 | 3 | none | 4 / $0.0001 | [a.json](../runs/a.json) | ________ |"
    row2 = "| 2026-07-22 | b | 5 | $0.0002 | 6 | 7 | none | 8 / $0.0002 | [b.json](../runs/b.json) | ________ |"
    append_results_row(results, row1)
    append_results_row(results, row2)
    text = results.read_text()
    assert text.count("# Measure results") == 1
    assert row1 in text
    assert row2 in text
    assert text.index(row1) < text.index(row2)


def test_format_results_row_lists_errors_in_notes(tmp_path: Path) -> None:
    results = tmp_path / "docs" / "results.md"
    report = tmp_path / "runs" / "x.json"

    row = format_results_row(_payload(errors=["q1", "q2"]), report, results_path=results)
    assert row.endswith("| errors: q1, q2 |")

    row = format_results_row(
        _payload(errors=["q1"]), report, notes="rerun this", results_path=results
    )
    assert row.endswith("| rerun this; errors: q1 |")
