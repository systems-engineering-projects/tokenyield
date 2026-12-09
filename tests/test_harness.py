"""Harness ablation loop with in-memory fakes. No Verbiage, no network."""

from __future__ import annotations

import pytest

from tokenyield.harness import measure_question, run_suite
from tokenyield.types import Chunk, GateResult, Generation, GoldQuestion, SkipQuestion


def _chunks(n: int) -> list[Chunk]:
    return [Chunk(text=f"chunk-{i}", id=str(i)) for i in range(n)]


_TOKENS = {4: 400, 3: 300, 2: 200, 1: 100, 0: 0}


class FakePipeline:
    def __init__(self) -> None:
        self.generated: list[tuple[str, int]] = []

    def retrieve(self, question: GoldQuestion) -> list[Chunk]:
        if question.meta.get("error"):
            raise RuntimeError(str(question.meta["error"]))
        if question.meta.get("skip"):
            raise SkipQuestion(str(question.meta["skip"]))
        return _chunks(int(question.meta.get("n_chunks", 3)))

    def generate(self, question: GoldQuestion, chunks: list[Chunk]) -> Generation:
        n = len(chunks)
        self.generated.append((question.id, n))
        if question.meta.get("generate_error_at") == n:
            raise question.meta["exc"]
        total = _TOKENS.get(n, n * 10)
        completion = 10 if total >= 10 else total
        return Generation(
            answer="grounded answer",
            prompt_tokens=total - completion,
            completion_tokens=completion,
            total_tokens=total,
            model="gpt-4o-mini",
        )


class FakeGate:
    name = "fake-min-chunks"

    def __init__(self, min_chunks: int) -> None:
        self.min_chunks = min_chunks

    def evaluate(self, question: GoldQuestion, generation: Generation, chunks: list[Chunk]) -> GateResult:
        if question.meta.get("gate_error"):
            raise RuntimeError(str(question.meta["gate_error"]))
        passed = len(chunks) >= self.min_chunks
        return GateResult(
            passed=passed,
            faithfulness=1.0 if passed else 0.0,
            context_relevant=True,
            refused=False,
        )


def _question(qid: str, **meta: object) -> GoldQuestion:
    category = str(meta.pop("category", "answerable"))
    return GoldQuestion(id=qid, question="What happened?", category=category, meta=dict(meta))


def test_stops_at_first_failing_prefix_and_computes_ether() -> None:
    pipeline = FakePipeline()
    gate = FakeGate(min_chunks=2)
    question = _question("q1", n_chunks=4)
    measure = measure_question(pipeline, gate, question, pricing_model="gpt-4o-mini")

    assert [n for _qid, n in pipeline.generated] == [4, 3, 2, 1]
    assert measure.ether_tokens == 200
    assert measure.baseline_tokens == 390
    assert measure.min_tokens_at_quality == 190
    assert measure.n_chunks_min == 2
    assert measure.gate_pass is True
    assert [step.passed for step in measure.steps] == [True, True, True, False]

    report = run_suite(pipeline, gate, [question], pricing_model="gpt-4o-mini")
    assert report["ether_tokens"] == 200
    assert report["gate_name"] == "fake-min-chunks"
    assert report["questions"][0]["gate_name"] == "fake-min-chunks"


def test_baseline_gate_failure_yields_zero_ether() -> None:
    pipeline = FakePipeline()
    gate = FakeGate(min_chunks=99)
    question = _question("fail", n_chunks=4)
    measure = measure_question(pipeline, gate, question, pricing_model="gpt-4o-mini")

    assert [n for _qid, n in pipeline.generated] == [4]
    assert measure.ether_tokens == 0
    assert measure.min_tokens_at_quality == 0
    assert measure.gate_pass is False
    assert measure.n_chunks_min == 0
    assert len(measure.steps) == 1
    assert measure.steps[0].passed is False


def test_unanswerable_skips_after_one_generate() -> None:
    pipeline = FakePipeline()
    gate = FakeGate(min_chunks=1)
    question = _question("u1", category="unanswerable", n_chunks=3)
    report = run_suite(pipeline, gate, [question], pricing_model="gpt-4o-mini")
    row = report["questions"][0]

    assert [n for _qid, n in pipeline.generated] == [3]
    assert row["skipped"] is True
    assert row["skip_reason"] == "unanswerable_no_ether"
    assert row["ether_tokens"] == 0
    assert row["baseline_tokens"] == 290
    assert report["ether_tokens"] == 0
    assert report["skipped"] == ["u1"]
    assert report["n_answerable_measured"] == 0


def test_empty_retrieval_skips_without_generate() -> None:
    pipeline = FakePipeline()
    gate = FakeGate(min_chunks=1)
    question = _question("empty", n_chunks=0)
    report = run_suite(pipeline, gate, [question], pricing_model="gpt-4o-mini")
    row = report["questions"][0]

    assert pipeline.generated == []
    assert row["skipped"] is True
    assert row["skip_reason"] == "no_chunks_retrieved"
    assert row["ether_tokens"] == 0
    assert report["skipped"] == ["empty"]


def test_skip_question_reason_is_recorded() -> None:
    pipeline = FakePipeline()
    gate = FakeGate(min_chunks=1)
    question = _question("storm", skip="nearby_storm_no_llm")
    report = run_suite(pipeline, gate, [question], pricing_model="gpt-4o-mini")
    row = report["questions"][0]

    assert pipeline.generated == []
    assert row["skipped"] is True
    assert row["skip_reason"] == "nearby_storm_no_llm"
    assert row["gate_name"] == "fake-min-chunks"
    assert report["gate_name"] == "fake-min-chunks"
    assert report["skipped"] == ["storm"]


def test_retrieve_error_is_recorded() -> None:
    pipeline = FakePipeline()
    gate = FakeGate(min_chunks=1)
    questions = [
        _question("bad", error="db down"),
        _question("ok", n_chunks=2),
    ]
    report = run_suite(pipeline, gate, questions, pricing_model="gpt-4o-mini")

    assert report["questions"][0]["error"] == "db down"
    assert report["questions"][0]["ether_tokens"] == 0
    assert report["n_questions"] == 2
    assert report["ether_tokens"] == 100
    assert report["n_answerable_measured"] == 1
    assert report["errors"] == ["bad"]


@pytest.mark.parametrize(
    "meta",
    [
        pytest.param({"generate_error_at": 3, "exc": RuntimeError("boom")}, id="baseline-generate"),
        pytest.param({"generate_error_at": 2, "exc": RuntimeError("boom")}, id="mid-ablation"),
        pytest.param({"gate_error": "boom"}, id="gate"),
        pytest.param(
            {"category": "unanswerable", "generate_error_at": 3, "exc": RuntimeError("boom")},
            id="unanswerable-generate",
        ),
        pytest.param({"category": "unanswerable", "gate_error": "boom"}, id="unanswerable-gate"),
    ],
)
def test_generate_or_gate_error_does_not_stop_the_suite(meta: dict) -> None:
    questions = [
        _question("before", n_chunks=2),
        _question("bad", n_chunks=3, **meta),
        _question("after", n_chunks=2),
    ]
    report = run_suite(FakePipeline(), FakeGate(min_chunks=1), questions, pricing_model="gpt-4o-mini")

    assert report["questions"][1]["error"] == "boom"
    assert report["errors"] == ["bad"]
    assert report["gate_failures"] == []
    assert report["skipped"] == []
    assert report["n_questions"] == 3
    assert report["n_answerable_measured"] == 2
    assert report["ether_tokens"] == 200


def test_error_without_a_message_is_still_an_error() -> None:
    question = _question("timeout", n_chunks=3, generate_error_at=3, exc=TimeoutError())
    report = run_suite(FakePipeline(), FakeGate(min_chunks=1), [question])

    assert report["questions"][0]["error"] == "TimeoutError"
    assert report["errors"] == ["timeout"]
    assert report["n_answerable_measured"] == 0


def test_keyboard_interrupt_still_stops_the_suite() -> None:
    question = _question("stop", n_chunks=3, generate_error_at=3, exc=KeyboardInterrupt())
    with pytest.raises(KeyboardInterrupt):
        run_suite(FakePipeline(), FakeGate(min_chunks=1), [question])


def test_unanswerable_that_fails_the_gate_is_a_gate_failure() -> None:
    question = _question("u1", category="unanswerable", n_chunks=3)
    report = run_suite(FakePipeline(), FakeGate(min_chunks=99), [question])

    assert report["gate_failures"] == ["u1"]
    assert report["skipped"] == ["u1"]
    assert report["ether_tokens"] == 0
    assert report["baseline_tokens_answerable"] == 0
    assert report["n_answerable_measured"] == 0


class ReasoningPipeline:
    """Grok-shaped usage: total_tokens = prompt + completion + reasoning."""

    def __init__(self, reasoning_for: dict[int, int]) -> None:
        self.reasoning_for = reasoning_for

    def retrieve(self, question: GoldQuestion) -> list[Chunk]:
        return _chunks(int(question.meta.get("n_chunks", 3)))

    def generate(self, question: GoldQuestion, chunks: list[Chunk]) -> Generation:
        n = len(chunks)
        prompt = n * 1000
        completion = 100
        reasoning = self.reasoning_for.get(n, 0)
        return Generation(
            answer="grounded answer",
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=prompt + completion + reasoning,
            model="grok-4.7",
        )


def test_ether_counts_prompt_tokens_not_total_tokens() -> None:
    measure = measure_question(
        ReasoningPipeline({3: 500, 2: 900, 1: 50}),
        FakeGate(min_chunks=2),
        _question("r1", n_chunks=3),
        pricing_model="grok-4.7",
    )

    assert measure.baseline_tokens == 3000
    assert measure.min_tokens_at_quality == 2000
    assert measure.ether_tokens == 1000


def test_ether_does_not_change_when_only_reasoning_changes() -> None:
    quiet = measure_question(
        ReasoningPipeline({}), FakeGate(min_chunks=2), _question("r", n_chunks=3), pricing_model="grok-4.7"
    )
    noisy = measure_question(
        ReasoningPipeline({3: 700, 2: 40, 1: 2000}),
        FakeGate(min_chunks=2),
        _question("r", n_chunks=3),
        pricing_model="grok-4.7",
    )

    assert quiet.ether_tokens == noisy.ether_tokens == 1000
    assert quiet.baseline_tokens == noisy.baseline_tokens
    assert quiet.min_tokens_at_quality == noisy.min_tokens_at_quality


def test_steps_still_report_prompt_completion_and_total_tokens() -> None:
    measure = measure_question(
        ReasoningPipeline({3: 500}), FakeGate(min_chunks=3), _question("r", n_chunks=3), pricing_model="grok-4.7"
    )
    step = measure.steps[0]

    assert (step.prompt_tokens, step.completion_tokens, step.total_tokens) == (3000, 100, 3600)


def test_question_costs_include_reasoning_tokens() -> None:
    from tokenyield.usage import estimate_cost_usd

    measure = measure_question(
        ReasoningPipeline({3: 500, 2: 300, 1: 0}),
        FakeGate(min_chunks=2),
        _question("r", n_chunks=3),
        pricing_model="grok-4.7",
    )

    # Billed output is total - prompt = completion + reasoning.
    baseline = estimate_cost_usd("grok-4.7", 3000, 600)
    minimum = estimate_cost_usd("grok-4.7", 2000, 400)
    assert measure.baseline_cost_usd == round(baseline, 6)
    assert measure.min_cost_at_quality_usd == round(minimum, 6)
    assert measure.ether_cost_usd == round(baseline - minimum, 6)


def test_unanswerable_baseline_tokens_are_prompt_tokens_and_cost_includes_reasoning() -> None:
    from tokenyield.usage import estimate_cost_usd

    report = run_suite(
        ReasoningPipeline({3: 500}),
        FakeGate(min_chunks=1),
        [_question("u", category="unanswerable", n_chunks=3)],
        pricing_model="grok-4.7",
    )
    row = report["questions"][0]

    assert row["baseline_tokens"] == 3000
    assert row["min_tokens_at_quality"] == 3000
    assert row["baseline_cost_usd"] == round(estimate_cost_usd("grok-4.7", 3000, 600), 6)
