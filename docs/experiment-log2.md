# Experiment log: campaign 2

Fill-in charts for a TokenYield measure session on Verbiage / TrueAI.
Companion: [measure-runbook.md](measure-runbook.md). Earlier campaign: [experiment-log1.md](experiment-log1.md).

One change per trial. Between the baseline and each trial, record **what you changed in Verbiage** (commits, times, behavior) so you can see later which edits actually moved ether.

**Not comparable with campaign 1.** From this campaign on:
- `ether_tokens`, `baseline_tokens` and `min_tokens_at_quality` count **prompt (context) tokens**, not total tokens.
- Costs include Grok's reasoning tokens at the output rate. Older costs were about 25% too low.
- The gold questions and retrieval changed in Verbiage `f292525` and `9a5a53c`.

Compare trials only with this campaign's baseline.

---

## Session

| Field | Value |
|---|---|
| Campaign name | Campaign 2: reduce ether on Grok 4.7 |
| Operator | rebeccaclarke |
| Target app | Verbiage / TrueAI |
| `VERBIAGE_ROOT` | `/Users/rebeccaclarke/a_new_projects_folder/verbiage` |
| Verbiage commit at baseline | `9a5a53c` (2026-12-09) |
| Python used | `$VERBIAGE_ROOT/.venv/bin/python` (3.14.4) |
| tokenyield copy used | `PYTHONPATH=/Users/rebeccaclarke/a_new_projects_folder/tokenyield_claude_version` (check with `python -c "import tokenyield; print(tokenyield.__file__)"`) |
| tokenyield commit at baseline | ________ (after the reasoning-token PR is merged) |
| Model (`LLM_XAI_MODEL`) | `grok-4.7`, $2.00 in / $6.00 out per 1M |
| Near-zero target | ether < 2000 **or** < 10% of baseline answerable tokens |

---

## A. Baseline

Run after the reasoning-token PR is merged and the one-question live check passes.

```bash
cd /Users/rebeccaclarke/a_new_projects_folder/verbiage && make eval-up
PYTHONPATH=/Users/rebeccaclarke/a_new_projects_folder/tokenyield_claude_version \
  .venv/bin/python -m tokenyield.measure --verbiage-root "$PWD" \
  --change "campaign2 baseline (grok-4.7, prompt-token ether)" \
  --out /Users/rebeccaclarke/a_new_projects_folder/tokenyield_claude_version/runs/campaign2-baseline.json
```

| Field | Value |
|---|---|
| Datetime (UTC) | ________ |
| Report path | `runs/campaign2-baseline.json` |
| `ether_tokens` (prompt) | ________ |
| `ether_cost_usd` | ________ |
| `baseline_tokens (ans)` (prompt) | ________ |
| `min_tokens_at_quality` (prompt) | ________ |
| Gate failures | ________ |
| Errors | ________ |
| Skipped | ________ |
| All LLM calls (calls / tokens / reasoning / $) | ________ |
| Notes | ________ |

---

## B. Trials

Copy one block per single Verbiage change. Keep the change only if `ether_tokens` drops and both gate failures and errors stay at none.

### Trial 1

#### Verbiage changes (since previous measure)

| Field | Value |
|---|---|
| Theme | ________ |
| Commits / when (UTC) | ________ |

**Summary:**

- ________

#### Measure result

| Field | Value |
|---|---|
| Measure datetime (UTC from report) | ________ |
| One-line label (`--change`) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Before / after `ether_cost_usd` | ________ / ________ |
| Gate failures / errors | ________ / ________ |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Trial 2

#### Verbiage changes (since previous measure)

| Field | Value |
|---|---|
| Theme | ________ |
| Commits / when (UTC) | ________ |

**Summary:**

- ________

#### Measure result

| Field | Value |
|---|---|
| Measure datetime (UTC from report) | ________ |
| One-line label (`--change`) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Before / after `ether_cost_usd` | ________ / ________ |
| Gate failures / errors | ________ / ________ |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Trial 3

#### Verbiage changes (since previous measure)

| Field | Value |
|---|---|
| Theme | ________ |
| Commits / when (UTC) | ________ |

**Summary:**

- ________

#### Measure result

| Field | Value |
|---|---|
| Measure datetime (UTC from report) | ________ |
| One-line label (`--change`) | ________ |
| Before `ether_tokens` | ________ |
| After `ether_tokens` | ________ |
| Delta (after − before) | ________ |
| Before / after `ether_cost_usd` | ________ / ________ |
| Gate failures / errors | ________ / ________ |
| Keep change? | Y / N |
| Report path | ________ |
| Notes | ________ |

### Compact trial table

| # | Change @ (UTC) | Measure @ (UTC) | Theme / one-line | Before ether | After ether | Delta | Ether $ before → after | Gate + errors OK? | Keep? | Report |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | baseline | ____ | campaign2 baseline | — | ____ | — | — → ____ | Y/N | — | campaign2-baseline.json |
| 1 | ____ | ____ | ________ | ____ | ____ | ____ | ____ → ____ | Y/N | Y/N | ____ |
| 2 | ____ | ____ | ________ | ____ | ____ | ____ | ____ → ____ | Y/N | Y/N | ____ |
| 3 | ____ | ____ | ________ | ____ | ____ | ____ | ____ → ____ | Y/N | Y/N | ____ |

---

## C. What worked (kept changes)

| Trial | Theme | Commits | Ether Δ | Why it worked / notes |
|---|---|---|---|---|
| ____ | ________ | ________ | ____ | ________ |

Reverted / discarded: ________

---

## D. Stop checklist

- [ ] Suite `ether_tokens` near 0 (< 2000 or < 10% of answerable baseline)
- [ ] `gate_failures: none` and `errors: none`
- [ ] Last N trials show no further ether drop worth keeping (N = ________)
- [ ] Baseline and kept trials logged above, with Verbiage change summaries
- [ ] Final report path: ________
- [ ] Final `ether_tokens`: ________

**Decision:** stop / continue another campaign
