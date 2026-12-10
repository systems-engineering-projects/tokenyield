"""Pure ether-token math and quality gate — no Verbiage / OpenAI deps."""

from __future__ import annotations

from typing import Any, Protocol, Sequence

from tokenyield.usage import billed_output_tokens, estimate_cost_usd


FAST_MIN_FAITHFULNESS = 1.0

# Fields every measure run JSON must expose for before/after comparisons.
SUITE_REPORT_KEYS = frozenset(
    {
        "ether_tokens",
        "ether_cost_usd",
        "baseline_tokens_answerable",
        "baseline_cost_usd_answerable",
        "min_tokens_at_quality_sum",
        "min_cost_at_quality_sum_usd",
        "pricing_model",
        "n_questions",
        "n_answerable_measured",
        "gate_failures",
        "errors",
        "skipped",
        "usage",
        "questions",
    }
)

QUESTION_REPORT_KEYS = frozenset(
    {
        "question_id",
        "category",
        "skipped",
        "skip_reason",
        "baseline_tokens",
        "min_tokens_at_quality",
        "ether_tokens",
        "baseline_cost_usd",
        "min_cost_at_quality_usd",
        "ether_cost_usd",
        "baseline_faithfulness",
        "gate_pass",
        "n_chunks_baseline",
        "n_chunks_min",
        "steps",
        "error",
    }
)


def passes_quality(
    *,
    category: str,
    refused: bool,
    faithfulness: float,
    context_relevant: bool,
    min_faithfulness: float = FAST_MIN_FAITHFULNESS,
) -> bool:
    """True when the run meets the held-quality floor for ether counting."""
    if category == "unanswerable":
        return refused
    if refused:
        return False
    if not context_relevant:
        return False
    return faithfulness >= min_faithfulness


def min_tokens_at_quality_from_ablation(
    steps: Sequence[tuple[int, bool]],
) -> int | None:
    """Select min tokens at quality from ablation steps (full context → fewer chunks).

    Each step is ``(total_tokens, passed)``. Walk until the first failure; the last
    passing token total is ``min_tokens_at_quality``. Returns ``None`` if the
    baseline (first) step failed the gate.
    """
    min_tokens: int | None = None
    for tokens, passed in steps:
        if passed:
            min_tokens = tokens
        else:
            break
    return min_tokens


def compute_ether_tokens(baseline_tokens: int, min_tokens_at_quality: int | None) -> int:
    """Ether = baseline spend minus cheapest quality-passing ablated spend (floor 0)."""
    if min_tokens_at_quality is None:
        return 0
    return max(0, baseline_tokens - min_tokens_at_quality)


def compute_ether_cost_usd(
    baseline_cost_usd: float,
    min_cost_at_quality_usd: float | None,
) -> float:
    """Ether $ = baseline call cost minus cheapest quality-passing ablated call (floor 0)."""
    if min_cost_at_quality_usd is None:
        return 0.0
    return round(max(0.0, baseline_cost_usd - min_cost_at_quality_usd), 6)


def cost_usd_for_usage(
    model: str,
    *,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int | None = None,
) -> float:
    """USD for one generation using the model price table.

    With ``total_tokens``, output is priced with ``billed_output_tokens`` so reasoning
    tokens reported only in the total are billed. Without it, the price is as before.
    """
    if total_tokens is not None:
        completion_tokens = billed_output_tokens(prompt_tokens, completion_tokens, total_tokens)
    return estimate_cost_usd(model, prompt_tokens, completion_tokens)


def _step_cost_usd(model: str, step: Any) -> float:
    total = getattr(step, "total_tokens", None)
    return cost_usd_for_usage(
        model,
        prompt_tokens=int(step.prompt_tokens),
        completion_tokens=int(step.completion_tokens),
        total_tokens=None if total is None else int(total),
    )


def costs_from_ablation_steps(
    model: str,
    steps: Sequence[Any],
) -> tuple[float, float | None, float]:
    """Baseline / min-at-quality / ether USD from ablation steps with prompt/completion.

    Each step needs ``prompt_tokens``, ``completion_tokens``, and ``passed``; a step's
    ``total_tokens``, when present, also prices reasoning tokens.
    Walks until the first failure (same rule as ``min_tokens_at_quality_from_ablation``).
    Returns ``(baseline_cost, min_cost_or_None, ether_cost)``.
    """
    if not steps:
        return 0.0, None, 0.0
    first = steps[0]
    baseline_cost = _step_cost_usd(model, first)
    min_cost: float | None = None
    for step in steps:
        if step.passed:
            min_cost = _step_cost_usd(model, step)
        else:
            break
    ether_cost = compute_ether_cost_usd(baseline_cost, min_cost)
    return baseline_cost, min_cost, ether_cost


class _QuestionResult(Protocol):
    question_id: str
    skipped: bool
    error: str
    ether_tokens: int
    ether_cost_usd: float
    baseline_tokens: int
    baseline_cost_usd: float
    min_tokens_at_quality: int
    min_cost_at_quality_usd: float
    gate_pass: bool | None

    def to_dict(self) -> dict[str, Any]: ...


def summarize_suite(
    results: Sequence[_QuestionResult],
    usage: dict[str, Any],
    *,
    pricing_model: str = "",
) -> dict[str, Any]:
    """Aggregate per-question measures into the suite report shape.

    Token and cost sums cover answerable questions only. `gate_failures` also covers
    unanswerable questions (reported as skipped) that the subject failed to refuse.
    """
    answerable = [r for r in results if not r.skipped and not r.error]
    gate_failures = [r.question_id for r in results if not r.error and r.gate_pass is False]
    errors = [r.question_id for r in results if r.error]
    skipped = [r.question_id for r in results if r.skipped]
    return {
        "ether_tokens": sum(r.ether_tokens for r in answerable),
        "ether_cost_usd": round(sum(r.ether_cost_usd for r in answerable), 6),
        "baseline_tokens_answerable": sum(r.baseline_tokens for r in answerable),
        "baseline_cost_usd_answerable": round(
            sum(r.baseline_cost_usd for r in answerable), 6
        ),
        "min_tokens_at_quality_sum": sum(r.min_tokens_at_quality for r in answerable),
        "min_cost_at_quality_sum_usd": round(
            sum(r.min_cost_at_quality_usd for r in answerable), 6
        ),
        "pricing_model": pricing_model,
        "n_questions": len(results),
        "n_answerable_measured": len(answerable),
        "gate_failures": gate_failures,
        "errors": errors,
        "skipped": skipped,
        "usage": usage,
        "questions": [r.to_dict() for r in results],
    }
