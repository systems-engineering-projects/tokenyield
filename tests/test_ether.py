"""Unit tests for ether math, quality gate, and ablation stop — no Verbiage / OpenAI."""

from __future__ import annotations

from types import SimpleNamespace

from tokenyield.ether import (
    compute_ether_cost_usd,
    compute_ether_tokens,
    costs_from_ablation_steps,
    min_tokens_at_quality_from_ablation,
    passes_quality,
)
from tokenyield.usage import estimate_cost_usd


def test_passes_quality_answerable_requires_faithfulness_and_context() -> None:
    assert passes_quality(
        category="answerable_single",
        refused=False,
        faithfulness=1.0,
        context_relevant=True,
    )
    assert not passes_quality(
        category="answerable_single",
        refused=False,
        faithfulness=0.9,
        context_relevant=True,
    )
    assert not passes_quality(
        category="answerable_single",
        refused=False,
        faithfulness=1.0,
        context_relevant=False,
    )
    assert not passes_quality(
        category="answerable_single",
        refused=True,
        faithfulness=1.0,
        context_relevant=True,
    )


def test_passes_quality_unanswerable_requires_refusal() -> None:
    assert passes_quality(
        category="unanswerable",
        refused=True,
        faithfulness=0.0,
        context_relevant=False,
    )
    assert not passes_quality(
        category="unanswerable",
        refused=False,
        faithfulness=1.0,
        context_relevant=True,
    )


def test_compute_ether_tokens_baseline_minus_min() -> None:
    assert compute_ether_tokens(1314, 391) == 923


def test_compute_ether_tokens_zero_when_cannot_shrink() -> None:
    assert compute_ether_tokens(500, 500) == 0


def test_compute_ether_tokens_zero_when_baseline_failed() -> None:
    assert compute_ether_tokens(800, None) == 0


def test_compute_ether_tokens_floors_at_zero() -> None:
    # Defensive: min should never exceed baseline, but never report negative ether.
    assert compute_ether_tokens(100, 150) == 0


def test_compute_ether_cost_usd_baseline_minus_min() -> None:
    assert compute_ether_cost_usd(0.10, 0.04) == 0.06


def test_compute_ether_cost_usd_zero_when_baseline_failed() -> None:
    assert compute_ether_cost_usd(0.10, None) == 0.0


def test_costs_from_ablation_steps_uses_model_rates() -> None:
    # gpt-4o-mini: $0.15 / $0.60 per 1M
    steps = [
        SimpleNamespace(prompt_tokens=1_000_000, completion_tokens=0, passed=True),
        SimpleNamespace(prompt_tokens=400_000, completion_tokens=0, passed=True),
        SimpleNamespace(prompt_tokens=100_000, completion_tokens=0, passed=False),
    ]
    baseline, minimum, ether = costs_from_ablation_steps("gpt-4o-mini", steps)
    assert baseline == estimate_cost_usd("gpt-4o-mini", 1_000_000, 0)
    assert minimum == estimate_cost_usd("gpt-4o-mini", 400_000, 0)
    assert ether == baseline - minimum


def test_costs_from_ablation_steps_none_when_baseline_fails() -> None:
    steps = [
        SimpleNamespace(prompt_tokens=1000, completion_tokens=50, passed=False),
    ]
    baseline, minimum, ether = costs_from_ablation_steps("gpt-4o-mini", steps)
    assert baseline > 0
    assert minimum is None
    assert ether == 0.0


def test_costs_from_ablation_steps_gpt4o_higher_than_mini() -> None:
    steps = [
        SimpleNamespace(prompt_tokens=100_000, completion_tokens=10_000, passed=True),
        SimpleNamespace(prompt_tokens=40_000, completion_tokens=10_000, passed=True),
    ]
    _b_mini, _m_mini, ether_mini = costs_from_ablation_steps("gpt-4o-mini", steps)
    _b_full, _m_full, ether_full = costs_from_ablation_steps("gpt-4o", steps)
    assert ether_full > ether_mini


def test_ablation_stop_selects_last_passing() -> None:
    # Full context → fewer chunks; stop after first fail.
    steps = [
        (1314, True),
        (988, True),
        (834, True),
        (551, True),
        (391, True),
        (200, False),
    ]
    assert min_tokens_at_quality_from_ablation(steps) == 391


def test_ablation_stop_does_not_look_past_first_failure() -> None:
    # A later "pass" must not count — once quality breaks, stop.
    steps = [
        (1000, True),
        (700, False),
        (400, True),  # would be cheaper but after gate fail — ignored
    ]
    assert min_tokens_at_quality_from_ablation(steps) == 1000


def test_ablation_stop_none_when_baseline_fails() -> None:
    steps = [(900, False), (500, False)]
    assert min_tokens_at_quality_from_ablation(steps) is None


def test_ablation_all_passing_uses_smallest() -> None:
    steps = [(800, True), (600, True), (400, True)]
    assert min_tokens_at_quality_from_ablation(steps) == 400
    assert compute_ether_tokens(800, 400) == 400
