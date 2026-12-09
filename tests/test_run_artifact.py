"""Unit tests for suite / question run JSON shape — mocked results, no Verbiage / OpenAI."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from tokenyield.ether import (
    QUESTION_REPORT_KEYS,
    SUITE_REPORT_KEYS,
    summarize_suite,
)
from tokenyield.usage import UsageLedger


@dataclass
class _FakeStep:
    n_chunks: int
    total_tokens: int
    passed: bool


@dataclass
class _FakeQuestion:
    question_id: str
    category: str
    skipped: bool = False
    skip_reason: str = ""
    baseline_tokens: int = 0
    min_tokens_at_quality: int = 0
    ether_tokens: int = 0
    baseline_cost_usd: float = 0.0
    min_cost_at_quality_usd: float = 0.0
    ether_cost_usd: float = 0.0
    baseline_faithfulness: float | None = 1.0
    gate_pass: bool | None = True
    n_chunks_baseline: int = 0
    n_chunks_min: int = 0
    steps: list[_FakeStep] = field(default_factory=list)
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def test_summarize_suite_has_required_keys() -> None:
    ledger = UsageLedger()
    ledger.record_usage("gpt-4o-mini", {"prompt_tokens": 100, "completion_tokens": 10})
    q = _FakeQuestion(
        question_id="q1",
        category="answerable_single",
        baseline_tokens=100,
        min_tokens_at_quality=40,
        ether_tokens=60,
        baseline_cost_usd=0.0001,
        min_cost_at_quality_usd=0.00004,
        ether_cost_usd=0.00006,
        n_chunks_baseline=3,
        n_chunks_min=1,
        steps=[_FakeStep(3, 100, True), _FakeStep(1, 40, True)],
    )
    report = summarize_suite([q], ledger.snapshot(), pricing_model="gpt-4o-mini")

    assert SUITE_REPORT_KEYS <= report.keys()
    assert report["ether_tokens"] == 60
    assert report["ether_cost_usd"] == 0.00006
    assert report["baseline_tokens_answerable"] == 100
    assert report["baseline_cost_usd_answerable"] == 0.0001
    assert report["min_tokens_at_quality_sum"] == 40
    assert report["min_cost_at_quality_sum_usd"] == 0.00004
    assert report["pricing_model"] == "gpt-4o-mini"
    assert report["n_questions"] == 1
    assert report["n_answerable_measured"] == 1
    assert report["gate_failures"] == []
    assert report["skipped"] == []
    assert report["usage"]["n_calls"] == 1
    assert QUESTION_REPORT_KEYS <= report["questions"][0].keys()


def test_summarize_suite_excludes_skipped_from_ether_sum() -> None:
    results = [
        _FakeQuestion(
            question_id="ans",
            category="answerable_single",
            ether_tokens=50,
            ether_cost_usd=0.01,
            baseline_tokens=200,
            baseline_cost_usd=0.04,
            min_tokens_at_quality=150,
            min_cost_at_quality_usd=0.03,
        ),
        _FakeQuestion(
            question_id="skip_me",
            category="unanswerable",
            skipped=True,
            skip_reason="unanswerable_no_ether",
            ether_tokens=0,
            ether_cost_usd=0.99,
            baseline_tokens=80,
            baseline_cost_usd=0.99,
        ),
        _FakeQuestion(
            question_id="err",
            category="answerable_single",
            error="boom",
            ether_tokens=999,
            ether_cost_usd=9.99,
            baseline_tokens=999,
            baseline_cost_usd=9.99,
        ),
    ]
    report = summarize_suite(results, {"n_calls": 0, "total_tokens": 0})
    assert report["ether_tokens"] == 50
    assert report["ether_cost_usd"] == 0.01
    assert report["baseline_cost_usd_answerable"] == 0.04
    assert report["n_answerable_measured"] == 1
    assert report["skipped"] == ["skip_me"]
    assert report["errors"] == ["err"]
    assert report["gate_failures"] == []
    assert report["n_questions"] == 3


def test_summarize_suite_records_gate_failures() -> None:
    results = [
        _FakeQuestion(
            question_id="fail_gate",
            category="answerable_single",
            gate_pass=False,
            ether_tokens=0,
            ether_cost_usd=0.0,
            baseline_tokens=100,
            baseline_cost_usd=0.02,
            min_tokens_at_quality=0,
            min_cost_at_quality_usd=0.0,
        ),
        _FakeQuestion(
            question_id="ok",
            category="answerable_single",
            gate_pass=True,
            ether_tokens=10,
            ether_cost_usd=0.001,
            baseline_tokens=50,
            baseline_cost_usd=0.005,
            min_tokens_at_quality=40,
            min_cost_at_quality_usd=0.004,
        ),
    ]
    report = summarize_suite(results, {})
    assert report["gate_failures"] == ["fail_gate"]
    assert report["ether_tokens"] == 10
    assert report["ether_cost_usd"] == 0.001


def test_measure_payload_wraps_suite_keys() -> None:
    """CLI wraps summarize_suite with metadata; both layers must stay comparable."""
    ledger = UsageLedger()
    suite = summarize_suite(
        [
            _FakeQuestion(
                question_id="q1",
                category="answerable_single",
                ether_tokens=5,
                ether_cost_usd=0.0005,
                baseline_tokens=20,
                baseline_cost_usd=0.002,
                min_tokens_at_quality=15,
                min_cost_at_quality_usd=0.0015,
            )
        ],
        ledger.snapshot(),
        pricing_model="gpt-4o-mini",
    )
    payload = {
        "created_at": "2026-07-21T00:00:00+00:00",
        "verbiage_root": "/tmp/verbiage",
        "limit": None,
        "question_ids": None,
        **suite,
    }
    assert SUITE_REPORT_KEYS <= payload.keys()
    assert "created_at" in payload
    assert payload["ether_tokens"] == 5
