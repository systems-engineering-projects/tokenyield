"""Accumulate per-call LLM token usage and estimated cost."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


# USD per 1M tokens (input, output). Keys are exact model ids. estimate_cost_usd prices
# unknown models at gpt-4o-mini rates; check has_price first where that would mislead.
_PRICE_PER_MTOK: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    # xAI model pages (docs.grok.com), 2026-12-09; prices confirmed by the user. Prompts
    # of 200k tokens or more cost double; Verbiage caps context far below that.
    "grok-4.6": (2.00, 6.00),
    "grok-4.7": (2.00, 6.00),
}


def has_price(model: str) -> bool:
    """True when the price table has an exact entry for ``model``."""
    return model in _PRICE_PER_MTOK


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    in_rate, out_rate = _PRICE_PER_MTOK.get(model, _PRICE_PER_MTOK["gpt-4o-mini"])
    return (prompt_tokens * in_rate + completion_tokens * out_rate) / 1_000_000.0


def billed_output_tokens(prompt_tokens: int, completion_tokens: int, total_tokens: int) -> int:
    """Output tokens the provider bills: ``max(completion, total - prompt)``.

    xAI reports reasoning tokens in ``total_tokens`` but not in ``completion_tokens``;
    OpenAI already counts them in ``completion_tokens``. ``total - prompt`` covers both
    without counting reasoning twice. A missing or too-small total never lowers the count.
    """
    return max(completion_tokens, total_tokens - prompt_tokens)


def _reasoning_tokens(usage: dict[str, Any]) -> int:
    """Reported reasoning tokens, for visibility only; 0 when the provider gives none."""
    details = usage.get("completion_tokens_details")
    if not isinstance(details, dict):
        return 0
    return int(details.get("reasoning_tokens") or 0)


def format_token_count(tokens: int) -> str:
    """Format a token count with thousands separators, e.g. 1234567 -> '1,234,567'."""
    return f"{tokens:,}"


@dataclass
class CallRecord:
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    label: str = ""
    reasoning_tokens: int = 0

    @classmethod
    def from_usage(
        cls,
        model: str,
        usage: dict[str, Any],
        *,
        label: str = "",
    ) -> CallRecord:
        prompt = int(usage.get("prompt_tokens") or 0)
        completion = int(usage.get("completion_tokens") or 0)
        total = int(usage.get("total_tokens") or (prompt + completion))
        return cls(
            model=model,
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=total,
            estimated_cost_usd=estimate_cost_usd(
                model, prompt, billed_output_tokens(prompt, completion, total)
            ),
            label=label,
            reasoning_tokens=_reasoning_tokens(usage),
        )


@dataclass
class UsageLedger:
    """Thread-unsafe list of call records; fine for sequential eval runs."""

    calls: list[CallRecord] = field(default_factory=list)

    def record(self, call: CallRecord) -> None:
        self.calls.append(call)

    def record_usage(
        self,
        model: str,
        usage: dict[str, Any],
        *,
        label: str = "",
    ) -> CallRecord:
        call = CallRecord.from_usage(model, usage, label=label)
        self.record(call)
        return call

    def clear(self) -> None:
        self.calls.clear()

    @property
    def prompt_tokens(self) -> int:
        return sum(c.prompt_tokens for c in self.calls)

    @property
    def completion_tokens(self) -> int:
        return sum(c.completion_tokens for c in self.calls)

    @property
    def reasoning_tokens(self) -> int:
        return sum(c.reasoning_tokens for c in self.calls)

    @property
    def total_tokens(self) -> int:
        return sum(c.total_tokens for c in self.calls)

    @property
    def estimated_cost_usd(self) -> float:
        return sum(c.estimated_cost_usd for c in self.calls)

    def snapshot(self) -> dict[str, Any]:
        return {
            "n_calls": len(self.calls),
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "total_tokens": self.total_tokens,
            "estimated_cost_usd": round(self.estimated_cost_usd, 6),
            "calls": [asdict(c) for c in self.calls],
        }

    def totals_since(self, start_index: int) -> dict[str, int | float]:
        slice_ = self.calls[start_index:]
        prompt = sum(c.prompt_tokens for c in slice_)
        completion = sum(c.completion_tokens for c in slice_)
        reasoning = sum(c.reasoning_tokens for c in slice_)
        total = sum(c.total_tokens for c in slice_)
        cost = sum(c.estimated_cost_usd for c in slice_)
        return {
            "n_calls": len(slice_),
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "reasoning_tokens": reasoning,
            "total_tokens": total,
            "estimated_cost_usd": round(cost, 6),
        }
