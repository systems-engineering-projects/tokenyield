# tokenyield step 1: generic harness + adapter interface (paste into Cursor)

## Goal
Pull the drop-lowest-chunk ablation loop out of `tokenyield/adapters/verbiage.py` into a project-agnostic harness behind a small adapter interface. Verbiage becomes the first adapter. **Behavior and numbers for the Verbiage path must not change.** This step is a refactor only: no toy adapter, no new CLI flags, no doc rewrites yet (those are later steps).

## Context
- `tokenyield/ether.py` (gate + ablation math + suite summary) and `tokenyield/usage.py` (price table + `UsageLedger`) are already generic. Keep them; don't change their math.
- `tokenyield/adapters/verbiage.py` currently holds both the Verbiage glue AND the harness (`measure_question`, `run_suite`), plus the generic report dataclasses `QuestionMeasure` / `AblationStep` (~lines 176-210).
- `tokenyield/measure.py` imports `run_suite, setup_verbiage` from the Verbiage adapter (~lines 216-219).
- Design decision: "quality held" is defined by whatever trusted `QualityGate` the adapter supplies. NLI faithfulness == 1.0 is one gate (Verbiage's). Every report must record which gate produced it.

## Do
1. Create `tokenyield/types.py` (or `tokenyield/api.py`) with these, roughly:

```python
@dataclass(frozen=True)
class Chunk:
    text: str
    id: str = ""
    score: float | None = None

@dataclass(frozen=True)
class GoldQuestion:
    id: str
    question: str
    category: str = "answerable"      # "unanswerable" is skipped for ether, as today
    must_mention: tuple[str, ...] = ()
    meta: dict = field(default_factory=dict)   # query_mode, claim_context, etc.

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
    faithfulness: float | None = None   # None for gates that don't compute it
    context_relevant: bool = True
    refused: bool = False
    detail: str = ""

class SkipQuestion(Exception):
    """Adapter raises this from retrieve() to skip with a reason (e.g. nearby_storm_no_llm)."""
    def __init__(self, reason: str): ...

class Pipeline(Protocol):
    def retrieve(self, question: GoldQuestion) -> Sequence[Chunk]: ...   # best-first
    def generate(self, question: GoldQuestion, chunks: Sequence[Chunk]) -> Generation: ...

class QualityGate(Protocol):
    name: str    # e.g. "verbiage-nli-faithfulness>=1.0"; written into the report
    def evaluate(self, question: GoldQuestion, generation: Generation,
                 chunks: Sequence[Chunk]) -> GateResult: ...
```

2. Create `tokenyield/harness.py` with `measure_question(pipeline, gate, q)` and `run_suite(pipeline, gate, questions, ...)`:
   - `chunks = pipeline.retrieve(q)`; catch `SkipQuestion` and record its reason.
   - Keep today's skip reasons exactly: `unanswerable_no_ether` (still one generate for visibility), `no_chunks_retrieved`.
   - For n = len(chunks) down to 1: `generate(q, chunks[:n])`, `gate.evaluate(...)`, stop at the first failure.
   - Feed results to the existing `ether.py` functions (`min_tokens_at_quality_from_ablation`, `compute_ether_tokens`, `summarize_suite`).
   - Move `QuestionMeasure` / `AblationStep` here (or into types.py).
   - Add `gate_name` to each question's result and to the suite report.
   - No `app.*` imports, no `sys.path` changes, no env loading, no Docker in the harness.

3. Make `tokenyield/adapters/verbiage.py` an implementation:
   - `VerbiagePipeline.retrieve`: everything that's there now: `setup_verbiage`, eval DB, `CachedEmbedder`, `AskRequest` / `claim_context` / `query_mode` from `question.meta`, `resolve_ask_route`, `_retrieve_for_ask`, the corrective rewrite-once probe. `nearby_storm` route raises `SkipQuestion("nearby_storm_no_llm")`. After a rewrite, return one final ranked list; the harness must not know about soft-refuse.
   - `VerbiagePipeline.generate`: `_ask_prompt_from_chunks` + `answer_with_context` + the existing OpenAI usage hook. Parsing `"Context:\n"` / `"\n\nQuestion:"` stays in this file.
   - `VerbiageNliGate` (name like `"verbiage-nli-faithfulness>=1.0"`): wraps `NliJudge`, `split_claims`, `is_refusal`, `FaithfulnessResult`, the `must_mention` check, and the unanswerable short-circuit, exactly as today.
   - Keep `run_suite` and `setup_verbiage` importable from `tokenyield.adapters.verbiage` as thin wrappers so `measure.py` keeps working unchanged.
   - Remove the leftover `MYDEBUG` prints (~lines 559, 564).

4. Tests: add `tests/test_harness.py` using a fake in-memory Pipeline and a fake gate (no Verbiage, no network):
   - stops at the first failing prefix and computes the right ether
   - baseline (full context) fails the gate, so ether is 0
   - unanswerable question is skipped with `unanswerable_no_ether`
   - empty retrieval is skipped with `no_chunks_retrieved`
   - `SkipQuestion` reason is recorded
   - `gate_name` appears in the suite report

## Don't
- Change ether math, report numbers, or the Verbiage pipeline's behavior.
- Add runtime dependencies to `pyproject.toml` (the core package stays dependency-free).
- Add the toy adapter, `--adapter` / `--gold` flags, or rewrite README/docs (later steps).

## Done when
- `pip install -e ".[dev]" && pytest -q`: the original 31 tests plus the new harness tests all pass.
- `python -c "import tokenyield.harness, tokenyield.types"` works with no Verbiage installed.
- `from tokenyield.adapters.verbiage import run_suite, setup_verbiage` still resolves (inside Verbiage's venv).
- `rg "app\.|sys.path|VERBIAGE" tokenyield/harness.py tokenyield/types.py` finds nothing.
- Optional, if `make eval-up` is handy: one Verbiage measure run gives the same ether as a recent `runs/*.json` (within normal LLM run-to-run noise).
