# Experiment log

Fill-in charts for a TokenYield measure session on Verbiage / TrueAI.

**Setup:** [verbiage-prerequisites.md](verbiage-prerequisites.md) · **Loop:** [measure-runbook.md](measure-runbook.md)

Copy this file (or duplicate the tables below) per campaign. One change per trial.

Between the baseline and each trial, record **what you changed in the target app** (commits, times, behavior) so you can see later which edits actually moved ether.

---

## Session

| Field | Value |
|-------|-------|
| Campaign name | ________ |
| Operator | ________ |
| Target app | ________ (e.g. Verbiage / TrueAI) |
| `VERBIAGE_ROOT` | ________ |
| Python used | ________ |
| Model (`LLM_OPENAI_MODEL`) | ________ |
| Near-zero target | ether &lt; ________ **or** &lt; ________% of baseline answerable tokens |

---

## A. Baseline

| Field | Value |
|-------|-------|
| Datetime (UTC) | ________ |
| `VERBIAGE_ROOT` | ________ |
| Command | `python -m tokenyield.measure` (+ flags: ________) |
| Report path | ________ |
| `ether_tokens` | ________ |
| `baseline_tokens (ans)` | ________ |
| `min_tokens_at_quality` | ________ |
| Gate failures | none / ________ |
| Skipped | none / ________ |
| Total tokens / $ | ________ / $________ |
| Notes | ________ |

---

## B. Trials

Repeat one block per single Verbiage change (or one coherent batch you measured together).

### Trial ____

#### Target app changes (since previous measure)

| Field | Value |
|-------|-------|
| Theme | ________ (e.g. Ask / retrieval, prompt, top-k) |
| Commits / when (UTC) | ________ — paste lines like ``sha — YYYY-MM-DD ~HH:MM UTC`` |
| Keep? | Y / N (fill after measure) |

**Summary** (what changed in the target app — same shape as a PR/changelog note):

- ________
- ________

**Detail** (optional — files / behavior):

```
________
```

#### Measure result

| Field | Value |
|-------|-------|
| Measure datetime (UTC from report) | ________ |
| One-line label (for `--change` / compact table) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Gate still pass? | Y / N |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Trial ____

#### Target app changes (since previous measure)

| Field | Value |
|-------|-------|
| Theme | ________ |
| Commits / when (UTC) | ________ |
| Keep? | Y / N |

**Summary:**

- ________

**Detail** (optional):

```
________
```

#### Measure result

| Field | Value |
|-------|-------|
| Measure datetime (UTC from report) | ________ |
| One-line label (for `--change` / compact table) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Gate still pass? | Y / N |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Trial ____

#### Target app changes (since previous measure)

| Field | Value |
|-------|-------|
| Theme | ________ |
| Commits / when (UTC) | ________ |
| Keep? | Y / N |

**Summary:**

- ________

**Detail** (optional):

```
________
```

#### Measure result

| Field | Value |
|-------|-------|
| Measure datetime (UTC from report) | ________ |
| One-line label (for `--change` / compact table) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Gate still pass? | Y / N |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Trial ____

#### Target app changes (since previous measure)

| Field | Value |
|-------|-------|
| Theme | ________ |
| Commits / when (UTC) | ________ |
| Keep? | Y / N |

**Summary:**

- ________

**Detail** (optional):

```
________
```

#### Measure result

| Field | Value |
|-------|-------|
| Measure datetime (UTC from report) | ________ |
| One-line label (for `--change` / compact table) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Gate still pass? | Y / N |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Compact trial table (optional)

| # | Change @ (UTC) | Measure @ (UTC) | Theme / one-line | Before ether | After ether | Delta | Gate OK? | Keep? | Report |
|---|----------------|-----------------|------------------|--------------|-------------|-------|----------|-------|--------|
| 1 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 2 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 3 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 4 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 5 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 6 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 7 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |
| 8 | ____ | ____ | ________ | ____ | ____ | ____ | Y/N | Y/N | ____ |

---

## C. What worked (kept changes)

Roll up trials you **kept** so the next campaign knows what already helped.

| Trial | Theme | Commits | Ether Δ | Why it worked / notes |
|-------|-------|---------|---------|------------------------|
| ____ | ________ | ________ | ____ | ________ |
| ____ | ________ | ________ | ____ | ________ |
| ____ | ________ | ________ | ____ | ________ |

Reverted / discarded (optional): ________

---

## D. Stop checklist

- [ ] Suite `ether_tokens` near 0 (hit target: ________)
- [ ] `gate_failures: none`
- [ ] Last N trials show no further ether drop worth keeping (N = ________)
- [ ] Baseline + kept trials logged above (incl. target-app change summaries)
- [ ] Final report path: ________
- [ ] Final `ether_tokens`: ________

**Decision:** stop / continue another campaign (circle one)
