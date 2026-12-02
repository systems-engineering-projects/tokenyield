---
name: User measure docs
overview: Add developer-facing docs with fill-in-the-blank input/output worksheets and a one-change-at-a-time loop so someone can install, baseline, and drive suite `ether_tokens` toward near zero on TrueAI/Verbiage.
todos:
  - id: readme-status
    content: "Update README: working dogfood status, quick start, link to docs/measure-runbook.md"
    status: completed
  - id: runbook
    content: Write docs/measure-runbook.md with I/O charts, steps, ether reading guide, mermaid loop
    status: completed
  - id: experiment-log
    content: Write docs/experiment-log.md with baseline + trial fill-in tables and stop checklist
    status: completed
isProject: false
---

# User docs: measure runbook + fill-in worksheets

## Goal

Ship practical **how-to-use** docs (not marketing) so a developer can:

1. Get a first trustworthy `ether_tokens` number
2. Log each experiment with inputs/outputs filled in
3. Iterate RAG/prompt changes until suite ether is near zero **without** failing the faithfulness gate

Audience: engineers dogfooding TokenYield against Verbiage/TrueAI (current adapter). Generic multi-project API stays out of scope.

## Deliverables

| File | Role |
|------|------|
| [`docs/measure-runbook.md`](docs/measure-runbook.md) | Full step-by-step + worksheets |
| [`docs/experiment-log.md`](docs/experiment-log.md) | Copyable fill-in experiment chart (baseline + N trials) |
| [`README.md`](README.md) | Fix stale “not functional” status; link to runbook; keep short pitch |

No code changes required for this docs pass (CLI already exists in [`tokenyield/measure.py`](tokenyield/measure.py)).

## Doc structure

### 1. README (short)

- One-line status: measure harness works for Verbiage dogfood
- Install + one-command smoke
- Link: “Full user guide → `docs/measure-runbook.md`”
- Keep ether definition in one paragraph; defer worksheets to docs

### 2. `docs/measure-runbook.md` (main user guide)

**Mental model** (short):

```
ether_tokens = sum over answerable gold Q of
  max(0, baseline_tokens − min_tokens_at_quality)
```

Quality floor: Verbiage `NliJudge` faithfulness `== 1.0` + existing `must_mention` / refusal rules. Near zero means little removable context spend at held quality — not “few total tokens.”

**Prerequisites fill-in chart**

| Blank | You fill in | Example |
|-------|-------------|---------|
| `VERBIAGE_ROOT` | path to Verbiage checkout | `/path/to/verbiage` |
| Eval DB | `make eval-up` (or compose) up on `:5433` | yes / no |
| `OPENAI_API_KEY` | set in Verbiage `.env` | loaded |
| TokenYield install | `pip install -e .` from this repo | done |
| Model | `LLM_OPENAI_MODEL` (optional) | `gpt-4o-mini` |

**Pipeline I/O chart** (one table the runbook will render in prose):

| Stage | Inputs | Outputs |
|-------|--------|---------|
| Setup | `VERBIAGE_ROOT`, eval DB, API key | env ready |
| Measure | gold set, retrieval+LLM, NLI gate | `ether_tokens`, tokens, cost, gate list, `runs/*.json` |
| Improve | one Verbiage change + re-measure | before/after ether delta |
| Stop | ether near 0, gate still green | done |

**Steps (numbered, copy-paste commands)**

1. Install TokenYield editable
2. Start Verbiage eval stack
3. Smoke: `python -m tokenyield.measure --limit 1`
4. Full baseline → save report path + fill **Baseline worksheet**
5. Change **one** Verbiage knob (retrieval k, prompt, RRF, reranker, etc.)
6. Re-measure → fill **Trial worksheet** (before/after)
7. Keep change only if ether ↓ and gate failures stay empty
8. Repeat until suite `ether_tokens` is near zero

Include expected CLI summary fields from [`measure.py`](tokenyield/measure.py) (`ether_tokens`, `baseline_tokens`, `min_tokens_at_quality`, gate failures, usage, report path) and exit codes `0` / `1` / `2`.

**How to read the number**

- High ether → lots of removable context at quality
- Ether ≈ 0 with green gate → little waste left on this axis (context ablation)
- Gate failures → do not celebrate a lower ether; fix quality first
- Note v0 scope: context ablation only (not duplicate calls / model A/B yet)

### 3. `docs/experiment-log.md` (fill-in-the-blank charts)

Printable / copyable markdown tables:

**A. Baseline**

| Field | Value |
|-------|-------|
| Date | ________ |
| `VERBIAGE_ROOT` | ________ |
| Command | `python -m tokenyield.measure` (+ flags) |
| Report path | ________ |
| `ether_tokens` | ________ |
| `baseline_tokens (ans)` | ________ |
| `min_tokens_at_quality` | ________ |
| Gate failures | none / ________ |
| Total tokens / $ | ________ / $________ |
| Notes | ________ |

**B. Trial row (repeat)**

| Field | Value |
|-------|-------|
| Trial # | ________ |
| Date | ________ |
| Single change (what/where in Verbiage) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta | ________ |
| Gate still pass? | Y / N |
| Keep change? | Y / N |
| Report path | ________ |

**C. Stop checklist**

- [ ] Suite `ether_tokens` near 0 (target: fill in your bar, e.g. &lt; 5% of baseline or absolute ________)
- [ ] `gate_failures: none`
- [ ] Last N trials show no further ether drop worth keeping
- [ ] Experiments logged above

## Flow diagram (in runbook)

```mermaid
flowchart TD
  prep[Fill prerequisites chart]
  smoke[Smoke measure --limit 1]
  base[Full baseline + log]
  tweak[Change one Verbiage knob]
  remeasure[Re-measure + fill trial row]
  decide{Ether down and gate green?}
  keep[Keep change]
  revert[Revert change]
  done{Ether near zero?}
  prep --> smoke --> base --> tweak --> remeasure --> decide
  decide -->|yes| keep --> done
  decide -->|no| revert --> tweak
  done -->|no| tweak
  done -->|yes| stop[Stop: near-zero ether]
```

## Explicit non-goals

- No SPA/dashboard charts
- No generic “any pipeline” API docs yet
- No rewriting Verbiage; docs only point at measuring it
- Do not invent CLI flags that do not exist

## Success for this docs work

A new developer can open the runbook, fill the blanks, run measure, and know exactly what to change next to drive ether toward zero.