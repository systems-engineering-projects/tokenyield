# tokenyield

**Measure the *ether tokens* in your LLM pipeline — the spend that vanishes without improving the answer.**

Every observability tool tells you *how many* tokens you spent. `tokenyield` tells you *how many you wasted*: the tokens you could remove without changing the quality of the answer.

We call them **ether tokens** — tokens meant to answer the question that disappear into the ether instead, adding cost but not a better answer. A well-designed pipeline drives them toward zero.

## Why this is different

| Tool                              | Tells you                                                               |
| --------------------------------- | ----------------------------------------------------------------------- |
| Langfuse / Helicone / OpenLLMetry | what you **spent** (tokens, cost, latency)                              |
| **tokenyield**                    | what you **wasted** — spend a quality-equivalent pipeline wouldn't need |

The key idea is *waste at held quality*. Cutting tokens is trivial if you don't care about the answer. `tokenyield` only counts a token as "ether" if removing its cause leaves answer quality unchanged. That quality floor is what makes the number trustworthy.

## Status

Pre-alpha. The **measurement harness works** for dogfooding against TrueAI / Verbiage as the test subject (`VERBIAGE_ROOT` lab wiring). A later phase will expose a project-agnostic API.

**v0 ether:** on each answerable gold question, drop lowest-ranked context until the NLI faithfulness gate fails (`faithfulness == 1.0`). Suite `ether_tokens` = sum of `(baseline_tokens − min_tokens_at_quality)`.

## Running it today (needs Verbiage)

TokenYield does not run standalone yet — it measures a **Verbiage** checkout (RAG app + gold eval suite). Start here:

1. **[docs/verbiage-prerequisites.md](https://github.com/systems-engineering-projects/tokenyield/blob/main/docs/verbiage-prerequisites.md)** — clone Verbiage ([rag-document-analysis-backend](https://github.com/systems-engineering-projects/rag-document-analysis-backend)), Docker eval DB, `VERBIAGE_ROOT`, first smoke measure
2. **[docs/measure-runbook.md](https://github.com/systems-engineering-projects/tokenyield/blob/main/docs/measure-runbook.md)** — baseline, one-change trials, drive ether toward zero

**Smoke measure** (after prerequisites):

```bash
export VERBIAGE_ROOT=/path/to/verbiage
cd "$VERBIAGE_ROOT" && make eval-up

"$VERBIAGE_ROOT"/.venv/bin/python -m tokenyield.measure --limit 1
```

**Docs map**

| Doc | Purpose |
|-----|---------|
| [verbiage-prerequisites.md](https://github.com/systems-engineering-projects/tokenyield/blob/main/docs/verbiage-prerequisites.md) | Where to get Verbiage and how to wire it up |
| [measure-runbook.md](https://github.com/systems-engineering-projects/tokenyield/blob/main/docs/measure-runbook.md) | Full measure loop and CLI reference |
| [results.md](https://github.com/systems-engineering-projects/tokenyield/blob/main/docs/results.md) | Auto-written run log |
| [experiment-log.md](https://github.com/systems-engineering-projects/tokenyield/blob/main/docs/experiment-log.md) | Blank campaign worksheets |

Fresh-machine feedback welcome — setup docs mirror local testing; [open an issue](https://github.com/systems-engineering-projects/tokenyield/issues) if a step fails on a clean clone.
## What it looks for (v1 targets)

- **Duplicate / near-duplicate calls** a cache would eliminate
- **Oversized context** — chunks retrieved but never used *(v0 ablation)*
- **Over-retrieval loops** — agents calling the retriever more than needed
- **Model over-provisioning** — calls a cheaper model could have handled at equal quality

## How it's built with Claude Code

This repo is developed test-first with Claude Code: plan, failing tests from a test-writer subagent, implementation, then a read-only code-reviewer subagent, with hooks enforcing the rules that matter. See [.claude/README.md](https://github.com/systems-engineering-projects/tokenyield/blob/main/.claude/README.md) for the tour.

## License

MIT
