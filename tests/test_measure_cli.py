"""Exit codes and summary output of the measure CLI, with a fake adapter — no Verbiage / OpenAI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tokenyield import measure
from tokenyield.adapters import verbiage
from tokenyield.ether import summarize_suite
from tokenyield.harness import QuestionMeasure
from tokenyield.usage import UsageLedger

OK = QuestionMeasure(question_id="ok", category="answerable", gate_pass=True)
GATE_FAIL = QuestionMeasure(question_id="bad_gate", category="answerable", gate_pass=False)
UNANSWERABLE_FAIL = QuestionMeasure(
    question_id="made_up", category="unanswerable", skipped=True, gate_pass=False
)
ERROR = QuestionMeasure(question_id="broken", category="answerable", error="private detail")


@pytest.mark.parametrize(
    ("results", "exit_code", "gate_line", "error_line"),
    [
        pytest.param([OK], 0, "none", "none", id="green"),
        pytest.param([OK, GATE_FAIL], 1, "['bad_gate']", "none", id="gate-failure"),
        pytest.param([OK, UNANSWERABLE_FAIL], 1, "['made_up']", "none", id="unanswerable"),
        pytest.param([OK, ERROR], 1, "none", "['broken']", id="error"),
    ],
)
def test_main_exit_code_and_summary(
    results: list[QuestionMeasure],
    exit_code: int,
    gate_line: str,
    error_line: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    report = summarize_suite(results, UsageLedger().snapshot())
    monkeypatch.setattr(verbiage, "setup_verbiage", lambda root: None)
    monkeypatch.setattr(verbiage, "run_suite", lambda **kwargs: report)
    out = tmp_path / "report.json"

    code = measure.main(["--verbiage-root", str(tmp_path), "--out", str(out), "--no-docs"])

    assert code == exit_code
    stdout = capsys.readouterr().out
    lines = dict(line.split(":", 1) for line in stdout.splitlines() if ":" in line)
    assert lines["gate failures"].strip() == gate_line
    assert lines["errors"].strip() == error_line
    # Exception text can hold private details, so only question ids are printed.
    assert "private detail" not in stdout
    # The report is written even when the exit code is 1.
    assert json.loads(out.read_text())["errors"] == report["errors"]


def test_main_returns_2_without_verbiage_root() -> None:
    assert measure.main(["--verbiage-root", ""]) == 2


def test_main_prints_reasoning_tokens_on_the_all_llm_calls_line(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    usage = {
        "n_calls": 4,
        "prompt_tokens": 7381,
        "completion_tokens": 647,
        "reasoning_tokens": 899,
        "total_tokens": 8927,
        "estimated_cost_usd": 0.024038,
        "calls": [],
    }
    report = summarize_suite([OK], usage)
    monkeypatch.setattr(verbiage, "setup_verbiage", lambda root: None)
    monkeypatch.setattr(verbiage, "run_suite", lambda **kwargs: report)

    code = measure.main(
        ["--verbiage-root", str(tmp_path), "--out", str(tmp_path / "r.json"), "--no-docs"]
    )

    assert code == 0
    lines = dict(line.split(":", 1) for line in capsys.readouterr().out.splitlines() if ":" in line)
    assert lines["all LLM calls"].strip() == "4 calls / 8927 tokens (899 reasoning) / $0.0240"
