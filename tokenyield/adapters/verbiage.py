"""TrueAI / Verbiage adapter: first Pipeline + QualityGate for the ether harness.

Requires VERBIAGE_ROOT (or --verbiage-root). Loads Verbiage's eval corpus, records
chat token usage from app.llm_client's HTTP client, and reuses NliJudge. Ablation lives in
tokenyield.harness.
"""

from __future__ import annotations

import asyncio
import importlib
import os
import sys
import time
from pathlib import Path
from typing import Any, Sequence

from tokenyield.ether import FAST_MIN_FAITHFULNESS, passes_quality
from tokenyield.harness import run_suite as harness_run_suite
from tokenyield.types import Chunk, GateResult, Generation, GoldQuestion, SkipQuestion
from tokenyield.usage import UsageLedger, has_price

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


class VerbiageSetupError(RuntimeError):
    """Verbiage can't be measured as set up. Raised before any LLM call or DB connection."""


# Everything the adapter calls in Verbiage. Checked before a run so a Verbiage change
# stops the run with a clear message instead of failing (or miscounting) per question.
_REQUIRED_VERBIAGE_NAMES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("app.llm_client", ("remote_chat", "answer_with_context", "get_async_client")),
    ("app.main", ("_retrieve_for_ask", "_ask_prompt_from_chunks")),
    ("app.retrieval", ("normalize_retrieval_query",)),
    ("app.ask_router", ("resolve_ask_route", "retrieve_nearby_storm_chunks")),
    ("app.corrective", ("is_soft_refuse", "rewrite_query_for_retry")),
    ("app.models", ("AskRequest", "ClaimContext")),
    ("app.db", ("create_db",)),
    ("app.monitoring.ask_run_log", ("RetrieveOutcome",)),
    # Verbiage's eval helpers in tests/eval, put on sys.path by setup_verbiage.
    ("runner", ("load_gold_questions", "_included_blocks")),
    ("judges", ("NliJudge", "FaithfulnessResult", "is_refusal", "split_claims")),
    ("embedding_cache", ("CachedEmbedder",)),
    ("seed", ("seed_corpus_sync",)),
)


def check_verbiage_setup() -> tuple[str, str]:
    """Return ``(model, chat_url)`` of the LLM Verbiage will call, or raise VerbiageSetupError.

    Messages name modules, functions and models only, never key values.
    """
    for module_name, names in _REQUIRED_VERBIAGE_NAMES:
        try:
            module = importlib.import_module(module_name)
        except ImportError as exc:
            raise VerbiageSetupError(
                f"Verbiage module {module_name} could not be imported ({exc}). "
                "The adapter may need updating for this Verbiage version."
            ) from exc
        for name in names:
            if not hasattr(module, name):
                raise VerbiageSetupError(
                    f"Verbiage no longer has {module_name}.{name}. "
                    "The adapter needs updating for this Verbiage version."
                )

    from app.monitoring.ask_run_log import RetrieveOutcome

    if "chunks" not in getattr(RetrieveOutcome, "__dataclass_fields__", {}) and not hasattr(
        RetrieveOutcome, "chunks"
    ):
        raise VerbiageSetupError(
            "Verbiage's RetrieveOutcome no longer has a chunks field. "
            "The adapter needs updating for this Verbiage version."
        )

    from app import llm_client

    remote = llm_client.remote_chat()
    if not remote:
        raise VerbiageSetupError(
            "Verbiage has no remote LLM set up (XAI_API_KEY or OPENAI_API_KEY in its .env). "
            "tokenyield can't count tokens for a local model."
        )
    _provider, _api_key, model, chat_url = remote
    if not has_price(str(model)):
        raise VerbiageSetupError(
            f"No price for model {model!r} in tokenyield/usage.py. "
            "Add it to the price table before measuring."
        )
    return str(model), str(chat_url)


class _UsageRecordingClient:
    """Wraps Verbiage's shared HTTP client and records `usage` from chat responses.

    Verbiage's own request, retry and error code runs unchanged. Only successful
    responses to ``chat_url`` are recorded; other requests, such as embeddings, pass
    through uncounted.
    """

    def __init__(self, client: Any, ledger: UsageLedger, model: str, chat_url: str) -> None:
        self._client = client
        self._ledger = ledger
        self._model = model
        self._chat_url = chat_url

    async def post(self, url: Any, *args: Any, **kwargs: Any) -> Any:
        resp = await self._client.post(url, *args, **kwargs)
        if str(url) == self._chat_url and 200 <= int(getattr(resp, "status_code", 0)) < 300:
            try:
                data = resp.json()
            except Exception:
                data = None
            usage = data.get("usage") if isinstance(data, dict) else None
            if usage:
                self._ledger.record_usage(self._model, usage)
        return resp

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)


def install_chat_usage_hook(ledger: UsageLedger, *, model: str, chat_url: str) -> None:
    """Route app.llm_client's HTTP client through a wrapper that records chat usage."""
    from app import llm_client as lc

    original = getattr(lc.get_async_client, "_tokenyield_original", lc.get_async_client)

    def get_async_client() -> _UsageRecordingClient:
        return _UsageRecordingClient(original(), ledger, model, chat_url)

    get_async_client._tokenyield_original = original  # type: ignore[attr-defined]
    lc.get_async_client = get_async_client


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
    if raw.get("expect_lexical_rescue"):
        # Verbiage marks retrieval probes this way; its faithfulness eval skips them.
        meta["expect_lexical_rescue"] = True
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

    def __init__(self, conn, embedder, ledger: UsageLedger, model: str) -> None:
        self.conn = conn
        self.embedder = embedder
        self.ledger = ledger
        self.model = model

    def retrieve(self, question: GoldQuestion) -> list[Chunk]:
        return asyncio.run(self._retrieve(question))

    def generate(self, question: GoldQuestion, chunks: Sequence[Chunk]) -> Generation:
        return asyncio.run(self._generate(question, chunks))

    async def _retrieve(self, question: GoldQuestion) -> list[Chunk]:
        if question.meta.get("expect_lexical_rescue"):
            # A retrieval probe, not a user question: Verbiage does not grade its
            # answer, so skip it before any retrieval or LLM spend.
            raise SkipQuestion("lexical_rescue_probe")

        from app.ask_router import resolve_ask_route, retrieve_nearby_storm_chunks
        from app.corrective import is_soft_refuse, rewrite_query_for_retry
        from app.main import _ask_prompt_from_chunks, _retrieve_for_ask
        from app.models import AskRequest, ClaimContext
        from app.retrieval import normalize_retrieval_query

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

        # Search with the normalized question, as Verbiage does; prompts keep the original.
        retrieval_q = normalize_retrieval_query(question.question)
        retrieval_req = req.model_copy(update={"question": retrieval_q})
        vec = (await self.embedder.embed_many([retrieval_q]))[0]
        outcome = await _retrieve_for_ask(
            self.conn, retrieval_req, vec, self.embedder.model, "eval", None
        )
        top_chunks = list(outcome.chunks)

        if question.category == "unanswerable":
            return _wrap_chunks(top_chunks)
        if not top_chunks:
            return []

        # Mirror production rewrite-once: soft refuse → reformulate → re-retrieve once.
        probe = await self._generate(question, _wrap_chunks(top_chunks))
        if is_soft_refuse(probe.answer):
            rewritten = rewrite_query_for_retry(question.question)
            if rewritten:
                # A failure here propagates, so the question is recorded as an error
                # instead of silently measuring the first set of passages.
                retry_q = normalize_retrieval_query(rewritten)
                retry_req = req.model_copy(update={"question": retry_q})
                retry_vec = (await self.embedder.embed_many([retry_q]))[0]
                retry_outcome = await _retrieve_for_ask(
                    self.conn, retry_req, retry_vec, self.embedder.model, "eval", None
                )
                top2 = list(retry_outcome.chunks)
                # Second prompt still asks the original question (production behavior).
                if top2 and _ask_prompt_from_chunks(question.question, top2) is not None:
                    top_chunks = top2
        return _wrap_chunks(top_chunks)

    async def _generate(self, question: GoldQuestion, chunks: Sequence[Chunk]) -> Generation:
        from app import llm_client
        from app.main import _ask_prompt_from_chunks

        raws = _raw_chunks(chunks)
        start = len(self.ledger.calls)
        prompt = _ask_prompt_from_chunks(question.question, raws)
        model = self.model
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
        if usage["n_calls"] == 0 or usage["total_tokens"] <= 0:
            # e.g. a fallback to a local model, or a response without usage.
            raise RuntimeError(
                "the LLM answered but no token usage was recorded, so this call can't be measured"
            )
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
    """Run ether measurement over the Verbiage gold set. Caller must have setup_verbiage().

    Raises VerbiageSetupError before any LLM call or DB connection if Verbiage can't be
    measured as set up.
    """
    model, chat_url = check_verbiage_setup()

    from embedding_cache import CachedEmbedder
    from judges import NliJudge
    from runner import load_gold_questions

    ledger = UsageLedger()
    install_chat_usage_hook(ledger, model=model, chat_url=chat_url)

    gold = load_gold_questions()
    if question_ids:
        wanted = set(question_ids)
        gold = [q for q in gold if q["id"] in wanted]
    if limit is not None:
        gold = gold[:limit]

    conn = open_eval_connection()
    embedder = CachedEmbedder()
    nli_judge = NliJudge()
    pipeline = VerbiagePipeline(conn, embedder, ledger, model)
    gate = VerbiageNliGate(nli_judge)
    questions = [_gold_question(q) for q in gold]
    try:
        return harness_run_suite(
            pipeline,
            gate,
            questions,
            ledger=ledger,
            pricing_model=model,
        )
    finally:
        conn.close()

