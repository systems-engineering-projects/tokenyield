"""Verbiage adapter behavior against stand-ins for Verbiage's app.* modules — no Verbiage, network or key."""

from __future__ import annotations

import sys
import types
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from tokenyield import measure
from tokenyield.adapters import verbiage

CHAT_URL = "https://api.x.ai/v1/chat/completions"
EMBED_URL = "https://api.x.ai/v1/embeddings"
API_KEY = "xai-SECRET-KEY-VALUE"
OPENAI_KEY = "sk-OTHER-SECRET-VALUE"
USAGE = {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}


# ---------------------------------------------------------------------------
# Stand-ins that copy the shapes of Verbiage's modules
# ---------------------------------------------------------------------------


@dataclass
class FakeChunk:
    id: str
    text: str
    score: float = 0.5


@dataclass
class RetrieveOutcome:
    chunks: list
    top_cosine: float | None = None
    gate_blocked: bool = False
    rescued: bool = False
    retrieval_mode: str = "auto"
    auto_routed: bool = False
    rerank_ms: float | None = None
    pool_chunks: list = field(default_factory=list)


class FakeResp:
    def __init__(self, status_code: int, payload: dict | None = None, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.text = text
        self.headers: dict[str, str] = {}

    def json(self) -> dict:
        return self._payload


class FakeClient:
    def __init__(self, env: "Env") -> None:
        self.env = env

    async def post(self, url: str, headers=None, json=None, timeout=None) -> FakeResp:
        if "embeddings" in url:
            self.env.embed_posts.append(json)
            return FakeResp(
                200,
                {"data": [{"embedding": [0.1]}], "usage": {"prompt_tokens": 7, "total_tokens": 7}},
            )
        self.env.chat_posts.append(json)
        if self.env.chat_script:
            step = self.env.chat_script.pop(0)
            if step is not None:
                return step
        idx = len(self.env.chat_posts) - 1
        answer = self.env.answers[idx] if idx < len(self.env.answers) else "A grounded answer."
        payload: dict[str, Any] = {
            "model": json["model"],
            "choices": [{"message": {"content": answer}}],
        }
        if self.env.usage is not None:
            payload["usage"] = self.env.usage
        return FakeResp(200, payload)


class Env:
    """Mutable scenario state shared by the stand-in modules."""

    def __init__(self) -> None:
        self.remote: tuple | None = ("xai", API_KEY, "gpt-4.1", CHAT_URL)
        self.usage: dict | None = dict(USAGE)
        self.answers: list[str] = []
        self.chat_script: list[FakeResp | None] = []
        self.chat_posts: list[dict] = []
        self.embed_posts: list[dict] = []
        self.embedded: list[str] = []
        self.retrieve_script: list[Any] = [[FakeChunk("c1", "alpha"), FakeChunk("c2", "beta")]]
        self.retrieve_calls: list[tuple[str, Any]] = []
        self.gold: list[dict] = [
            {"id": "q1", "question": "What is X?", "category": "answerable", "must_mention": []}
        ]
        self.fallback_to_local = False
        self.db_opened = 0
        self.modules: dict[str, types.ModuleType] = {}


def _mod(name: str, **attrs: Any) -> types.ModuleType:
    m = types.ModuleType(name)
    for k, v in attrs.items():
        setattr(m, k, v)
    return m


def _build_modules(env: Env) -> dict[str, types.ModuleType]:
    client = FakeClient(env)

    class LLMServiceError(Exception): ...

    class LLMRateLimitedError(Exception): ...

    class LLMUpstreamTimeoutError(Exception): ...

    errors = _mod(
        "app.errors",
        LLMServiceError=LLMServiceError,
        LLMRateLimitedError=LLMRateLimitedError,
        LLMUpstreamTimeoutError=LLMUpstreamTimeoutError,
    )
    config = _mod(
        "app.config",
        LLM_MAX_ATTEMPTS=2,
        LLM_OPENAI_MODEL="gpt-4o-mini",
        LLM_XAI_MODEL="gpt-4.1",
        LLM_TIMEOUT_SECONDS=5,
        LLM_TEMPERATURE=0.2,
        LLM_FALLBACK_TO_LOCAL=False,
        OPENAI_API_KEY=OPENAI_KEY,
        XAI_API_KEY=API_KEY,
        XAI_CHAT_URL=CHAT_URL,
    )
    http_client = _mod("app.http_client", get_async_client=lambda: client)
    metrics = _mod(
        "app.monitoring.metrics",
        record_upstream_timeout=lambda *_a, **_k: None,
        record_upstream_fallback=lambda *_a, **_k: None,
    )
    ask_run_log = _mod("app.monitoring.ask_run_log", RetrieveOutcome=RetrieveOutcome)
    monitoring = _mod("app.monitoring")
    monitoring.__path__ = []  # type: ignore[attr-defined]

    llm = _mod("app.llm_client", OPENAI_CHAT_URL="https://api.openai.com/v1/chat/completions")
    llm.get_async_client = http_client.get_async_client  # bound at import, like the real module

    def remote_chat():
        return env.remote

    async def _answer_remote(prompt, *, provider, api_key, model, chat_url, temperature=None):
        for attempt in range(config.LLM_MAX_ATTEMPTS):
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
            }
            if temperature is not None:
                payload["temperature"] = temperature
            resp = await llm.get_async_client().post(
                chat_url,
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
                timeout=config.LLM_TIMEOUT_SECONDS,
            )
            if resp.status_code == 429:
                if attempt < config.LLM_MAX_ATTEMPTS - 1:
                    continue
                raise LLMRateLimitedError("rate limited")
            if resp.status_code >= 400:
                raise LLMServiceError(f"API error {resp.status_code}: {resp.text[:200]}")
            data = resp.json()
            choice = (data.get("choices") or [None])[0]
            if not choice:
                raise LLMServiceError("response had no choices")
            return ((choice.get("message") or {}).get("content") or "").strip()
        raise RuntimeError("retries exhausted")

    async def _answer_ollama(prompt, temperature=None):
        return "local ollama answer"

    async def answer_with_context(prompt, temperature=None):
        temp = config.LLM_TEMPERATURE if temperature is None else temperature
        remote = llm.remote_chat()
        if remote:
            provider, key, model, url = remote
            try:
                return await llm._answer_remote(
                    prompt,
                    provider=provider,
                    api_key=key,
                    model=model,
                    chat_url=url,
                    temperature=temp,
                )
            except Exception:
                if env.fallback_to_local:
                    return await llm._answer_ollama(prompt, temperature=temp)
                raise
        return await llm._answer_ollama(prompt, temperature=temp)

    llm.remote_chat = remote_chat
    llm._answer_remote = _answer_remote
    llm._answer_ollama = _answer_ollama
    llm.answer_with_context = answer_with_context

    class AskRequest:
        def __init__(self, question, query_mode="auto", claim_context=None) -> None:
            self.question = question
            self.query_mode = query_mode
            self.claim_context = claim_context

        def model_copy(self, update=None):
            new = AskRequest(self.question, self.query_mode, self.claim_context)
            for k, v in (update or {}).items():
                setattr(new, k, v)
            return new

    class ClaimContext:
        def __init__(self, **kw) -> None:
            self.__dict__.update(kw)

    models = _mod("app.models", AskRequest=AskRequest, ClaimContext=ClaimContext)

    async def _retrieve_for_ask(conn, req, vec, embedding_model, endpoint, reranker, candidate_k=None):
        env.retrieve_calls.append((req.question, vec))
        idx = min(len(env.retrieve_calls) - 1, len(env.retrieve_script) - 1)
        step = env.retrieve_script[idx]
        if isinstance(step, Exception):
            raise step
        return RetrieveOutcome(chunks=list(step))

    def _ask_prompt_from_chunks(question, top_chunks, follow_up=None):
        if not top_chunks:
            return None
        return "Context:\n" + "\n".join(c.text for c in top_chunks) + f"\n\nQuestion: {question}"

    main = _mod(
        "app.main",
        _retrieve_for_ask=_retrieve_for_ask,
        _ask_prompt_from_chunks=_ask_prompt_from_chunks,
    )

    async def retrieve_nearby_storm_chunks(conn, req):
        return []

    ask_router = _mod(
        "app.ask_router",
        resolve_ask_route=lambda q, mode, ctx: "nearby_storm" if "storm" in q else "rag",
        retrieve_nearby_storm_chunks=retrieve_nearby_storm_chunks,
    )
    corrective = _mod(
        "app.corrective",
        is_soft_refuse=lambda a: a.startswith("SOFT"),
        rewrite_query_for_retry=lambda q: "rewritten q",
    )
    retrieval = _mod("app.retrieval", normalize_retrieval_query=lambda q: f"norm:{q}")
    db = _mod("app.db", create_db=lambda conn: None)

    class CachedEmbedder:
        model = "fake-embed"

        async def embed_many(self, texts):
            env.embedded.extend(texts)
            # Goes through the shared HTTP client, as Verbiage's embedder does.
            resp = await http_client.get_async_client().post(
                EMBED_URL, json={"input": list(texts)}
            )
            assert resp.json()["data"][0]["embedding"] == [0.1]
            return [[t] for t in texts]

    class FaithfulnessResult:
        def __init__(self, **kw) -> None:
            self.__dict__.update(kw)
            self.faithfulness = 1.0

    class NliJudge:
        def judge(self, premises, claims):
            return [{"ok": True} for _ in claims]

    judges = _mod(
        "judges",
        FaithfulnessResult=FaithfulnessResult,
        NliJudge=NliJudge,
        is_refusal=lambda a: a.startswith("I don't"),
        split_claims=lambda a: [a],
    )
    runner = _mod(
        "runner",
        load_gold_questions=lambda: list(env.gold),
        _included_blocks=lambda chunks: [c.text for c in chunks],
    )
    app = _mod("app")
    app.__path__ = []  # type: ignore[attr-defined]
    for name, m in [
        ("llm_client", llm),
        ("config", config),
        ("errors", errors),
        ("http_client", http_client),
        ("main", main),
        ("models", models),
        ("retrieval", retrieval),
        ("corrective", corrective),
        ("ask_router", ask_router),
        ("db", db),
        ("monitoring", monitoring),
    ]:
        setattr(app, name, m)
    monitoring.metrics = metrics  # type: ignore[attr-defined]
    monitoring.ask_run_log = ask_run_log  # type: ignore[attr-defined]

    return {
        "app": app,
        "app.llm_client": llm,
        "app.config": config,
        "app.errors": errors,
        "app.http_client": http_client,
        "app.main": main,
        "app.models": models,
        "app.retrieval": retrieval,
        "app.corrective": corrective,
        "app.ask_router": ask_router,
        "app.db": db,
        "app.monitoring": monitoring,
        "app.monitoring.metrics": metrics,
        "app.monitoring.ask_run_log": ask_run_log,
        "embedding_cache": _mod("embedding_cache", CachedEmbedder=CachedEmbedder),
        "judges": judges,
        "runner": runner,
        "seed": _mod("seed", seed_corpus_sync=lambda conn, embedder=None: None),
    }


class _FakeConn:
    def close(self) -> None:
        pass


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> Env:
    e = Env()
    e.modules = _build_modules(e)
    for name, m in e.modules.items():
        monkeypatch.setitem(sys.modules, name, m)
    # httpx ships with Verbiage, not with tokenyield; the adapter may import it.
    monkeypatch.setitem(sys.modules, "httpx", _mod("httpx", TimeoutException=type("TimeoutException", (Exception,), {})))

    def fake_open() -> _FakeConn:
        e.db_opened += 1
        return _FakeConn()

    monkeypatch.setattr(verbiage, "open_eval_connection", fake_open)
    # setup_verbiage edits these; monkeypatch restores them afterwards.
    monkeypatch.setenv("OTEL_ENABLED", "1")
    monkeypatch.setenv("VERBIAGE_EVAL", "0")
    monkeypatch.setenv("EVAL_DATABASE_URL", "postgresql://fake/fake")
    monkeypatch.setattr(sys, "path", list(sys.path))
    return e


def _root(tmp_path: Path) -> Path:
    root = tmp_path / "verbiage"
    (root / "app").mkdir(parents=True)
    return root


def _run(env: Env, tmp_path: Path) -> dict:
    verbiage.setup_verbiage(_root(tmp_path))
    return verbiage.run_suite()


def _q(report: dict, qid: str = "q1") -> dict:
    return next(q for q in report["questions"] if q["question_id"] == qid)


# ---------------------------------------------------------------------------
# A. Search the way Verbiage does
# ---------------------------------------------------------------------------


def test_answerable_reads_chunks_from_outcome_and_measures_them(env: Env, tmp_path: Path) -> None:
    report = _run(env, tmp_path)

    assert report["errors"] == []
    assert _q(report)["n_chunks_baseline"] == 2


def test_answerable_embeds_and_searches_with_normalized_question(env: Env, tmp_path: Path) -> None:
    _run(env, tmp_path)

    assert env.embedded[0] == "norm:What is X?"
    question_searched, vec = env.retrieve_calls[0]
    assert question_searched == "norm:What is X?"
    assert vec == ["norm:What is X?"]


def test_prompt_still_uses_the_original_question(env: Env, tmp_path: Path) -> None:
    _run(env, tmp_path)

    assert env.chat_posts
    for post in env.chat_posts:
        content = post["messages"][0]["content"]
        assert "Question: What is X?" in content
        assert "norm:" not in content


def test_unanswerable_reads_outcome_and_normalizes_question(env: Env, tmp_path: Path) -> None:
    env.gold = [{"id": "u1", "question": "Is it haunted?", "category": "unanswerable"}]
    env.answers = ["I don't have that information."]

    report = _run(env, tmp_path)

    assert report["errors"] == []
    assert env.retrieve_calls[0][0] == "norm:Is it haunted?"
    assert _q(report, "u1")["n_chunks_baseline"] == 2


def test_retry_after_soft_refusal_normalizes_rewritten_question(env: Env, tmp_path: Path) -> None:
    env.answers = ["SOFT refusal"]
    env.retrieve_script = [
        [FakeChunk("c1", "alpha"), FakeChunk("c2", "beta")],
        [FakeChunk("d1", "one"), FakeChunk("d2", "two"), FakeChunk("d3", "three")],
    ]

    report = _run(env, tmp_path)

    assert env.embedded[:2] == ["norm:What is X?", "norm:rewritten q"]
    assert [c[0] for c in env.retrieve_calls[:2]] == ["norm:What is X?", "norm:rewritten q"]
    assert env.retrieve_calls[1][1] == ["norm:rewritten q"]
    # The retry's passages replace the first set, and the prompt keeps the original question.
    assert _q(report)["n_chunks_baseline"] == 3
    for post in env.chat_posts:
        assert "rewritten" not in post["messages"][0]["content"]


def test_failed_retry_is_recorded_as_a_question_error(env: Env, tmp_path: Path) -> None:
    env.answers = ["SOFT refusal"]
    env.retrieve_script = [[FakeChunk("c1", "alpha")], RuntimeError("retry search broke")]

    report = _run(env, tmp_path)

    assert report["errors"] == ["q1"]
    assert "retry search broke" in _q(report)["error"]


def test_retry_with_no_passages_keeps_the_first_set(env: Env, tmp_path: Path) -> None:
    env.answers = ["SOFT refusal"]
    env.retrieve_script = [[FakeChunk("c1", "alpha"), FakeChunk("c2", "beta")], []]

    report = _run(env, tmp_path)

    assert report["errors"] == []
    assert _q(report)["n_chunks_baseline"] == 2


# ---------------------------------------------------------------------------
# B. Count tokens for every LLM call
# ---------------------------------------------------------------------------


def test_every_chat_call_is_counted_in_the_report(env: Env, tmp_path: Path) -> None:
    report = _run(env, tmp_path)

    n = len(env.chat_posts)
    assert n >= 2
    assert report["usage"]["n_calls"] == n
    assert report["usage"]["prompt_tokens"] == 100 * n
    assert report["usage"]["completion_tokens"] == 20 * n
    assert report["usage"]["total_tokens"] == 120 * n


def test_generation_tokens_reach_the_question_steps(env: Env, tmp_path: Path) -> None:
    report = _run(env, tmp_path)

    step = _q(report)["steps"][0]
    assert (step["prompt_tokens"], step["completion_tokens"], step["total_tokens"]) == (100, 20, 120)
    assert _q(report)["baseline_tokens"] == 100


def test_embedding_requests_pass_through_and_are_not_counted(env: Env, tmp_path: Path) -> None:
    report = _run(env, tmp_path)

    assert env.embed_posts, "embedding request should still reach the client"
    assert env.chat_posts, "the question should have reached the LLM"
    assert report["usage"]["n_calls"] == len(env.chat_posts)
    assert report["usage"]["total_tokens"] == 120 * len(env.chat_posts)


def test_generation_uses_temperature_zero(env: Env, tmp_path: Path) -> None:
    _run(env, tmp_path)

    assert env.chat_posts
    assert all(p["temperature"] == 0.0 for p in env.chat_posts)


def test_retried_rate_limited_call_is_counted_once(env: Env, tmp_path: Path) -> None:
    env.chat_script = [FakeResp(429, text="slow down")]

    report = _run(env, tmp_path)

    assert report["errors"] == []
    # One extra post for the 429, but only successful responses are recorded.
    assert len(env.chat_posts) > report["usage"]["n_calls"]
    assert report["usage"]["n_calls"] == len(env.chat_posts) - 1
    assert report["usage"]["total_tokens"] == 120 * report["usage"]["n_calls"]


def test_failed_chat_calls_record_no_usage_and_error_the_question(env: Env, tmp_path: Path) -> None:
    env.chat_script = [FakeResp(500, text="upstream down")] * 5

    report = _run(env, tmp_path)

    assert env.chat_posts, "the question should have reached the LLM"
    assert report["errors"] == ["q1"]
    assert report["usage"]["n_calls"] == 0


@pytest.mark.parametrize("usage", [None, {}], ids=["no-usage-key", "empty-usage"])
def test_answer_without_recorded_tokens_errors_the_question(
    usage: dict | None, env: Env, tmp_path: Path
) -> None:
    env.usage = usage

    report = _run(env, tmp_path)

    assert env.chat_posts, "the question should have reached the LLM"
    assert report["errors"] == ["q1"]
    assert _q(report)["error"]
    assert report["ether_tokens"] == 0


def test_local_ollama_fallback_errors_instead_of_reporting_zero_tokens(
    env: Env, tmp_path: Path
) -> None:
    env.fallback_to_local = True
    env.chat_script = [FakeResp(500, text="down")] * 5

    report = _run(env, tmp_path)

    assert env.chat_posts, "the question should have reached the LLM"
    assert report["errors"] == ["q1"]
    assert _q(report)["error"]


def test_no_passages_gives_no_context_answer_with_zero_tokens_and_no_error(
    env: Env, tmp_path: Path
) -> None:
    env.gold = [{"id": "u1", "question": "Is it haunted?", "category": "unanswerable"}]
    env.retrieve_script = [[]]

    report = _run(env, tmp_path)

    assert report["errors"] == []
    assert env.chat_posts == []
    step = _q(report, "u1")["steps"][0]
    assert step["total_tokens"] == 0
    assert "relevant context" in step["answer_preview"]


def test_answerable_with_no_passages_is_skipped_without_llm_call(env: Env, tmp_path: Path) -> None:
    env.retrieve_script = [[]]

    report = _run(env, tmp_path)

    assert report["errors"] == []
    assert env.chat_posts == []
    assert _q(report)["skip_reason"] == "no_chunks_retrieved"


def test_nearby_storm_question_is_skipped_without_llm_call(env: Env, tmp_path: Path) -> None:
    env.gold = [{"id": "s1", "question": "Any storm nearby?", "category": "answerable"}]

    report = _run(env, tmp_path)

    assert report["errors"] == []
    assert env.chat_posts == []
    assert _q(report, "s1")["skip_reason"] == "nearby_storm_no_llm"


def test_gold_question_keeps_lexical_rescue_flag_in_meta() -> None:
    raw = {"id": "p1", "question": "A or B", "expect_lexical_rescue": True}

    assert verbiage._gold_question(raw).meta["expect_lexical_rescue"] is True


@pytest.mark.parametrize("extra", [{}, {"expect_lexical_rescue": False}])
def test_gold_question_leaves_flag_out_when_absent_or_false(extra: dict) -> None:
    raw = {"id": "p1", "question": "A or B", **extra}

    assert "expect_lexical_rescue" not in verbiage._gold_question(raw).meta


def test_lexical_rescue_probe_is_skipped_before_retrieval_or_llm(env: Env, tmp_path: Path) -> None:
    env.gold = [
        {
            "id": "probe",
            "question": "Harborline or crypto",
            "category": "answerable",
            "expect_lexical_rescue": True,
        }
    ]

    report = _run(env, tmp_path)

    assert report["errors"] == []
    assert _q(report, "probe")["skip_reason"] == "lexical_rescue_probe"
    assert env.chat_posts == []
    assert env.embed_posts == []
    assert env.retrieve_calls == []


def test_unflagged_question_still_runs_next_to_a_lexical_rescue_probe(env: Env, tmp_path: Path) -> None:
    env.gold = [
        {"id": "probe", "question": "A or B", "category": "answerable", "expect_lexical_rescue": True},
        {"id": "q1", "question": "What is X?", "category": "answerable"},
    ]

    report = _run(env, tmp_path)

    assert report["errors"] == []
    assert _q(report, "probe")["skip_reason"] == "lexical_rescue_probe"
    assert _q(report, "q1")["skipped"] is False
    assert _q(report, "q1")["n_chunks_baseline"] == 2
    assert len(env.chat_posts) >= 1


# ---------------------------------------------------------------------------
# C. Right model and price; stop before spending
# ---------------------------------------------------------------------------


def test_report_names_the_model_remote_chat_returns(env: Env, tmp_path: Path) -> None:
    # Config says gpt-4o-mini; remote_chat says gpt-4.1 (as when Grok is selected).
    report = _run(env, tmp_path)

    assert report["pricing_model"] == "gpt-4.1"
    assert {c["model"] for c in report["usage"]["calls"]} == {"gpt-4.1"}
    assert _q(report)["steps"]


def test_setup_error_class_exists() -> None:
    assert issubclass(verbiage.VerbiageSetupError, Exception)  # assumed name


def _cli(env: Env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> tuple[int, str, Path]:
    out = tmp_path / "report.json"
    # Real setup_verbiage and run_suite run, against the stand-ins.
    code = measure.main(
        ["--verbiage-root", str(_root(tmp_path)), "--out", str(out), "--no-docs"]
    )
    captured = capsys.readouterr()
    return code, captured.out + captured.err, out


def _assert_stopped_before_spending(env: Env, out: Path, text: str) -> None:
    assert env.db_opened == 0
    assert env.chat_posts == []
    assert env.embed_posts == []
    assert not out.exists()
    assert API_KEY not in text
    assert OPENAI_KEY not in text


def test_unpriced_model_stops_with_exit_2_before_any_spend(
    env: Env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env.remote = ("xai", API_KEY, "grok-unpriced-model-x", CHAT_URL)

    code, text, out = _cli(env, tmp_path, monkeypatch, capsys)

    assert code == 2
    assert "grok-unpriced-model-x" in text
    _assert_stopped_before_spending(env, out, text)


def test_no_remote_llm_stops_with_exit_2_before_any_spend(
    env: Env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env.remote = None

    code, text, out = _cli(env, tmp_path, monkeypatch, capsys)

    assert code == 2
    assert text.strip()
    _assert_stopped_before_spending(env, out, text)


@pytest.mark.parametrize(
    ("module", "attr"),
    [
        ("app.llm_client", "remote_chat"),
        ("app.llm_client", "answer_with_context"),
        ("app.llm_client", "get_async_client"),
        ("app.main", "_retrieve_for_ask"),
        ("app.main", "_ask_prompt_from_chunks"),
        ("app.retrieval", "normalize_retrieval_query"),
    ],
)
def test_missing_verbiage_function_stops_with_exit_2_naming_it(
    module: str,
    attr: str,
    env: Env,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delattr(env.modules[module], attr)

    code, text, out = _cli(env, tmp_path, monkeypatch, capsys)

    assert code == 2
    assert attr in text
    _assert_stopped_before_spending(env, out, text)


def test_cli_with_supported_setup_runs_and_exits_zero(
    env: Env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, text, out = _cli(env, tmp_path, monkeypatch, capsys)

    assert code == 0
    assert out.is_file()
    assert "gpt-4.1" in text
    assert API_KEY not in text


# ---------------------------------------------------------------------------
# Added after review (code-reviewer findings 2 and 3, approved by the user)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("module", "attr"),
    [
        ("runner", "load_gold_questions"),
        ("runner", "_included_blocks"),
        ("judges", "NliJudge"),
        ("judges", "FaithfulnessResult"),
        ("judges", "is_refusal"),
        ("judges", "split_claims"),
        ("embedding_cache", "CachedEmbedder"),
        ("seed", "seed_corpus_sync"),
        ("app.db", "create_db"),
        ("app.monitoring.ask_run_log", "RetrieveOutcome"),
    ],
)
def test_missing_eval_helper_stops_with_exit_2_naming_it(
    module: str,
    attr: str,
    env: Env,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delattr(env.modules[module], attr)

    code, text, out = _cli(env, tmp_path, monkeypatch, capsys)

    assert code == 2
    assert attr in text
    _assert_stopped_before_spending(env, out, text)


def test_retrieve_outcome_without_chunks_stops_with_exit_2(
    env: Env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    @dataclass
    class OutcomeWithoutChunks:
        passages: list

    monkeypatch.setattr(env.modules["app.monitoring.ask_run_log"], "RetrieveOutcome", OutcomeWithoutChunks)

    code, text, out = _cli(env, tmp_path, monkeypatch, capsys)

    assert code == 2
    assert "chunks" in text
    _assert_stopped_before_spending(env, out, text)


def test_usage_wrapper_counts_only_successful_chat_responses(env: Env) -> None:
    import asyncio

    from tokenyield.usage import UsageLedger

    ledger = UsageLedger()
    verbiage.install_chat_usage_hook(ledger, model="gpt-4.1", chat_url=CHAT_URL)
    client = env.modules["app.llm_client"].get_async_client()

    async def calls() -> None:
        # A non-chat URL passes through and is answered, but not counted.
        embed = await client.post(EMBED_URL, json={"input": ["x"]})
        assert embed.json()["data"][0]["embedding"] == [0.1]
        # A failed chat response is not counted.
        env.chat_script = [FakeResp(500, text="down")]
        failed = await client.post(CHAT_URL, json={"model": "gpt-4.1", "messages": []})
        assert failed.status_code == 500
        # A successful chat response is counted once, under the given model.
        await client.post(CHAT_URL, json={"model": "gpt-4.1", "messages": []})

    asyncio.run(calls())

    assert env.embed_posts and len(env.chat_posts) == 2
    assert [(c.model, c.total_tokens) for c in ledger.calls] == [("gpt-4.1", 120)]


def test_installing_the_usage_hook_twice_counts_each_call_once(env: Env) -> None:
    import asyncio

    from tokenyield.usage import UsageLedger

    ledger = UsageLedger()
    verbiage.install_chat_usage_hook(ledger, model="gpt-4.1", chat_url=CHAT_URL)
    verbiage.install_chat_usage_hook(ledger, model="gpt-4.1", chat_url=CHAT_URL)
    client = env.modules["app.llm_client"].get_async_client()

    asyncio.run(client.post(CHAT_URL, json={"model": "gpt-4.1", "messages": []}))

    assert len(ledger.calls) == 1
