---
name: Tokenyield measurement MVP
overview: Keep tokenyield as its own repo and treat Verbiage/TrueAI as an external test subject. Build a small measurement harness that captures real OpenAI usage, reuses the existing NLI faithfulness gate, and emits one ether-tokens number — then use that loop to measure RAG tweaks one at a time.
todos:
  - id: workspace-access
    content: User adds Verbiage folder to Cursor workspace (multi-root); confirm path
    status: completed
  - id: usage-capture
    content: Add tokenyield usage wrapper around Verbiage llm_client OpenAI responses
    status: completed
  - id: measure-harness
    content: "Build measure CLI: gold set via eval runner + NliJudge + context ablation → ether_tokens"
    status: completed
  - id: readme-runbook
    content: Document VERBIAGE_ROOT + eval compose + one measure command
    status: completed
  - id: first-baseline
    content: Run baseline once; save runs JSON; only then start single-variable RAG tweaks in Verbiage
    status: completed
isProject: false
---

# Tokenyield measurement MVP (TrueAI as test subject)

## Can I see TrueAI?

**Not in this workspace.** Current Cursor root is only [`/Users/rebeccaclarke/Claude/Projects/tokenyield`](/Users/rebeccaclarke/Claude/Projects/tokenyield) (stub README + `0.0.1` package).

**On disk, yes:** active TrueAI/Verbiage is [`/Users/rebeccaclarke/a_new_projects_folder/verbiage`](/Users/rebeccaclarke/a_new_projects_folder/verbiage) (has `tests/eval/`, `make eval`, recent OTel work). `Doc_rag/verbiage` is a stale copy — ignore it.

**Do not merge repos.** Your [CLAIM-CHECKLIST.md](CLAIM-CHECKLIST.md) already says: keep tokenyield separate; TrueAI is the *test subject*. Best access for implementation: **File → Add Folder to Workspace** and add the Verbiage path (multi-root). No need to nest code.

---

## Scope discipline (your sequence, locked)

1. **Measurement MVP only** — tokens/cost + faithfulness floor + one ether number.
2. **Then** RAG improvements one at a time, each measured before/after.
3. **Hard cut:** if measurement takes more than a few days, shrink further. No SPA, no Langfuse, no polished product, no Report Writer path.

```mermaid
flowchart LR
  gold[gold_questions] --> runner[verbiage eval runner]
  runner --> usage[capture OpenAI usage]
  runner --> nli[NliJudge faithfulness]
  usage --> ether[ether_tokens number]
  nli --> ether
  ether --> log[run JSON / CLI print]
```

---

## What exists to reuse

| Need | Where in Verbiage | Gap |
|------|-------------------|-----|
| Quality floor | `tests/eval/judges.py` (`NliJudge`, bar `1.0`) | None — reuse |
| Frozen workload | `tests/eval/runner.py` + `gold_questions.yaml` + `docker-compose.eval.yml` | None — reuse |
| Real token counts | `app/llm_client.py` | **`usage` discarded today** — wrap/capture |
| Cost/observability | Prometheus latency only | No Langfuse; don’t add for MVP |

Best entry: **eval harness**, not HTTP `/ask`.

---

## Concrete ether definition (v0)

**Ether tokens** = baseline completion+prompt tokens minus the cheapest *context-ablated* run that still passes `faithfulness == 1.0` on the same gold question (and still satisfies existing retrieval `must_mention` / refusal rules).

- Baseline: current retrieval + prompt as `run_question` does today.
- Ablation: drop lowest-ranked retrieved chunks one at a time (or binary-search char budget) until NLI fails; last passing config’s token total is `min_tokens_at_quality`.
- Per question: `ether = baseline_tokens - min_tokens_at_quality` (0 if ablation cannot shrink).
- Suite number: **sum of ether over answerable gold questions** (plus print per-question table).

This is one number, uses the real quality floor, and does not require building the full waste taxonomy (cache dupes, model over-provisioning) yet.

---

## What to build in tokenyield (small)

Keep package at [`tokenyield/`](tokenyield/) — add a thin harness, not a product:

1. **`tokenyield/measure.py`** — CLI/entry that:
   - Requires `VERBIAGE_ROOT` (or `--verbiage-root`) pointing at the Verbiage checkout.
   - Puts that root on `sys.path`, starts/assumes eval DB the same way `make eval` does (document: run Verbiage’s eval compose first).
   - Monkeypatches or wraps `app.llm_client` so each OpenAI call records `prompt_tokens`, `completion_tokens`, model, estimated USD (simple price table for the model Verbiage uses).
   - For each gold question: baseline run → faithfulness → ablation loop → ether.
   - Prints one suite `ether_tokens` + writes `runs/<timestamp>.json`.

2. **`tokenyield/usage.py`** — tiny accumulator (list of call records → totals). No dashboard.

3. **Docs in README** — 10-line “how to measure TrueAI” (env, compose, one command). Leave marketing claims; mark functional for this harness.

**Optional 1-line Verbiage patch (only if wrap is painful):** return `usage` from `_answer_openai` without changing product behavior. Prefer wrap-first so tokenyield stays the measurement owner.

**Out of MVP:** PyPI polish, org branding, duplicate-call detectors, model A/B, Langfuse, UI.

---

## After measurement works (RAG loop — in Verbiage, measured by tokenyield)

In Verbiage, change **one** thing at a time (retrieval k, RRF weights, prompt, reranker, etc.). For each:

1. Run tokenyield measure → record `ether_tokens`, total tokens/cost, faithfulness pass/fail.
2. Keep a simple `experiments.md` or JSON log (date, change, before, after).
3. Post only interesting deltas.

tokenyield does not become the RAG lab — Verbiage stays the system under test.

---

## Success criteria (stop building measurement when)

- One command produces: total tokens, estimated cost, faithfulness gate result, **one ether_tokens number** on the gold set.
- A intentional context cut that breaks NLI shows ether drop (or gate fail) so the number is believable.
- Wall time to first useful number: days, not weeks.

---

## Your action before implementation

Add [`/Users/rebeccaclarke/a_new_projects_folder/verbiage`](/Users/rebeccaclarke/a_new_projects_folder/verbiage) to this Cursor workspace (or confirm a different active path). Do **not** copy TrueAI into the tokenyield repo.
