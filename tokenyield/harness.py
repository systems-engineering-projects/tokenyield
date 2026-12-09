"""Drop-lowest-chunk ablation. Subject apps plug in via Pipeline and QualityGate."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Sequence

from tokenyield.ether import (
    compute_ether_tokens,
    cost_usd_for_usage,
    costs_from_ablation_steps,
    min_tokens_at_quality_from_ablation,
    summarize_suite,
)
from tokenyield.types import (
    Chunk,
    GateResult,
    Generation,
    GoldQuestion,
    Pipeline,
    QualityGate,
    SkipQuestion,
)
from tokenyield.usage import UsageLedger


@dataclass
class AblationStep:
    n_chunks: int
    total_tokens: int
    prompt_tokens: int
    completion_tokens: int
    faithfulness: float
    context_relevant: bool
    refused: bool
    passed: bool
    answer_preview: str = ""


@dataclass
class QuestionMeasure:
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
    baseline_faithfulness: float | None = None
    gate_pass: bool | None = None
    n_chunks_baseline: int = 0
    n_chunks_min: int = 0
    steps: list[AblationStep] = field(default_factory=list)
    error: str = ""
    gate_name: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _gate_name(gate: QualityGate) -> str:
    return str(getattr(gate, "name", "") or "")


def _faith(result: GateResult) -> float:
    if result.faithfulness is None:
        return 0.0
    return float(result.faithfulness)


def _step(n_chunks: int, generation: Generation, result: GateResult) -> AblationStep:
    return AblationStep(
        n_chunks=n_chunks,
        total_tokens=int(generation.total_tokens),
        prompt_tokens=int(generation.prompt_tokens),
        completion_tokens=int(generation.completion_tokens),
        faithfulness=_faith(result),
        context_relevant=bool(result.context_relevant),
        refused=bool(result.refused),
        passed=bool(result.passed),
        answer_preview=(generation.answer or "")[:160],
    )


def _error_text(exc: Exception) -> str:
    """Never empty: an empty `error` would make the question count as measured."""
    return str(exc) or type(exc).__name__


def _price_model(pricing_model: str, generation: Generation) -> str:
    return pricing_model or generation.model


def measure_question(
    pipeline: Pipeline,
    gate: QualityGate,
    q: GoldQuestion,
    *,
    pricing_model: str = "",
) -> QuestionMeasure:
    """Baseline + drop-lowest-chunk ablation → ether tokens for one question.

    Exceptions from the pipeline or gate are recorded in `error`, so one bad call
    does not lose the rest of a paid run.
    """
    gate_name = _gate_name(gate)
    try:
        chunks: Sequence[Chunk] = pipeline.retrieve(q)
    except SkipQuestion as exc:
        return QuestionMeasure(
            question_id=q.id,
            category=q.category,
            skipped=True,
            skip_reason=exc.reason,
            gate_name=gate_name,
        )
    except Exception as exc:
        return QuestionMeasure(
            question_id=q.id,
            category=q.category,
            error=_error_text(exc),
            gate_name=gate_name,
        )

    try:
        return _measure_chunks(pipeline, gate, q, list(chunks), pricing_model=pricing_model)
    except Exception as exc:
        return QuestionMeasure(
            question_id=q.id,
            category=q.category,
            error=_error_text(exc),
            gate_name=gate_name,
        )


def _measure_chunks(
    pipeline: Pipeline,
    gate: QualityGate,
    q: GoldQuestion,
    chunk_list: list[Chunk],
    *,
    pricing_model: str,
) -> QuestionMeasure:
    """Generate, gate and ablate one question's retrieved chunks."""
    gate_name = _gate_name(gate)

    if q.category == "unanswerable":
        # One generate for spend visibility. Ether is not counted in the suite sum.
        generation = pipeline.generate(q, chunk_list)
        result = gate.evaluate(q, generation, chunk_list)
        model = _price_model(pricing_model, generation)
        call_cost = cost_usd_for_usage(
            model,
            prompt_tokens=int(generation.prompt_tokens),
            completion_tokens=int(generation.completion_tokens),
            total_tokens=int(generation.total_tokens),
        )
        passed = bool(result.passed)
        # Ether is measured in prompt (context) tokens, the part ablation removes.
        total = int(generation.prompt_tokens)
        return QuestionMeasure(
            question_id=q.id,
            category=q.category,
            skipped=True,
            skip_reason="unanswerable_no_ether",
            baseline_tokens=total,
            min_tokens_at_quality=total if passed else 0,
            ether_tokens=0,
            baseline_cost_usd=round(call_cost, 6),
            min_cost_at_quality_usd=round(call_cost, 6) if passed else 0.0,
            ether_cost_usd=0.0,
            baseline_faithfulness=_faith(result),
            gate_pass=passed,
            n_chunks_baseline=len(chunk_list),
            n_chunks_min=len(chunk_list) if passed else 0,
            steps=[_step(len(chunk_list), generation, result)],
            gate_name=gate_name,
        )

    if not chunk_list:
        return QuestionMeasure(
            question_id=q.id,
            category=q.category,
            skipped=True,
            skip_reason="no_chunks_retrieved",
            gate_name=gate_name,
        )

    steps: list[AblationStep] = []
    baseline_tokens = 0
    baseline_faith = 0.0
    baseline_pass = False
    ablation_outcomes: list[tuple[int, bool]] = []
    baseline_generation: Generation | None = None

    # Drop lowest-ranked chunks (from the end) until quality fails.
    for n in range(len(chunk_list), 0, -1):
        subset = chunk_list[:n]
        generation = pipeline.generate(q, subset)
        result = gate.evaluate(q, generation, subset)
        # Prompt tokens, not total: reasoning length varies per call and would add noise.
        tokens = int(generation.prompt_tokens)
        passed = bool(result.passed)
        steps.append(_step(n, generation, result))
        ablation_outcomes.append((tokens, passed))
        if n == len(chunk_list):
            baseline_tokens = tokens
            baseline_faith = _faith(result)
            baseline_pass = passed
            baseline_generation = generation
        if not passed:
            break

    min_tokens = min_tokens_at_quality_from_ablation(ablation_outcomes)
    ether = compute_ether_tokens(baseline_tokens, min_tokens)
    model = _price_model(pricing_model, baseline_generation or Generation("", 0, 0, 0))
    baseline_cost, min_cost, ether_cost = costs_from_ablation_steps(model, steps)
    if min_tokens is None:
        # Baseline itself failed the gate — ether undefined; report 0 with gate_pass=False.
        return QuestionMeasure(
            question_id=q.id,
            category=q.category,
            baseline_tokens=baseline_tokens,
            min_tokens_at_quality=0,
            ether_tokens=0,
            baseline_cost_usd=round(baseline_cost, 6),
            min_cost_at_quality_usd=0.0,
            ether_cost_usd=0.0,
            baseline_faithfulness=baseline_faith,
            gate_pass=False,
            n_chunks_baseline=len(chunk_list),
            n_chunks_min=0,
            steps=steps,
            gate_name=gate_name,
        )

    min_n = 0
    for step in steps:
        if step.passed:
            min_n = step.n_chunks
        else:
            break

    return QuestionMeasure(
        question_id=q.id,
        category=q.category,
        baseline_tokens=baseline_tokens,
        min_tokens_at_quality=min_tokens,
        ether_tokens=ether,
        baseline_cost_usd=round(baseline_cost, 6),
        min_cost_at_quality_usd=round(min_cost or 0.0, 6),
        ether_cost_usd=round(ether_cost, 6),
        baseline_faithfulness=baseline_faith,
        gate_pass=baseline_pass,
        n_chunks_baseline=len(chunk_list),
        n_chunks_min=min_n,
        steps=steps,
        gate_name=gate_name,
    )


def run_suite(
    pipeline: Pipeline,
    gate: QualityGate,
    questions: Sequence[GoldQuestion],
    *,
    ledger: UsageLedger | None = None,
    pricing_model: str = "",
) -> dict[str, Any]:
    """Measure each question and aggregate with the existing suite summary."""
    results = [
        measure_question(pipeline, gate, q, pricing_model=pricing_model) for q in questions
    ]
    usage = ledger.snapshot() if ledger is not None else {}
    report = summarize_suite(results, usage, pricing_model=pricing_model)
    report["gate_name"] = _gate_name(gate)
    return report
