"""TrueAI / Verbiage adapter: first Pipeline + QualityGate for the ether harness.

Requires VERBIAGE_ROOT (or --verbiage-root). Loads Verbiage's eval corpus, wraps
OpenAI usage from app.llm_client, and reuses NliJudge. Ablation lives in
tokenyield.harness.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path
from typing import Any, Sequence

from tokenyield.ether import FAST_MIN_FAITHFULNESS, passes_quality
from tokenyield.harness import run_suite as harness_run_suite
from tokenyield.types import Chunk, GateResult, Generation, GoldQuestion, SkipQuestion
from tokenyield.usage import UsageLedger

DEFAULT_EVAL_DB_URL = "postgresql://postgres:postgres@localhost:5433/verbiage_eval"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (no dependency). Does not override existing env vars."""
    if not path.is_file():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        # Strip unquoted inline comments (common in Verbiage .env).
        if value and value[0] not in "'\"" and " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value


def setup_verbiage(root: Path) -> Path:
    """Put Verbiage on sys.path and load its .env before importing app.*."""
    root = root.resolve()
    if not (root / "app").is_dir():
        raise FileNotFoundError(f"VERBIAGE_ROOT does not look like Verbiage: {root}")
    _load_dotenv(root / ".env")
    os.environ.setdefault("VERBIAGE_EVAL", "1")
    os.environ.setdefault("EVAL_DATABASE_URL", DEFAULT_EVAL_DB_URL)
    # Measure harness does not need a collector; Verbiage .env may enable OTEL.
    os.environ["OTEL_ENABLED"] = "0"
    # Prefer Verbiage first so `import app` / eval helpers resolve correctly.
    for p in (str(root), str(root / "tests" / "eval")):
        if p in sys.path:
            sys.path.remove(p)
        sys.path.insert(0, p)
    return root


def install_openai_usage_hook(ledger: UsageLedger) -> None:
    """Replace app.llm_client._answer_openai so each call records OpenAI usage."""
    import asyncio as _asyncio
    import random

    import httpx

    from app import llm_client as lc
    from app.config import LLM_MAX_ATTEMPTS, LLM_OPENAI_MODEL, LLM_TIMEOUT_SECONDS, OPENAI_API_KEY
    from app.errors import LLMRateLimitedError, LLMServiceError, LLMUpstreamTimeoutError
    from app.http_client import get_async_client
    from app.monitoring.metrics import record_upstream_timeout

    async def _answer_openai_tracked(prompt: str, temperature: float | None = None) -> str:
        last_exc: BaseException | None = None
        for attempt in range(LLM_MAX_ATTEMPTS):
            try:
                payload: dict[str, Any] = {
                    "model": LLM_OPENAI_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "stream": False,
                }
                if temperature is not None:
                    payload["temperature"] = temperature
                client = get_async_client()
                resp = await client.post(
                    lc.OPENAI_CHAT_URL,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {OPENAI_API_KEY}",
                    },
                    json=payload,
                    timeout=LLM_TIMEOUT_SECONDS,
                )
                if resp.status_code == 429:
                    raise LLMRateLimitedError("OpenAI rate limited")
                if resp.status_code >= 400:
                    raise LLMServiceError(
                        f"OpenAI API error {resp.status_code}: {resp.text[:200]}"
                    )
                data = resp.json()
                usage = data.get("usage") or {}
                ledger.record_usage(LLM_OPENAI_MODEL, usage)
                choice = (data.get("choices") or [None])[0]
                if not choice:
                    raise LLMServiceError("OpenAI response had no choices")
                msg = choice.get("message") or {}
                return (msg.get("content") or "").strip()
            except httpx.TimeoutException:
                last_exc = LLMUpstreamTimeoutError("OpenAI request timed out")
                if attempt < LLM_MAX_ATTEMPTS - 1:
                    delay = 1.0 * (2**attempt)
                    jitter = random.uniform(0, delay * 0.5)
                    await _asyncio.sleep(delay + jitter)
                else:
                    record_upstream_timeout("llm_openai")
                    raise last_exc
                continue
            except (LLMRateLimitedError, LLMUpstreamTimeoutError) as e:
                last_exc = e
                if attempt < LLM_MAX_ATTEMPTS - 1:
                    delay = 1.0 * (2**attempt)
                    jitter = random.uniform(0, delay * 0.5)
                    await _asyncio.sleep(delay + jitter)
                else:
                    raise
                continue
            except LLMServiceError:
                raise
            break
        if last_exc:
            raise last_exc
        raise RuntimeError("OpenAI LLM retries exhausted")

    lc._answer_openai = _answer_openai_tracked  # type: ignore[assignment]


def _connect_eval_db(url: str):
    import psycopg2

    last_exc = None
    for _ in range(30):
        try:
            return psycopg2.connect(url)
        except psycopg2.OperationalError as e:
            last_exc = e
            time.sleep(1)
    raise RuntimeError(f"could not connect to eval DB at {url}: {last_exc}")


def open_eval_connection():
    """Create schema + seed frozen corpus on EVAL_DATABASE_URL (compose must be up)."""
    from app.db import create_db
    from embedding_cache import CachedEmbedder
    from seed import seed_corpus_sync

    url = os.getenv("EVAL_DATABASE_URL", DEFAULT_EVAL_DB_URL)
    conn = _connect_eval_db(url)
    create_db(conn)
    # Idempotent re-runs: wipe prior corpus (chunks/embeddings cascade from documents).
    with conn.cursor() as cur:
        cur.execute("TRUNCATE documents CASCADE")
    conn.commit()
    seed_corpus_sync(conn, embedder=CachedEmbedder())
    return conn


_NO_CONTEXT_ANSWER = "I don't have relevant context to answer that question."


def _pricing_model() -> str:
    from app.config import LLM_OPENAI_MODEL

    return str(LLM_OPENAI_MODEL)


def _blocks_from_chunks(top_chunks: list) -> list[str]:
    from runner import _included_blocks

    return _included_blocks(top_chunks)


def _passes_quality(
    *,
    category: str,
    refused: bool,
    faithfulness: float,
    context_relevant: bool,
) -> bool:
    return passes_quality(
        category=category,
        refused=refused,
        faithfulness=faithfulness,
        context_relevant=context_relevant,
        min_faithfulness=FAST_MIN_FAITHFULNESS,
    )


def _raw_chunks(chunks: Sequence[Chunk]) -> list:
    raws = []
    for chunk in chunks:
        raws.append(chunk.raw if chunk.raw is not None else chunk)
    return raws


def _wrap_chunks(top_chunks: list) -> list[Chunk]:
    wrapped: list[Chunk] = []
    for chunk in top_chunks:
        text = getattr(chunk, "text", None)
        if text is None:
            text = str(chunk)
        chunk_id = getattr(chunk, "id", None)
        if chunk_id is None:
            chunk_id = getattr(chunk, "chunk_id", "")
        score = getattr(chunk, "score", None)
        score_f = float(score) if isinstance(score, (int, float)) and not isinstance(score, bool) else None
        wrapped.append(
            Chunk(text=str(text), id=str(chunk_id or ""), score=score_f, raw=chunk)
        )
    return wrapped


def _gold_question(raw: dict) -> GoldQuestion:
    meta: dict[str, Any] = {"query_mode": raw.get("query_mode", "auto")}
    if raw.get("claim_context") is not None:
        meta["claim_context"] = raw["claim_context"]
    must = raw.get("must_mention") or ()
    return GoldQuestion(
        id=raw["id"],
        question=raw["question"],
        category=raw.get("category", "answerable"),
        must_mention=tuple(must),
        meta=meta,
    )


class VerbiagePipeline:
    """Verbiage retrieval, rewrite-once probe, and one-shot generation."""

    def __init__(self, conn, embedder, ledger: UsageLedger) -> None:
        self.conn = conn
        self.embedder = embedder
        self.ledger = ledger

    def retrieve(self, question: GoldQuestion) -> list[Chunk]:
        return asyncio.run(self._retrieve(question))

    def generate(self, question: GoldQuestion, chunks: Sequence[Chunk]) -> Generation:
        return asyncio.run(self._generate(question, chunks))

    async def _retrieve(self, question: GoldQuestion) -> list[Chunk]:
        from app.ask_router import resolve_ask_route, retrieve_nearby_storm_chunks
        from app.corrective import is_soft_refuse, rewrite_query_for_retry
        from app.main import _ask_prompt_from_chunks, _retrieve_for_ask
        from app.models import AskRequest, ClaimContext

        claim_ctx_raw = question.meta.get("claim_context")
        claim_context = ClaimContext(**claim_ctx_raw) if claim_ctx_raw else None
        query_mode = question.meta.get("query_mode", "auto")
        req = AskRequest(
            question=question.question,
            query_mode=query_mode,
            claim_context=claim_context,
        )

        route = resolve_ask_route(question.question, req.query_mode, req.claim_context)
        if route == "nearby_storm":
            # No LLM generation — nothing to meter as ether for v0.
            await retrieve_nearby_storm_chunks(self.conn, req)
            raise SkipQuestion("nearby_storm_no_llm")

        if question.category == "unanswerable":
            vec = (await self.embedder.embed_many([question.question]))[0]
            top_chunks = await _retrieve_for_ask(
                self.conn, req, vec, self.embedder.model, "eval", None
            )
            return _wrap_chunks(top_chunks)

        vec = (await self.embedder.embed_many([question.question]))[0]
        top_chunks = await _retrieve_for_ask(
            self.conn, req, vec, self.embedder.model, "eval", None
        )
        if not top_chunks:
            return []

        # Mirror production rewrite-once: soft refuse → reformulate → re-retrieve once.
        probe = await self._generate(question, _wrap_chunks(top_chunks))
        if is_soft_refuse(probe.answer):
            rewritten = rewrite_query_for_retry(question.question)
            if rewritten:
                try:
                    vec2 = (await self.embedder.embed_many([rewritten]))[0]
                    req2 = AskRequest(
                        question=rewritten,
                        query_mode=query_mode,
                        claim_context=claim_context,
                    )
                    top2 = await _retrieve_for_ask(
                        self.conn, req2, vec2, self.embedder.model, "eval", None
                    )
                    # Second prompt still asks the original question (production behavior).
                    if top2 and _ask_prompt_from_chunks(question.question, top2) is not None:
                        top_chunks = top2
                except Exception:
                    pass
        return _wrap_chunks(top_chunks)

    async def _generate(self, question: GoldQuestion, chunks: Sequence[Chunk]) -> Generation:
        from app import llm_client
        from app.main import _ask_prompt_from_chunks

        raws = _raw_chunks(chunks)
        start = len(self.ledger.calls)
        prompt = _ask_prompt_from_chunks(question.question, raws)
        model = _pricing_model()
        if prompt is None:
            usage = self.ledger.totals_since(start)
            return Generation(
                answer=_NO_CONTEXT_ANSWER,
                prompt_tokens=int(usage["prompt_tokens"]),
                completion_tokens=int(usage["completion_tokens"]),
                total_tokens=int(usage["total_tokens"]),
                model=model,
            )

        answer = await llm_client.answer_with_context(prompt, temperature=0.0)
        usage = self.ledger.totals_since(start)
        return Generation(
            answer=answer,
            prompt_tokens=int(usage["prompt_tokens"]),
            completion_tokens=int(usage["completion_tokens"]),
            total_tokens=int(usage["total_tokens"]),
            model=model,
        )


class VerbiageNliGate:
    """NLI faithfulness == 1.0, plus the same refusal and must-mention checks as before."""

    name = "verbiage-nli-faithfulness>=1.0"

    def __init__(self, nli_judge) -> None:
        self.nli_judge = nli_judge

    def evaluate(
        self,
        question: GoldQuestion,
        generation: Generation,
        chunks: Sequence[Chunk],
    ) -> GateResult:
        from app.main import _ask_prompt_from_chunks
        from judges import FaithfulnessResult, is_refusal, split_claims

        raws = _raw_chunks(chunks)
        prompt = _ask_prompt_from_chunks(question.question, raws)
        if prompt is None:
            refused = True
            faithfulness = 1.0
            context_relevant = True
            return self._result(
                question,
                refused=refused,
                faithfulness=faithfulness,
                context_relevant=context_relevant,
            )

        blocks = _blocks_from_chunks(raws)
        context_str = prompt.split("Context:\n", 1)[-1].rsplit("\n\nQuestion:", 1)[0]
        refused = is_refusal(generation.answer)
        if question.must_mention:
            blob = " ".join(blocks).lower()
            context_relevant = all(term.lower() in blob for term in question.must_mention)
        else:
            context_relevant = True

        if question.category == "unanswerable":
            faithfulness = 1.0 if refused else 0.0
            return self._result(
                question,
                refused=refused,
                faithfulness=faithfulness,
                context_relevant=True,
            )

        if refused:
            return self._result(
                question,
                refused=True,
                faithfulness=1.0,
                context_relevant=context_relevant,
            )

        claims = split_claims(generation.answer)
        premises = blocks + ([context_str] if context_str else [])
        verdicts = self.nli_judge.judge(premises, claims)
        fr = FaithfulnessResult(
            question_id="",
            category=question.category,
            answer=generation.answer,
            refused=False,
            context_relevant=context_relevant,
            verdicts=verdicts,
        )
        return self._result(
            question,
            refused=False,
            faithfulness=fr.faithfulness,
            context_relevant=context_relevant,
        )

    def _result(
        self,
        question: GoldQuestion,
        *,
        refused: bool,
        faithfulness: float,
        context_relevant: bool,
    ) -> GateResult:
        return GateResult(
            passed=_passes_quality(
                category=question.category,
                refused=refused,
                faithfulness=faithfulness,
                context_relevant=context_relevant,
            ),
            faithfulness=faithfulness,
            context_relevant=context_relevant,
            refused=refused,
        )


def run_suite(
    *,
    limit: int | None = None,
    question_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Run ether measurement over the Verbiage gold set. Caller must have setup_verbiage()."""
    from embedding_cache import CachedEmbedder
    from judges import NliJudge
    from runner import load_gold_questions

    ledger = UsageLedger()
    install_openai_usage_hook(ledger)

    gold = load_gold_questions()
    if question_ids:
        wanted = set(question_ids)
        gold = [q for q in gold if q["id"] in wanted]
    if limit is not None:
        gold = gold[:limit]

    conn = open_eval_connection()
    embedder = CachedEmbedder()
    nli_judge = NliJudge()
    pipeline = VerbiagePipeline(conn, embedder, ledger)
    gate = VerbiageNliGate(nli_judge)
    questions = [_gold_question(q) for q in gold]
    try:
        return harness_run_suite(
            pipeline,
            gate,
            questions,
            ledger=ledger,
            pricing_model=_pricing_model(),
        )
    finally:
        conn.close()

