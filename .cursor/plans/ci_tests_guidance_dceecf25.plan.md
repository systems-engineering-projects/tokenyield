---
name: CI tests guidance
overview: You do need a thin CI check that the measurement harness itself is correct — not a CI job that re-runs the Verbiage gold-set measure on every push. Those are different jobs.
todos:
  - id: unit-tests
    content: Add pytest unit tests for usage totals, ether math, ablation stop, run JSON shape (mocked Verbiage/LLM)
    status: completed
  - id: gh-actions
    content: "Add GitHub Actions workflow: install + pytest only (no OpenAI, no VERBIAGE_ROOT)"
    status: completed
  - id: defer-full-measure
    content: Keep full gold-set measure as local/on-demand; do not gate PRs on ether_tokens
    status: completed
isProject: false
---

# CI tests for a measurement harness

**Short answer:** Yes — put **fast unit tests of tokenyield’s own logic** in CI. Do **not** put the full Verbiage gold-set / OpenAI / NLI measure run in CI for the MVP.

## Why the distinction matters

Tokenyield is a **thermometer**. Verbiage’s eval suite is the **experiment**.

| Layer | What it proves | Belongs in CI? |
|-------|----------------|----------------|
| Verbiage gold + NLI + ablation | How wasteful *this* RAG pipeline is right now | No — manual / on-demand measure runs; logs in `runs/` |
| tokenyield math + wrappers + output shape | The thermometer is calibrated and won’t lie | Yes — cheap, no API keys |

If you only ever run measure locally and never unit-test the harness, a bug in ether math or usage capture silently corrupts every “before/after” RAG comparison. That is worse than having no CI at all: you would trust a wrong number.

If you put the full measure in CI, you pay OpenAI on every push, depend on `VERBIAGE_ROOT` + eval compose + NLI, and couple tokenyield’s green build to Verbiage flakiness — none of which is required by the MVP success criteria in [`.cursor/plans/tokenyield_measurement_mvp_14f9de59.plan.md`](.cursor/plans/tokenyield_measurement_mvp_14f9de59.plan.md).

```mermaid
flowchart TB
  subgraph ci [CI on every PR]
    unit[Unit tests: usage totals, ether math, ablation stop, JSON schema]
  end
  subgraph local [Local / on-demand]
    measure[python -m tokenyield.measure]
    gold[Verbiage gold + NLI + OpenAI]
    runs[runs/timestamp.json]
  end
  unit -->|"thermometer OK"| trust[Trust the number]
  measure --> gold --> runs
  runs --> trust
```

## What to put in CI (MVP-sized)

Add a minimal GitHub Actions workflow that runs **pytest** on tokenyield-only logic, with **no** Verbiage checkout and **no** OpenAI:

1. **Usage ledger** ([`tokenyield/usage.py`](tokenyield/usage.py)) — records sum to totals; USD estimate from a fixed price table.
2. **Ether math** — `ether = baseline_tokens - min_tokens_at_quality` (and 0 when ablation cannot shrink).
3. **Ablation stop rule** — last passing faithfulness config wins; fail after gate drops below 1.0.
4. **Run artifact shape** — written JSON has the fields you will compare across experiments (`ether_tokens`, per-question table, totals).

Mock the Verbiage adapter / LLM calls. Keep the suite under a few seconds.

## What stays out of CI (for now)

- Full `python -m tokenyield.measure` against Verbiage
- Eval compose / DB / real OpenAI / live NLI
- Gating PRs on ether_tokens deltas

Those remain the **measurement loop** after the harness works: baseline once, then single-variable RAG tweaks, each logged by hand (or a scheduled job later if you want).

## When to expand later

After the MVP number is believable, optional next steps (not now):

- A **nightly** or **manual** `workflow_dispatch` job that runs measure with secrets — for trend, not for every PR.
- A tiny **fixture-backed** integration test that replays recorded OpenAI usage + NLI scores without live calls.

## Bottom line

You need CI tests to verify **tokenyield achieves a trustworthy ether number** (instrumentation + math). You do **not** need CI to repeatedly verify **Verbiage’s RAG quality** — that is what the measure command is for, on purpose, outside the PR gate.
