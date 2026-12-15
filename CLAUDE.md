# CLAUDE.md

Guidance for Claude Code working in this repo.

## What this is

`tokenyield` measures **ether tokens**: LLM tokens you could remove without lowering answer quality. Pre-alpha (v0.0.2). The v0 metric is context ablation. For each answerable gold question it drops the lowest-ranked chunks until the NLI faithfulness gate fails (`faithfulness == 1.0`). Then:

```
ether_tokens = Σ max(0, baseline_tokens − min_tokens_at_quality)
```

Token counts here are **prompt (context) tokens**, the part ablation removes. Output and reasoning tokens vary from call to call, so they're left out of `ether_tokens`. Costs (`*_cost_usd`) include every billed token: input, output and reasoning. Grok reports reasoning only in `total_tokens`, so output is priced as `max(completion, total − prompt)`.

Today it only measures an external **Verbiage** (TrueAI) checkout, found through `VERBIAGE_ROOT`. A project-agnostic API is in progress.

## Layout

| Path | Role |
|------|------|
| `tokenyield/types.py` | Adapter contracts (`Chunk`, `GoldQuestion`, `Generation`, `GateResult`, `Pipeline`, `QualityGate`, `SkipQuestion`). Must not import the subject app. |
| `tokenyield/harness.py` | Generic drop-lowest-chunk ablation loop and `run_suite`. Must not import Verbiage. |
| `tokenyield/ether.py` | Ether math, quality pass rules, cost summaries. Pure functions. |
| `tokenyield/usage.py` | `UsageLedger`, `has_price` and the LLM price table used for `*_cost_usd`. |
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

Requirements: a Verbiage checkout with its own `.venv`, Docker running, and an LLM key in Verbiage's `.env`: `XAI_API_KEY` (Grok, used first when set) or `OPENAI_API_KEY`. Install tokenyield **into Verbiage's venv** so Verbiage's dependencies resolve:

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
| `LLM_XAI_MODEL` / `LLM_OPENAI_MODEL` | Verbiage's model, used as the pricing key: Grok (default `grok-4.6`) when `XAI_API_KEY` is set, otherwise OpenAI (default `gpt-4o-mini`) |

Exit codes: `0` gate green, `1` at least one gate failure or errored question (the report is still written), `2` missing or invalid `VERBIAGE_ROOT`, or a Verbiage setup the adapter can't measure (no remote LLM, a model with no price, or a Verbiage function the adapter needs is gone). Exit `2` is decided before anything is spent, and no report is written.

Live runs spend real LLM money. Use `--limit 1` while debugging, and pass `--no-docs` for throwaway runs so they don't add rows to `docs/results.md`.

## Conventions

- Keep `harness.py` and `types.py` free of subject-app imports. All Verbiage-specific code goes in `adapters/verbiage.py`.
- Don't change `ether.py` semantics casually. Committed `runs/*.json` and `docs/results.md` numbers depend on it.
- When you add a model, update the price table in `usage.py`.
- When you add, rename or remove a module under `tokenyield/`, update the Layout table above with its path and a one-line role. `tests/test_claude_md_layout.py` enforces this in CI. `__init__.py` files are exempt.
- Campaign rule from the runbook: change one Verbiage setting per trial. Keep it only if `ether_tokens` drops and both `gate_failures` and `errors` stay empty.

## Plan, test, code, review

For any new feature or behavior change, unless the user says to skip it:

1. Write a plan file and get the user's approval. The plan lists every file it will change under `## Files`, one path or glob per bullet (`*` stays in one folder, `**` crosses folders, a trailing `/` means a whole folder). After approval, run `python3 .claude/hooks/check-scope.py --from-plan <plan path>`.
2. Run the `test-writer` agent with the plan's full path.
3. Show the user the approval card, then its full Tests table under `### Details`, then stop. Write no feature code until they approve it.
4. Commit only the test files, on a feature branch. These tests are meant to fail, so use `git commit --no-verify` for this commit only. End the message with the trailer `Approved-Tests: yes`, in the same last paragraph as `Co-Authored-By:`. Don't push until step 5 passes.
5. Write the code until the tests pass. Don't change the approved tests, and don't special-case their inputs to get a pass. The `approved-tests` CI check fails the PR if they change, and only the user may add the `tests-change-approved` label that allows it. Stop and ask the user if:
   - the same test still fails after 3 attempts to fix it,
   - a fix breaks a test that was passing, and one more attempt doesn't resolve it, or
   - a test or the plan looks wrong.

   When you stop, show which tests pass and fail, what you tried, and what you think the cause is. Leave the code as it is.
6. Run the `code-reviewer` agent with the plan's path and the test commit's hash.
7. Paste its completed table into the plan unchanged. Show the user the approval card, then the table and findings under `### Details`.
8. Fix what the user agrees to, then rerun the review. After 2 reruns, stop and show the user what is left. Only High and Medium findings need to be fixed before a PR.

The agents are in `.claude/agents/`, and `.claude/README.md` gives a tour of the setup. Two hooks back the workflow: `tests_only.py` limits the test-writer to test files, and the `require_tests.py` Stop hook won't let Claude finish when Python source changed but no test did (say `No test needed:` plus the reason to skip it). The agents read this repo's test commands, review rules and "never run" list from `.claude/subagent-details.md`.

## Approval card

Every message that stops to wait for the user's OK starts with this card. Put the full tables and reports after it, under `### Details`.

```
<🤔|✅> Approving: <one to three sentences>
Files:     <n> changed — ✅ match plan | ⚠️ extra: <paths>
Tests:     <N pass, M fail> (expected: <…>) ✅ | ⚠️
Surprises: none | <each thing that went differently from the plan>
Cost/risk: $0, local only | pushes to GitHub | live run ~$<X>
```

- Copy the Files line from `python3 .claude/hooks/check-scope.py`. Don't write it by hand.
- 🤔 marks a judgment call: approving a plan that has options, changing an approved test, a live measure run (it spends money), pushing, or opening a PR. ✅ marks a confirmation.
- ⚠️ marks any line that differs from the plan.
- Surprises lists every way the work left the plan, such as an approved test edited, an agent skipping its instructions, or extra files. Never write "none" if a line shows ⚠️.
- A PreToolUse hook blocks `gh pr create` when files changed that aren't on the plan's list. If that happens, show the card with ⚠️ on the Files line. Add a file to the list only after the user approves it.

## Code Review Rules

- Every new function needs a test.
- Never print or log environment variables or secrets.
- Flag any change to public function signatures.
