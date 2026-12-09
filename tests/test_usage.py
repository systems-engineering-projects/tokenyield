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
