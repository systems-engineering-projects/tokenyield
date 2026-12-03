"""Adapter contracts for the ether harness. No subject-app imports."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, Sequence


@dataclass(frozen=True)
class Chunk:
    """One retrieved context piece, best-first when returned from ``Pipeline.retrieve``.

    ``raw`` is adapter-private. The harness slices the sequence and does not read it.
    """

    text: str
    id: str = ""
    score: float | None = None
    raw: Any = None


@dataclass(frozen=True)
class GoldQuestion:
    id: str
    question: str
    category: str = "answerable"
    must_mention: tuple[str, ...] = ()
    meta: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Generation:
    answer: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    model: str = ""


@dataclass(frozen=True)
class GateResult:
    passed: bool
    faithfulness: float | None = None
    context_relevant: bool = True
    refused: bool = False
    detail: str = ""


class SkipQuestion(Exception):
    """Adapter raises this from ``retrieve`` to skip with a reason."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


class Pipeline(Protocol):
    def retrieve(self, question: GoldQuestion) -> Sequence[Chunk]:
        """Return context chunks, best-first."""
        ...

    def generate(self, question: GoldQuestion, chunks: Sequence[Chunk]) -> Generation:
        """Answer ``question`` using exactly ``chunks``."""
        ...


class QualityGate(Protocol):
    name: str

    def evaluate(
        self,
        question: GoldQuestion,
        generation: Generation,
        chunks: Sequence[Chunk],
    ) -> GateResult:
        """Whether this generation still meets the adapter's quality floor."""
        ...
