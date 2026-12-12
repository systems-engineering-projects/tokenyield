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
| tokenyield commit at baseline | `4e3bad7` (`main`, with the reasoning-token PR #8) |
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
| Datetime (UTC) | 2026-12-10T16:57:16Z |
| Report path | `runs/campaign2-baseline.json` |
| `ether_tokens` (prompt) | 12385 (20.3% of answerable baseline) |
| `ether_cost_usd` | $0.0458 |
| `baseline_tokens (ans)` (prompt) | 61017 ($0.1923) |
| `min_tokens_at_quality` (prompt) | 44958 ($0.1340) |
| Gate failures | harborline_lexical_rescue, sampletown_garage_ceiling |
| Errors | none |
| Skipped | 12 unanswerable (all refused correctly): wyoming_hail, earthquake_foundation, wildfire_california_ash, tornado_oklahoma, solar_panel_hail, asbestos_survey, snow_load_alaska, flood_payout_amount, lightning_electronics, termite_damage, window_brand_barrel_tile, floor_tile_brand_to_buy. 2 nearby-storm (no LLM call): nearby_ian_sampletown, nearby_ian_willow |
| All LLM calls (calls / tokens / reasoning / $) | 108 / 254565 / 28569 / $0.6585 |
| Notes | 42 questions, 28 answerable measured. Exit 1 because of the 2 gate failures. **harborline_lexical_rescue** (new in Verbiage `f292525`): faithfulness 1.0 with 1 chunk, but the gate scored the answer as a refusal. **sampletown_garage_ceiling**: faithfulness 1.0 with 3 chunks, but the context was not judged relevant (it also failed in campaign 1's trial 2). Largest ether per question: duneville_west_stucco 691, hail_tile_gulfview 652, sample_road_roof 643, no_storm_damage_groveport 643, floor_tiles_storm 634. 5 answerable questions have 0 ether. |

**Adapter fix after this baseline:** `harborline_lexical_rescue` is a Verbiage retrieval probe (`expect_lexical_rescue: true`), not a user question, and Verbiage's own faithfulness eval excludes it. Its answer quoted Harborline correctly, then said the context had "no information about" the other probe terms, which `is_refusal` matches. tokenyield now skips these rows (`lexical_rescue_probe`). Expect the next full run to show 1 gate failure, 15 skipped, and answerable baseline tokens 1,701 lower, with `ether_tokens` unchanged (this row contributed 0). Compare trials against that run, not this baseline.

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
| 0 | baseline | 2026-12-10T16:57:16Z | campaign2 baseline | — | 12385 | — | — → $0.0458 | N (2 gate failures) | — | campaign2-baseline.json |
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
