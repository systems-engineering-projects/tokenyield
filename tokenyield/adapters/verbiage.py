"""TrueAI / Verbiage adapter: dogfood harness, not the public tokenyield API.

Requires VERBIAGE_ROOT (or --verbiage-root). Loads Verbiage's eval corpus, wraps
OpenAI usage from app.llm_client, reuses NliJudge, and ablates context to estimate
ether tokens.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from tokenyield.ether import (
    FAST_MIN_FAITHFULNESS,
    compute_ether_tokens,
    cost_usd_for_usage,
    costs_from_ablation_steps,
    min_tokens_at_quality_from_ablation,
    passes_quality,
    summarize_suite,
)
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

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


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


async def _generate_and_judge(
    question: str,
    top_chunks: list,
    *,
    nli_judge,
    must_mention: list[str],
    category: str,
    ledger: UsageLedger,
) -> tuple[str, list[str], str, bool, float, bool, dict[str, int | float]]:
    """Generate from a chunk prefix; return answer, blocks, context, refused, faith, ctx_ok, usage."""
    from app import llm_client
    from app.main import _ask_prompt_from_chunks
    from judges import FaithfulnessResult, is_refusal, split_claims

    start = len(ledger.calls)
    prompt = _ask_prompt_from_chunks(question, top_chunks)
    if prompt is None:
        usage = ledger.totals_since(start)
        return (
            "I don't have relevant context to answer that question.",
            [],
            "",
            True,
            1.0,
            True,
            usage,
        )

    answer = await llm_client.answer_with_context(prompt, temperature=0.0)
    blocks = _blocks_from_chunks(top_chunks)
    context_str = prompt.split("Context:\n", 1)[-1].rsplit("\n\nQuestion:", 1)[0]
    refused = is_refusal(answer)
    usage = ledger.totals_since(start)

    # Mirror runner.QAResult.context_relevant against the blocks the model saw.
    if must_mention:
        blob = " ".join(blocks).lower()
        context_relevant = all(term.lower() in blob for term in must_mention)
    else:
        context_relevant = True

    if category == "unanswerable":
        faithfulness = 1.0 if refused else 0.0
        return answer, blocks, context_str, refused, faithfulness, True, usage

    if refused:
        return answer, blocks, context_str, True, 1.0, context_relevant, usage

    claims = split_claims(answer)
    premises = blocks + ([context_str] if context_str else [])
    verdicts = nli_judge.judge(premises, claims)
    fr = FaithfulnessResult(
        question_id="",
        category=category,
        answer=answer,
        refused=False,
        context_relevant=context_relevant,
        verdicts=verdicts,
    )
    return answer, blocks, context_str, False, fr.faithfulness, context_relevant, usage


async def measure_question(
    conn,
    q: dict,
    *,
    embedder,
    nli_judge,
    ledger: UsageLedger,
) -> QuestionMeasure:
    """Baseline + drop-lowest-chunk ablation → ether tokens for one gold question."""
    from app.ask_router import resolve_ask_route, retrieve_nearby_storm_chunks
    from app.main import _retrieve_for_ask
    from app.models import AskRequest, ClaimContext

    qid = q["id"]
    category = q["category"]
    question = q["question"]
    must_mention = q.get("must_mention", [])

    claim_ctx_raw = q.get("claim_context")
    claim_context = ClaimContext(**claim_ctx_raw) if claim_ctx_raw else None
    req = AskRequest(
        question=question,
        query_mode=q.get("query_mode", "auto"),
        claim_context=claim_context,
    )

    route = resolve_ask_route(question, req.query_mode, req.claim_context)
    if route == "nearby_storm":
        # No LLM generation — nothing to meter as ether for v0.
        _answer, _chunks = await retrieve_nearby_storm_chunks(conn, req)
        return QuestionMeasure(
            question_id=qid,
            category=category,
            skipped=True,
            skip_reason="nearby_storm_no_llm",
        )

    if category == "unanswerable":
        # Still run once for spend visibility; ether not counted in suite sum.
        vec = (await embedder.embed_many([question]))[0]
        top_chunks = await _retrieve_for_ask(conn, req, vec, embedder.model, "eval", None)
        answer, _blocks, _ctx, refused, faith, ctx_ok, usage = await _generate_and_judge(
            question,
            top_chunks,
            nli_judge=nli_judge,
            must_mention=must_mention,
            category=category,
            ledger=ledger,
        )
        passed = _passes_quality(
            category=category, refused=refused, faithfulness=faith, context_relevant=ctx_ok
        )
        prompt_tok = int(usage["prompt_tokens"])
        completion_tok = int(usage["completion_tokens"])
        call_cost = cost_usd_for_usage(
            _pricing_model(),
            prompt_tokens=prompt_tok,
            completion_tokens=completion_tok,
        )
        return QuestionMeasure(
            question_id=qid,
            category=category,
            skipped=True,
            skip_reason="unanswerable_no_ether",
            baseline_tokens=int(usage["total_tokens"]),
            min_tokens_at_quality=int(usage["total_tokens"]) if passed else 0,
            ether_tokens=0,
            baseline_cost_usd=round(call_cost, 6),
            min_cost_at_quality_usd=round(call_cost, 6) if passed else 0.0,
            ether_cost_usd=0.0,
            baseline_faithfulness=faith,
            gate_pass=passed,
            n_chunks_baseline=len(top_chunks),
            n_chunks_min=len(top_chunks) if passed else 0,
            steps=[
                AblationStep(
                    n_chunks=len(top_chunks),
                    total_tokens=int(usage["total_tokens"]),
                    prompt_tokens=prompt_tok,
                    completion_tokens=completion_tok,
                    faithfulness=faith,
                    context_relevant=ctx_ok,
                    refused=refused,
                    passed=passed,
                    answer_preview=answer[:160],
                )
            ],
        )

    try:
        vec = (await embedder.embed_many([question]))[0]
        top_chunks = await _retrieve_for_ask(conn, req, vec, embedder.model, "eval", None)
    except Exception as e:
        return QuestionMeasure(question_id=qid, category=category, error=str(e))

    if not top_chunks:
        return QuestionMeasure(
            question_id=qid,
            category=category,
            skipped=True,
            skip_reason="no_chunks_retrieved",
        )

    # Mirror production rewrite-once: soft refuse → reformulate → re-retrieve once.
    from app.corrective import is_soft_refuse, rewrite_query_for_retry
    from app.main import _ask_prompt_from_chunks

    probe_answer, _b, _c, _ref, _f, _ctx, _u = await _generate_and_judge(
        question,
        top_chunks,
        nli_judge=nli_judge,
        must_mention=must_mention,
        category=category,
        ledger=ledger,
    )
    if is_soft_refuse(probe_answer):
        rewritten = rewrite_query_for_retry(question)
        if rewritten:
            try:
                vec2 = (await embedder.embed_many([rewritten]))[0]
                req2 = AskRequest(
                    question=rewritten,
                    query_mode=q.get("query_mode", "auto"),
                    claim_context=claim_context,
                )
                top2 = await _retrieve_for_ask(
                    conn, req2, vec2, embedder.model, "eval", None
                )
                # Second prompt still asks the original question (production behavior).
                if top2 and _ask_prompt_from_chunks(question, top2) is not None:
                    top_chunks = top2
            except Exception:
                pass

    steps: list[AblationStep] = []
    baseline_tokens = 0
    baseline_faith = 0.0
    baseline_pass = False
    ablation_outcomes: list[tuple[int, bool]] = []

    # Drop lowest-ranked chunks (from the end) until quality fails.
    for n in range(len(top_chunks), 0, -1):
        subset = top_chunks[:n]
        answer, _blocks, _ctx, refused, faith, ctx_ok, usage = await _generate_and_judge(
            question,
            subset,
            nli_judge=nli_judge,
            must_mention=must_mention,
            category=category,
            ledger=ledger,
        )
        tokens = int(usage["total_tokens"])
        passed = _passes_quality(
            category=category, refused=refused, faithfulness=faith, context_relevant=ctx_ok
        )
        steps.append(
            AblationStep(
                n_chunks=n,
                total_tokens=tokens,
                prompt_tokens=int(usage["prompt_tokens"]),
                completion_tokens=int(usage["completion_tokens"]),
                faithfulness=faith,
                context_relevant=ctx_ok,
                refused=refused,
                passed=passed,
                answer_preview=(answer or "")[:160],
            )
        )
        ablation_outcomes.append((tokens, passed))
        if n == len(top_chunks):
            baseline_tokens = tokens
            baseline_faith = faith
            baseline_pass = passed
        if not passed:
            # Further cuts only remove more context; stop once quality breaks.
            break

    min_tokens = min_tokens_at_quality_from_ablation(ablation_outcomes)
    ether = compute_ether_tokens(baseline_tokens, min_tokens)
    model = _pricing_model()
    baseline_cost, min_cost, ether_cost = costs_from_ablation_steps(model, steps)
    if min_tokens is None:
        # Baseline itself failed the gate — ether undefined; report 0 with gate_pass=False.
        return QuestionMeasure(
            question_id=qid,
            category=category,
            baseline_tokens=baseline_tokens,
            min_tokens_at_quality=0,
            ether_tokens=0,
            baseline_cost_usd=round(baseline_cost, 6),
            min_cost_at_quality_usd=0.0,
            ether_cost_usd=0.0,
            baseline_faithfulness=baseline_faith,
            gate_pass=False,
            n_chunks_baseline=len(top_chunks),
            n_chunks_min=0,
            steps=steps,
        )

    min_n = 0
    for step in steps:
        if step.passed:
            min_n = step.n_chunks
        else:
            break

    return QuestionMeasure(
        question_id=qid,
        category=category,
        baseline_tokens=baseline_tokens,
        min_tokens_at_quality=min_tokens,
        ether_tokens=ether,
        baseline_cost_usd=round(baseline_cost, 6),
        min_cost_at_quality_usd=round(min_cost or 0.0, 6),
        ether_cost_usd=round(ether_cost, 6),
        baseline_faithfulness=baseline_faith,
        gate_pass=baseline_pass,
        n_chunks_baseline=len(top_chunks),
        n_chunks_min=min_n,
        steps=steps,
    )


def measure_question_sync(conn, q: dict, *, embedder, nli_judge, ledger: UsageLedger) -> QuestionMeasure:
    return asyncio.run(
        measure_question(conn, q, embedder=embedder, nli_judge=nli_judge, ledger=ledger)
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
    results: list[QuestionMeasure] = []

    try:
        for q in gold:
            print(f"MYDEBUG → measuring {q['id']} ({q['category']})", flush=True)
            qm = measure_question_sync(
                conn, q, embedder=embedder, nli_judge=nli_judge, ledger=ledger
            )
            results.append(qm)
            print(
                f"MYDEBUG → {q['id']}: ether={qm.ether_tokens} "
                f"baseline={qm.baseline_tokens} min={qm.min_tokens_at_quality} "
                f"gate={qm.gate_pass} skip={qm.skipped}",
                flush=True,
            )
    finally:
        conn.close()

    return summarize_suite(
        results,
        ledger.snapshot(),
        pricing_model=_pricing_model(),
    )
