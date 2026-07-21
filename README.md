# tokenyield

**Measure the *ether tokens* in your LLM pipeline — the spend that vanishes without improving the answer.**

Every observability tool tells you *how many* tokens you spent. `tokenyield` tells you *how many you wasted*: the tokens you could remove without changing the quality of the answer.

We call them **ether tokens** — tokens meant to answer the question that disappear into the ether instead, adding cost but not a better answer. A well-designed pipeline drives them toward zero.

## Why this is different


| Tool                              | Tells you                                                               |
| --------------------------------- | ----------------------------------------------------------------------- |
| Langfuse / Helicone / OpenLLMetry | what you **spent** (tokens, cost, latency)                              |
| **tokenyield**                    | what you **wasted** — spend a quality-equivalent pipeline wouldn't need |


The key idea is *waste at held quality*. Cutting tokens is trivial if you don't care about the answer. `tokenyield` only counts a token as "ether" if removing its cause — a duplicate call, an oversized context chunk, an extra retrieval loop, an over-powered model — leaves answer quality unchanged. That quality floor is what makes the number trustworthy.

## What it looks for (v1 targets)

- **Duplicate / near-duplicate calls** a cache would eliminate
- **Oversized context** — chunks retrieved but never used in the answer
- **Over-retrieval loops** — agents calling the retriever more than the answer needed
- **Model over-provisioning** — calls a cheaper model could have handled at equal quality



## Status

Pre-alpha, building in public. Not yet functional — the name is reserved and the tool is under construction. Follow along or ⭐ to track progress.

```bash
pip install tokenyield  # stub for now
```



## License

MIT