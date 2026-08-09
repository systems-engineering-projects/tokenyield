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

## Quick start

```bash
cd /path/to/verbiage && make eval-up

cd /path/to/tokenyield
pip install -e .   # prefer Verbiage's venv so eval deps resolve

export VERBIAGE_ROOT=/path/to/verbiage
"$VERBIAGE_ROOT"/.venv/bin/python -m tokenyield.measure --limit 1
```

Full step-by-step, fill-in worksheets, and the loop to near-zero ether → **[docs/measure-runbook.md](docs/measure-runbook.md)**  
Auto-written run log → **[docs/results.md](docs/results.md)**  
Blank hand-fill charts → **[docs/experiment-log.md](docs/experiment-log.md)**
## What it looks for (v1 targets)

- **Duplicate / near-duplicate calls** a cache would eliminate
- **Oversized context** — chunks retrieved but never used *(v0 ablation)*
- **Over-retrieval loops** — agents calling the retriever more than needed
- **Model over-provisioning** — calls a cheaper model could have handled at equal quality

## License

MIT
