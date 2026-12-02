---
name: Auto-write run docs
overview: Have each `tokenyield.measure` run append a filled results row under `docs/`, while keeping `docs/experiment-log.md` as the untouched blank worksheet for hand-filled campaigns.
todos:
  - id: append-helper
    content: Add docs/results.md append + --change / --no-docs in measure.py
    status: completed
  - id: seed-migrate
    content: Create docs/results.md from experiments.md; point experiments.md at it
    status: completed
  - id: docs-readme
    content: Update runbook + README for auto results vs blank worksheet
    status: completed
  - id: unit-test
    content: Unit-test markdown row formatting / header seed on temp path
    status: completed
isProject: false
---

# Auto-write measure results to docs

## Approach

After each successful measure, keep writing JSON to `runs/` **and** append one filled markdown row to [`docs/results.md`](docs/results.md). Leave [`docs/experiment-log.md`](docs/experiment-log.md) as the blank fill-in worksheet (no auto-edits).

Qualitative fields the CLI cannot know (`Single change`, notes) stay as blanks in the auto row so a human can still annotate.

```mermaid
flowchart LR
  measure[tokenyield.measure]
  json[runs/*.json]
  results[docs/results.md]
  blank[docs/experiment-log.md]
  measure --> json
  measure --> results
  blank -.->|hand fill only| human[Operator]
```

## Code changes

### 1. Append helper in [`tokenyield/measure.py`](tokenyield/measure.py)

After the existing JSON write:

- Ensure `docs/results.md` exists with a short header + table header if missing.
- Append one compact row from the report payload, e.g.:

| date | change | ether_tokens | baseline_tokens | min_at_quality | gate_failures | tokens / $ | report | notes |
|------|--------|--------------|-----------------|----------------|---------------|------------|--------|-------|
| 2026-07-21 | ________ | 19756 | 32248 | 9139 | hip_roof… | 98207 / $0.0164 | [runs/…](../runs/…) | ________ |

Include `limit` / `question_ids` in the change/notes cell when present (e.g. `smoke --limit 1`) so partial runs are obvious.

- New optional CLI flags:
  - `--change TEXT` — fills the “change” column (default `________`)
  - `--no-docs` — skip markdown append (JSON still written)
- Print the docs path in the stdout summary next to `report:`.

### 2. Seed / migrate log

- Create [`docs/results.md`](docs/results.md) with header + table + the existing baseline row currently in [`experiments.md`](experiments.md).
- Slim [`experiments.md`](experiments.md) to a one-line pointer to `docs/results.md` (avoid two competing logs).

### 3. Docs touch-ups

- [`docs/measure-runbook.md`](docs/measure-runbook.md): note that each run appends to `docs/results.md`; blank campaign worksheets stay in `experiment-log.md`; mention `--change` / `--no-docs`.
- [`README.md`](README.md): link results log + blank worksheet.

### 4. Tests

- Add a unit test (no Verbiage) that given a fake report dict, the formatter produces the expected markdown row / creates header on empty file (temp dir). Mirror style of [`tests/test_run_artifact.py`](tests/test_run_artifact.py).

## Explicit non-goals

- Do not auto-edit `docs/experiment-log.md`.
- Do not invent before/after delta math across runs (operator still fills trial deltas in the blank log if wanted).
- No dashboard / SPA.
