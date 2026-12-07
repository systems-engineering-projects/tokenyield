# CLAUDE.md

Guidance for Claude Code working in this repo.

## What this is

`tokenyield` measures **ether tokens**: LLM tokens you could remove without lowering answer quality. Pre-alpha (v0.0.2). The v0 metric is context ablation. For each answerable gold question it drops the lowest-ranked chunks until the NLI faithfulness gate fails (`faithfulness == 1.0`). Then:

```
ether_tokens = Σ max(0, baseline_tokens − min_tokens_at_quality)
```

Today it only measures an external **Verbiage** (TrueAI) checkout, found through `VERBIAGE_ROOT`. A project-agnostic API is in progress.

## Layout

| Path | Role |
|------|------|
| `tokenyield/types.py` | Adapter contracts (`Chunk`, `GoldQuestion`, `Generation`, `GateResult`, `Pipeline`, `QualityGate`, `SkipQuestion`). Must not import the subject app. |
| `tokenyield/harness.py` | Generic drop-lowest-chunk ablation loop and `run_suite`. Must not import Verbiage. |
| `tokenyield/ether.py` | Ether math, quality pass rules, cost summaries. Pure functions. |
| `tokenyield/usage.py` | `UsageLedger` and the OpenAI price table used for `*_cost_usd`. |
| `tokenyield/adapters/verbiage.py` | Verbiage adapter: loads Verbiage `.env`, its eval corpus, `app.llm_client` and `NliJudge`. This is the only module that touches Verbiage. |
| `tokenyield/measure.py` | CLI entry point (`main`). Writes `runs/*.json` and appends a row to `docs/results.md`. |
| `tokenyield/__main__.py` | Lets `python -m tokenyield` run `measure.main`. |
| `tests/` | Unit tests. They do not need Verbiage, OpenAI or Docker. |
| `runs/` | Committed JSON reports from past measure runs. |
| `docs/` | Prerequisites, runbook, auto-written `results.md`, experiment worksheets. |
| `reference/` | Planning notes and briefs. `reference/check_step1.sh` is the step-1 check script. |

## Setup (unit tests only)

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

The only runtime dependency is the standard library. `pytest` is the only dev dependency. Python is `>=3.10`. CI tests 3.10 and 3.12, and the local `.venv` currently runs 3.14.

## Testing

```bash
.venv/bin/python -m pytest -q
```

- `pyproject.toml` sets `testpaths = ["tests"]` and `pythonpath = ["."]`, so plain `pytest` works from the repo root.
- One file: `.venv/bin/python -m pytest tests/test_ether.py -q`. One test: add `-k <name>`.
- CI (`.github/workflows/ci.yml`) runs `pip install -e ".[dev]"` and then `pytest -q` on push to `main` and on PRs. CI **never** runs a live measure: it has no OpenAI key and no `VERBIAGE_ROOT`.
- Step-1 refactor checks (pytest, harness/types import cleanly without Verbiage, no `VERBIAGE`/`app.`/`sys.path` in harness/types, `ether.py` unchanged vs `main`, no `MYDEBUG` prints):

  ```bash
  bash reference/check_step1.sh          # fast, no Verbiage
  bash reference/check_step1.sh --live   # also runs a real measure
  ```

  The script `cd`s to the repo root itself, so it works from `reference/` or from `scripts/`, where its header suggests it lives. It needs `rg` (ripgrep), and it runs `python` from `PATH`, so activate `.venv` first.

## Running a measurement (needs Verbiage)

Full guides: `docs/verbiage-prerequisites.md` (first-time setup) and `docs/measure-runbook.md` (baseline/trial loop).

Requirements: a Verbiage checkout with its own `.venv`, Docker running, and `OPENAI_API_KEY` in Verbiage's `.env`. Install tokenyield **into Verbiage's venv** so Verbiage's dependencies resolve:

```bash
export VERBIAGE_ROOT=/path/to/verbiage
"$VERBIAGE_ROOT"/.venv/bin/pip install -e /path/to/tokenyield
cd "$VERBIAGE_ROOT" && make eval-up          # Postgres eval DB on :5433

"$VERBIAGE_ROOT"/.venv/bin/python -m tokenyield.measure --limit 1          # smoke
"$VERBIAGE_ROOT"/.venv/bin/python -m tokenyield.measure --change "baseline" --out runs/baseline.json

cd "$VERBIAGE_ROOT" && make eval-down        # teardown
```

`python -m tokenyield` and the `tokenyield-measure` console script are the same CLI.

| Flag / env | Meaning |
|------------|---------|
| `--verbiage-root` / `VERBIAGE_ROOT` | Verbiage checkout (required) |
| `--limit N` | First N gold questions |
| `--question-id ID` | Specific gold id (repeatable) |
| `--out PATH` | JSON report (default `runs/<UTC>.json`) |
| `--change TEXT` | Label for the `docs/results.md` row |
| `--no-docs` | Don't append to `docs/results.md` |
| `EVAL_DATABASE_URL` | Default `postgresql://postgres:postgres@localhost:5433/verbiage_eval` |
| `LLM_OPENAI_MODEL` | Model and pricing key (default `gpt-4o-mini`) |

Exit codes: `0` gate green, `1` at least one gate failure, `2` missing or invalid `VERBIAGE_ROOT`.

Live runs spend real OpenAI money. Use `--limit 1` while debugging, and pass `--no-docs` for throwaway runs so they don't add rows to `docs/results.md`.

## Conventions

- Keep `harness.py` and `types.py` free of subject-app imports. All Verbiage-specific code goes in `adapters/verbiage.py`.
- Don't change `ether.py` semantics casually. Committed `runs/*.json` and `docs/results.md` numbers depend on it.
- When you add a model, update the price table in `usage.py`.
- When you add, rename or remove a module under `tokenyield/`, update the Layout table above with its path and a one-line role. `tests/test_claude_md_layout.py` enforces this in CI. `__init__.py` files are exempt.
- Campaign rule from the runbook: change one Verbiage setting per trial. Keep it only if `ether_tokens` drops and `gate_failures` stays empty.

## Code Review Rules

- Every new function needs a test.
- Never print or log environment variables or secrets.
- Flag any change to public function signatures.
