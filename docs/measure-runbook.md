# Measure runbook

Drive suite **`ether_tokens` toward near zero** on TrueAI / Verbiage without failing the faithfulness gate.

This is the dogfood path. TokenYield wraps Verbiage’s eval gold set, real OpenAI usage, and `NliJudge`. Generic multi-project APIs are out of scope here.

**Not set up yet?** Do **[verbiage-prerequisites.md](verbiage-prerequisites.md)** first (clone Verbiage, Docker eval DB, `VERBIAGE_ROOT`, smoke `--limit 1`). This runbook assumes that wiring is done.

## Mental model

```
ether_tokens = sum over answerable gold questions of
  max(0, baseline_tokens − min_tokens_at_quality)
```

| Term | Meaning |
|------|---------|
| Baseline | Full retrieval + generate as Verbiage does today; `baseline_tokens` is its prompt tokens |
| Ablation | Drop lowest-ranked chunks one at a time until quality fails |
| `min_tokens_at_quality` | Prompt (context) tokens of the last config that still passes the gate |
| Quality floor | Faithfulness `== 1.0` (NLI) + `must_mention` / refusal rules |

**Near zero** means little *removable* context spend at held quality — not “few total tokens.”

## Prerequisites (fill in)

Setup steps → **[verbiage-prerequisites.md](verbiage-prerequisites.md)**.

| Blank | You fill in | Example / check |
|-------|-------------|-----------------|
| `VERBIAGE_ROOT` | ________________________ | `/path/to/verbiage` |
| Eval DB up on `:5433` | yes / no | `cd "$VERBIAGE_ROOT" && make eval-up` |
| LLM key in Verbiage `.env` | xAI / OpenAI | `XAI_API_KEY` (Grok) is used first when set, else `OPENAI_API_KEY` |
| TokenYield install | ________________________ | `"$VERBIAGE_ROOT"/.venv/bin/pip install -e /path/to/tokenyield` |
| Python used for measure | ________________________ | `"$VERBIAGE_ROOT"/.venv/bin/python` |
| Model (optional) | ________________________ | `LLM_XAI_MODEL` (default `grok-4.6`) or `LLM_OPENAI_MODEL` (default `gpt-4o-mini`); must be in the price table |

Copy blanks into [experiment-log.md](experiment-log.md) when you start a session.

## Pipeline I/O

| Stage | Inputs | Outputs |
|-------|--------|---------|
| Setup | `VERBIAGE_ROOT`, eval DB, API key, installed package | env ready |
| Measure | gold set, retrieval + LLM, NLI gate | `ether_tokens`, `ether_cost_usd`, token totals, cost, gate list, `runs/*.json`, append to `docs/results.md` |
| Improve | **one** Verbiage change + re-measure | before / after ether delta |
| Stop | ether near 0, gate still green | done |

## Steps

### 1. Install TokenYield (editable)

```bash
cd /path/to/tokenyield
# Prefer Verbiage's venv so sentence-transformers / psycopg2 / etc. resolve:
"$VERBIAGE_ROOT"/.venv/bin/pip install -e /path/to/tokenyield
```

Check which copy of tokenyield Verbiage's Python will run. It must be the checkout you mean to measure with:

```bash
"$VERBIAGE_ROOT"/.venv/bin/python -c "import tokenyield; print(tokenyield.__file__)"
```

### 2. Start Verbiage eval stack

```bash
cd "$VERBIAGE_ROOT"
make eval-up
# or: docker compose -f docker-compose.eval.yml up -d --wait
```

### 3. Smoke measure (one question)

```bash
export VERBIAGE_ROOT=/path/to/verbiage
"$VERBIAGE_ROOT"/.venv/bin/python -m tokenyield.measure --limit 1
```

Confirm exit code `0` or inspect gate failures before a full run.

### 4. Full baseline

Runs from before 2026-12-09 aren't comparable with later ones. The adapter now counts tokens differently, searches with Verbiage's normalized question, and prices the model Verbiage really calls. Start a new baseline instead of comparing with older rows.

The same goes for runs before the reasoning-token change (after 2026-12-09). Earlier costs left out Grok's reasoning tokens (about 25% too low), and `ether_tokens` counted total tokens instead of prompt tokens.

```bash
"$VERBIAGE_ROOT"/.venv/bin/python -m tokenyield.measure --change "baseline (no RAG change)"
# optional: --out runs/baseline.json
```

The run appends a filled row to [results.md](results.md). For a hand-filled campaign worksheet, also copy blanks into [experiment-log.md](experiment-log.md).

### 5. Change one Verbiage knob

Examples (change **only one**): retrieval `k`, RRF weights, prompt text, reranker on/off, chunk size.

### 6. Re-measure and log

```bash
"$VERBIAGE_ROOT"/.venv/bin/python -m tokenyield.measure \
  --change "trial N: <one Verbiage knob>" \
  --out runs/trial-N.json
```

A results row is appended automatically. In the campaign [experiment-log.md](experiment-log.md) (or your copy):

1. Fill **Target app changes (since previous measure)** — theme, commits/times, and a short changelog-style summary of what you changed in Verbiage/TrueAI (same shape as the notes you would paste into a PR).
2. Fill the **Measure result** row (before / after / delta / gate / keep).
3. If you **kept** the change, add a line under **What worked (kept changes)** so later trials (and future campaigns) can see what already helped.

### 7. Keep or revert

Keep the change only if **`ether_tokens` went down** and both **`gate_failures` and `errors` stayed empty**. Otherwise revert and try a different single change.

Errored questions are left out of `ether_tokens`, so they can make it look lower. `gate_failures` also lists unanswerable questions that Verbiage answered instead of refusing. Reports without an `errors` field are from before this change and list only answerable questions there.

### 8. Repeat until near zero

Stop when suite ether is near your target and the gate is still green. Use the stop checklist in the experiment log.

Tear down when finished:

```bash
cd "$VERBIAGE_ROOT" && make eval-down
```

## CLI reference

```bash
python -m tokenyield.measure
python -m tokenyield   # same entry via __main__
```

| Flag / env | Meaning |
|------------|---------|
| `--verbiage-root` / `VERBIAGE_ROOT` | Path to Verbiage checkout (**required**) |
| `--limit N` | First N gold questions (smoke / debug) |
| `--question-id ID` | Specific gold id (repeatable) |
| `--out PATH` | JSON report path (default `runs/<UTC>.json`) |
| `--change TEXT` | Label for the `docs/results.md` change column (default blank) |
| `--no-docs` | Skip appending to `docs/results.md` (JSON still written) |

### Expected stdout summary

```
=== tokenyield measure (TrueAI) ===
finished_at (UTC):         <YYYY-MM-DDTHH:MM:SSZ>
ether_tokens:              <int>
ether_cost_usd:            $<float>
baseline_tokens (ans):     <int>
baseline_cost_usd (ans):   $<float>
min_tokens_at_quality:     <int>
min_cost_at_quality:       $<float>
pricing_model:             <model id>
questions measured:        <int>
answerable (ether sum):    <int>
gate failures:             <list or none>
errors:                    <list or none>
skipped:                   <list or none>
all LLM calls:             N calls / T tokens (R reasoning) / $X.XXXX
report:                    <path>
docs:                      <path to docs/results.md>
```

A question is skipped, with no LLM call, when Verbiage routes it to the nearby-storm path (`nearby_storm_no_llm`) or when its gold row is a retrieval probe marked `expect_lexical_rescue` (`lexical_rescue_probe`), which Verbiage's own faithfulness eval does not grade.

Costs use the price table in `tokenyield/usage.py` for `pricing_model`, the model Verbiage calls: Grok when `XAI_API_KEY` is set, otherwise OpenAI. A model with no price stops the run before anything is spent. Tokens are counted from each chat response's `usage`. Output is priced as `max(completion, total − prompt)`, so Grok's reasoning tokens, which appear only in `total_tokens`, are billed at the output rate without double-counting OpenAI's; `reasoning_tokens` is recorded when the provider reports it. If an answer comes back without usage (for example a fallback to a local model), that question is recorded as an error. `ether_cost_usd` is baseline answerable spend minus min-at-quality spend. `all LLM calls` still includes ablation + probe calls for the measure run itself.

| Exit code | Meaning |
|-----------|---------|
| `0` | No gate failures and no errored questions |
| `1` | At least one `gate_pass` is false (including an unanswerable question that was not refused), or at least one question errored. The report is still written. |
| `2` | Missing or invalid `VERBIAGE_ROOT`, or a Verbiage setup the adapter can't measure: no remote LLM, a model with no price, or a Verbiage function the adapter needs is gone. Nothing is spent and no report is written. |

## How to read the number

| Signal | Interpretation |
|--------|----------------|
| High `ether_tokens` / `ether_cost_usd` | Lots of removable context at quality — room to tighten retrieval / prompt |
| Ether ≈ 0 and gate green | Little waste left on the **context-ablation** axis |
| Gate failures | Do **not** celebrate a lower ether; fix quality first |
| Ether flat after many trials | Diminishing returns; stop or attack a different waste class later |

**v0 scope:** context ablation only. Duplicate-call detection, over-retrieval loops, and model A/B are not in this number yet.

## Loop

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
  stop[Stop: near-zero ether]
  prep --> smoke --> base --> tweak --> remeasure --> decide
  decide -->|yes| keep --> done
  decide -->|no| revert --> tweak
  done -->|no| tweak
  done -->|yes| stop
```

## Results vs worksheets

| File | Role |
|------|------|
| [verbiage-prerequisites.md](verbiage-prerequisites.md) | Clone Verbiage, eval DB, `VERBIAGE_ROOT`, first smoke measure |
| [results.md](results.md) | Auto-appended after each measure run (`--change` / `--no-docs` to label or skip) |
| [experiment-log.md](experiment-log.md) | Blank hand-fill campaign charts (baseline + target-app change summaries + trials + “what worked” + stop checklist) |
