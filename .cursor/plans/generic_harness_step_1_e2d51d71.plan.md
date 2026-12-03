---
name: Generic harness step 1
overview: Extract the drop-lowest-chunk ablation loop from the Verbiage adapter into a dependency-free harness and adapter protocols, keeping Verbiage behavior, skip reasons, and ether numbers the same.
todos:
  - id: types
    content: Add tokenyield/types.py with Chunk (plus raw), GoldQuestion, Generation, GateResult, SkipQuestion, Pipeline, QualityGate
    status: completed
  - id: harness
    content: "Add tokenyield/harness.py: move QuestionMeasure/AblationStep, implement measure_question and run_suite with existing skip and ether rules plus gate_name"
    status: completed
  - id: verbiage-adapter
    content: Refactor adapters/verbiage.py into VerbiagePipeline and VerbiageNliGate; keep run_suite and setup_verbiage wrappers; remove MYDEBUG prints
    status: completed
  - id: harness-tests
    content: Add tests/test_harness.py fakes covering stop, ether 0, both skip reasons, SkipQuestion, and gate_name
    status: completed
  - id: verify
    content: Run pytest and the import/rg checks from the step 1 brief
    status: completed
isProject: false
---

# Step 1: generic harness and adapter interface

Refactor only, following [reference/step1-cursor-brief.md](reference/step1-cursor-brief.md). Ether math in [tokenyield/ether.py](tokenyield/ether.py) and the price ledger in [tokenyield/usage.py](tokenyield/usage.py) stay as they are. [tokenyield/measure.py](tokenyield/measure.py) keeps importing `run_suite, setup_verbiage` from the Verbiage adapter. No toy adapter, CLI flags, doc rewrites, or new runtime dependencies.

## Types

Add [tokenyield/types.py](tokenyield/types.py) with the brief's dataclasses and protocols: `Chunk`, `GoldQuestion`, `Generation`, `GateResult`, `SkipQuestion`, `Pipeline`, `QualityGate`.

`Chunk` gets one extra field the brief's sketch does not show: `raw: Any = None`. Verbiage's `_ask_prompt_from_chunks` and `_included_blocks` need the original `RetrievedChunk` objects. The harness only slices the sequence (`chunks[:n]`) and never reads `raw`.

## Harness

Add [tokenyield/harness.py](tokenyield/harness.py) and move `AblationStep` and `QuestionMeasure` there (add `gate_name: str = ""` on the question result). No `app.*`, `sys.path`, env, or Docker.

`measure_question(pipeline, gate, q, *, pricing_model="")` mirrors today's control flow in [tokenyield/adapters/verbiage.py](tokenyield/adapters/verbiage.py) (`measure_question`, ~303–523):

- `retrieve`; `SkipQuestion` becomes `skipped` plus that reason (Verbiage still raises `nearby_storm_no_llm`).
- Other retrieve exceptions become `error=str(e)` and the suite continues. Generate exceptions still propagate, same as today.
- `category == "unanswerable"`: one `generate` + `gate.evaluate`, then skip `unanswerable_no_ether` with the same token, cost, and step fields as today (including an empty chunk list).
- Empty retrieval on an answerable question: skip `no_chunks_retrieved` with no generate.
- Otherwise `n = len(chunks) … 1`: `generate(q, chunks[:n])`, `gate.evaluate`, stop at the first failure.
- Ether and USD still come from `min_tokens_at_quality_from_ablation`, `compute_ether_tokens`, and `costs_from_ablation_steps`. Baseline gate failure still reports ether 0 and `gate_pass=False`.

`run_suite(pipeline, gate, questions, *, ledger=None, pricing_model="")` loops questions, calls `summarize_suite`, then sets top-level `gate_name` from `gate.name`. Per-question `gate_name` is already on each `QuestionMeasure.to_dict()`. Do not add `gate_name` to `SUITE_REPORT_KEYS` / `QUESTION_REPORT_KEYS` in this step: those frozensets are the existing contract, and [tests/test_run_artifact.py](tests/test_run_artifact.py) builds fakes that go through `summarize_suite` directly. Extra keys on the harness report are fine (`<=` checks).

Pass a `UsageLedger` in and snapshot it after the loop so the probe generate and ablation calls stay in `usage`. Pricing model is the caller's string (Verbiage still passes `LLM_OPENAI_MODEL`).

## Verbiage adapter

Turn [tokenyield/adapters/verbiage.py](tokenyield/adapters/verbiage.py) into the first adapter. `setup_verbiage`, the OpenAI usage hook, and eval DB seeding stay in this file.

- `VerbiagePipeline.retrieve`: route resolution, `CachedEmbedder`, `AskRequest` / `claim_context` / `query_mode` from `question.meta`. `nearby_storm` still calls `retrieve_nearby_storm_chunks`, then raises `SkipQuestion("nearby_storm_no_llm")`. Answerable questions keep the rewrite-once probe (one generate, soft-refuse check, optional second retrieve) and return a single ranked `Chunk` list. Unanswerable questions retrieve once and do not probe. Retrieve failures on answerable questions still raise so the harness can record `error`.
- `VerbiagePipeline.generate`: `_ask_prompt_from_chunks` on `chunk.raw`, `answer_with_context`, existing usage hook. Prompt `None` keeps today's canned refusal and zero-usage return. `"Context:\n"` / `"\n\nQuestion:"` parsing stays here only as needed by the gate's context string — put that string on `Generation` via a small adapter-local field or by having the gate rebuild it. Prefer keeping parse + NLI inputs inside `VerbiageNliGate.evaluate` by re-reading `chunk.raw` through `_blocks_from_chunks` and rebuilding context from the same prompt helper, so `Generation` stays the brief's shape.
- `VerbiageNliGate` (`name = "verbiage-nli-faithfulness>=1.0"`): `NliJudge`, `split_claims`, `is_refusal`, `FaithfulnessResult`, `must_mention`, unanswerable faithfulness short-circuit, and `passes_quality` exactly as `_generate_and_judge` + `_passes_quality` do now.
- `run_suite(limit, question_ids)` stays the public wrapper: load gold dicts into `GoldQuestion` (`must_mention` as a tuple, `query_mode` / `claim_context` in `meta`), install the hook, construct pipeline + gate, call `harness.run_suite`. `setup_verbiage` unchanged.
- Delete the two `MYDEBUG` prints in the current `run_suite` (~559 and ~564).

Sync methods call `asyncio.run` per retrieve/generate. Verbiage's `get_async_client()` already recreates the HTTP client when the loop changes, so splitting today's single `asyncio.run` per question does not change token accounting.

```mermaid
flowchart TD
  measurePy[measure.py] --> verbiageRun[adapters.verbiage.run_suite]
  verbiageRun --> harness[harness.run_suite]
  harness --> retrieve[Pipeline.retrieve]
  harness --> generate[Pipeline.generate]
  harness --> gate[QualityGate.evaluate]
  harness --> ether[ether.summarize_suite]
  retrieve --> verbiageApp[Verbiage app and eval DB]
  generate --> verbiageApp
  gate --> nli[NliJudge]
```

## Tests

Add [tests/test_harness.py](tests/test_harness.py) with an in-memory fake `Pipeline` and fake gate (no Verbiage, no network):

- Stops at the first failing prefix and ether equals baseline tokens minus the last passing total.
- Full-context gate failure yields ether 0.
- Unanswerable is skipped with `unanswerable_no_ether` after one generate.
- Empty retrieval is skipped with `no_chunks_retrieved`.
- `SkipQuestion` reason is stored.
- `gate_name` is on the question result and the suite report.

## Done check

- `pip install -e ".[dev]" && pytest -q` — existing tests plus the new harness tests.
- `python -c "import tokenyield.harness, tokenyield.types"` with no Verbiage on the path.
- `rg "app\.|sys.path|VERBIAGE" tokenyield/harness.py tokenyield/types.py` is empty.
- A live Verbiage re-measure is optional and only if `make eval-up` is already available. LLM noise means ether will not match `runs/*.json` exactly.