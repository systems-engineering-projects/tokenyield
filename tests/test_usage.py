"""Unit tests for the usage ledger — no Verbiage / OpenAI."""

from __future__ import annotations

import pytest

from tokenyield.usage import CallRecord, UsageLedger, estimate_cost_usd, format_token_count


def test_estimate_cost_known_model() -> None:
    # gpt-4o-mini: $0.15 / $0.60 per 1M
    cost = estimate_cost_usd("gpt-4o-mini", prompt_tokens=1_000_000, completion_tokens=1_000_000)
    assert cost == 0.15 + 0.60


def test_estimate_cost_unknown_model_falls_back_to_mini() -> None:
    known = estimate_cost_usd("gpt-4o-mini", 1000, 500)
    unknown = estimate_cost_usd("totally-unknown-model", 1000, 500)
    assert unknown == known


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        (0, "0"),
        (999, "999"),
        (1_000, "1,000"),
        (1_234_567, "1,234,567"),
        (-1_500, "-1,500"),
    ],
)
def test_format_token_count(tokens: int, expected: str) -> None:
    assert format_token_count(tokens) == expected


def test_call_record_from_usage_sums_and_costs() -> None:
    call = CallRecord.from_usage(
        "gpt-4o-mini",
        {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        label="baseline",
    )
    assert call.prompt_tokens == 100
    assert call.completion_tokens == 50
    assert call.total_tokens == 150
    assert call.label == "baseline"
    assert call.estimated_cost_usd == estimate_cost_usd("gpt-4o-mini", 100, 50)


def test_call_record_infers_total_when_missing() -> None:
    call = CallRecord.from_usage("gpt-4o-mini", {"prompt_tokens": 10, "completion_tokens": 5})
    assert call.total_tokens == 15


def test_ledger_totals_and_snapshot() -> None:
    ledger = UsageLedger()
    ledger.record_usage("gpt-4o-mini", {"prompt_tokens": 100, "completion_tokens": 20})
    ledger.record_usage("gpt-4o-mini", {"prompt_tokens": 50, "completion_tokens": 10})

    assert ledger.prompt_tokens == 150
    assert ledger.completion_tokens == 30
    assert ledger.total_tokens == 180
    assert ledger.estimated_cost_usd == (
        estimate_cost_usd("gpt-4o-mini", 100, 20) + estimate_cost_usd("gpt-4o-mini", 50, 10)
    )

    snap = ledger.snapshot()
    assert snap["n_calls"] == 2
    assert snap["prompt_tokens"] == 150
    assert snap["completion_tokens"] == 30
    assert snap["total_tokens"] == 180
    assert len(snap["calls"]) == 2


def test_ledger_totals_since() -> None:
    ledger = UsageLedger()
    ledger.record_usage("gpt-4o-mini", {"prompt_tokens": 100, "completion_tokens": 0})
    start = len(ledger.calls)
    ledger.record_usage("gpt-4o-mini", {"prompt_tokens": 40, "completion_tokens": 10})
    ledger.record_usage("gpt-4o-mini", {"prompt_tokens": 20, "completion_tokens": 5})

    since = ledger.totals_since(start)
    assert since["n_calls"] == 2
    assert since["prompt_tokens"] == 60
    assert since["completion_tokens"] == 15
    assert since["total_tokens"] == 75


def test_ledger_clear() -> None:
    ledger = UsageLedger()
    ledger.record_usage("gpt-4o-mini", {"prompt_tokens": 1, "completion_tokens": 1})
    ledger.clear()
    assert ledger.calls == []
    assert ledger.total_tokens == 0


def test_format_token_count_does_not_print_environment(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("VERBIAGE_ROOT", "/fake/verbiage")
    format_token_count(1_000)
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""


@pytest.mark.parametrize("model", ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"])
def test_has_price_true_for_priced_models(model: str) -> None:
    from tokenyield.usage import has_price

    assert has_price(model) is True


@pytest.mark.parametrize("model", ["totally-unknown-model", "", "GPT-4O-MINI"])
def test_has_price_false_for_models_without_a_price(model: str) -> None:
    from tokenyield.usage import has_price

    assert has_price(model) is False


def test_estimate_cost_still_falls_back_for_unpriced_model() -> None:
    from tokenyield.usage import has_price

    assert not has_price("totally-unknown-model")
    assert estimate_cost_usd("totally-unknown-model", 1000, 500) == estimate_cost_usd(
        "gpt-4o-mini", 1000, 500
    )


@pytest.mark.parametrize("model", ["grok-4.6", "grok-4.7"])
def test_grok_prices_match_the_confirmed_rates(model: str) -> None:
    """Added after review: $2.00 input and $6.00 output per 1M tokens, confirmed by the user."""
    from tokenyield.usage import has_price

    assert has_price(model)
    assert estimate_cost_usd(model, 1_000_000, 0) == 2.00
    assert estimate_cost_usd(model, 0, 1_000_000) == 6.00


@pytest.mark.parametrize(
    ("prompt", "completion", "total", "expected"),
    [
        pytest.param(2056, 251, 2541, 485, id="grok-reasoning-outside-completion"),
        pytest.param(1000, 400, 1400, 400, id="openai-reasoning-inside-completion"),
        pytest.param(100, 50, 150, 50, id="plain"),
        pytest.param(100, 50, 0, 50, id="missing-total-falls-back-to-completion"),
        pytest.param(100, 50, 120, 50, id="too-small-total-never-lowers-cost"),
        pytest.param(0, 0, 0, 0, id="all-zero"),
    ],
)
def test_billed_output_tokens(prompt: int, completion: int, total: int, expected: int) -> None:
    from tokenyield.usage import billed_output_tokens

    assert billed_output_tokens(prompt, completion, total) == expected


def test_call_record_reads_reasoning_tokens_from_details() -> None:
    call = CallRecord.from_usage(
        "grok-4.7",
        {
            "prompt_tokens": 2056,
            "completion_tokens": 251,
            "total_tokens": 2541,
            "completion_tokens_details": {"reasoning_tokens": 234},
        },
    )

    assert call.reasoning_tokens == 234


def test_call_record_reasoning_tokens_default_to_zero_without_details() -> None:
    call = CallRecord.from_usage(
        "gpt-4o-mini", {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150}
    )

    assert call.reasoning_tokens == 0


@pytest.mark.parametrize(
    "details",
    [
        pytest.param(None, id="details-none"),
        pytest.param({}, id="details-empty"),
        pytest.param({"reasoning_tokens": None}, id="reasoning-none"),
    ],
)
def test_call_record_tolerates_missing_reasoning_value(details: object) -> None:
    call = CallRecord.from_usage(
        "grok-4.7",
        {
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "total_tokens": 15,
            "completion_tokens_details": details,
        },
    )

    assert call.reasoning_tokens == 0


def test_call_record_prices_reasoning_at_the_output_rate() -> None:
    call = CallRecord.from_usage(
        "grok-4.7",
        {
            "prompt_tokens": 2056,
            "completion_tokens": 251,
            "total_tokens": 2541,
            "completion_tokens_details": {"reasoning_tokens": 234},
        },
    )

    assert call.estimated_cost_usd == pytest.approx(estimate_cost_usd("grok-4.7", 2056, 485))
    assert call.estimated_cost_usd > estimate_cost_usd("grok-4.7", 2056, 251)


def test_call_record_does_not_price_reasoning_twice_when_included_in_completion() -> None:
    """OpenAI shape: completion already holds the reasoning, total = prompt + completion."""
    call = CallRecord.from_usage(
        "gpt-4.1",
        {
            "prompt_tokens": 1000,
            "completion_tokens": 400,
            "total_tokens": 1400,
            "completion_tokens_details": {"reasoning_tokens": 300},
        },
    )

    assert call.reasoning_tokens == 300
    assert call.estimated_cost_usd == estimate_cost_usd("gpt-4.1", 1000, 400)


def test_usage_without_reasoning_costs_the_same_as_before() -> None:
    call = CallRecord.from_usage(
        "gpt-4o-mini", {"prompt_tokens": 1234, "completion_tokens": 567, "total_tokens": 1801}
    )

    assert call.estimated_cost_usd == estimate_cost_usd("gpt-4o-mini", 1234, 567)


def test_live_check_calls_cost_about_two_and_a_half_cents_not_one_point_nine() -> None:
    """The four grok-4.7 calls of the 2026-12-09 live check (prompt, completion, total)."""
    ledger = UsageLedger()
    for prompt, completion, total in [
        (2056, 251, 2541),
        (2056, 171, 2531),
        (1724, 150, 2033),
        (1545, 75, 1822),
    ]:
        ledger.record_usage(
            "grok-4.7",
            {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": total},
        )

    # Input 7381 * $2 + billed output 1546 * $6, per 1M = $0.024038.
    assert ledger.estimated_cost_usd == pytest.approx(0.024038, abs=1e-6)
    assert ledger.snapshot()["estimated_cost_usd"] == pytest.approx(0.024038, abs=1e-6)
    assert ledger.estimated_cost_usd > 0.0186 * 1.25


def test_ledger_reasoning_tokens_in_total_snapshot_and_totals_since() -> None:
    def usage(prompt: int, completion: int, reasoning: int) -> dict:
        return {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": prompt + completion + reasoning,
            "completion_tokens_details": {"reasoning_tokens": reasoning},
        }

    ledger = UsageLedger()
    ledger.record_usage("grok-4.7", usage(100, 10, 30))
    start = len(ledger.calls)
    ledger.record_usage("grok-4.7", usage(200, 20, 40))
    ledger.record_usage("grok-4.7", {"prompt_tokens": 50, "completion_tokens": 5})

    assert ledger.reasoning_tokens == 70
    snap = ledger.snapshot()
    assert snap["reasoning_tokens"] == 70
    assert [c["reasoning_tokens"] for c in snap["calls"]] == [30, 40, 0]
    assert ledger.totals_since(start)["reasoning_tokens"] == 40
    assert ledger.totals_since(len(ledger.calls))["reasoning_tokens"] == 0
